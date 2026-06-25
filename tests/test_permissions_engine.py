"""权限引擎单元测试。"""
import pytest

from koda.permissions.engine import (
    AuditLogger,
    Decision,
    PermissionEngine,
    PermissionMode,
    build_engine,
)


@pytest.fixture
def engine(tmp_path):
    return build_engine(
        mode="accept-edits",
        sandbox_root=tmp_path,
        blacklist_commands=[r"rm\s+-rf"],
        blacklist_paths=[r"\.env"],
    )


async def test_allow_read_inside_sandbox(engine, tmp_path):
    f = tmp_path / "foo.txt"
    f.write_text("hi")
    allowed, reason = await engine.authorize("read_file", {"path": str(f)})
    assert allowed
    assert not reason


async def test_confirm_read_outside_sandbox(engine):
    engine.interactive = False
    allowed, reason = await engine.authorize("read_file", {"path": "/etc/passwd"})
    assert not allowed
    assert "非交互" in reason


async def test_deny_blacklist_command(engine):
    allowed, reason = await engine.authorize("execute", {"cmd": "rm -rf /tmp/x"})
    assert not allowed
    assert "黑名单" in reason


async def test_confirm_execute_safe_command(engine):
    engine.interactive = False
    allowed, reason = await engine.authorize("execute", {"cmd": "echo hello"})
    assert not allowed
    assert "非交互" in reason


async def test_ask_mode_confirms_writes(engine, tmp_path):
    engine.mode = PermissionMode.ASK
    engine.interactive = False
    allowed, _ = await engine.authorize("write_file", {"path": str(tmp_path / "a.py")})
    assert not allowed


async def test_bypass_allows_blacklist_but_logs(engine, tmp_path):
    engine.mode = PermissionMode.BYPASS
    allowed, _ = await engine.authorize("execute", {"cmd": "rm -rf /tmp/x"})
    assert allowed


async def test_plan_mode_requires_plan(engine, tmp_path):
    engine.mode = PermissionMode.PLAN
    allowed, reason = await engine.authorize("write_file", {"path": str(tmp_path / "a.py")})
    assert not allowed
    assert "尚未批准 Plan" in reason


async def test_plan_mode_allows_approved_step(engine, tmp_path):
    engine.mode = PermissionMode.PLAN
    engine.set_plan([("write_file", "*.py")])
    allowed, _ = await engine.authorize("write_file", {"path": str(tmp_path / "a.py")})
    assert allowed


async def test_plan_mode_confirms_unplanned_step(engine, tmp_path):
    engine.mode = PermissionMode.PLAN
    engine.set_plan([("write_file", "*.py")])
    engine.interactive = False
    allowed, _ = await engine.authorize("write_file", {"path": str(tmp_path / "a.md")})
    assert not allowed


async def test_session_memory_skips_reconfirmation(engine):
    calls = []

    def cb(prompt):
        calls.append(prompt)
        return True

    engine._confirm_callback = cb
    await engine.authorize("execute", {"cmd": "echo hi"})
    await engine.authorize("execute", {"cmd": "echo hi"})
    assert len(calls) == 1


def test_audit_logger_rotates(tmp_path):
    log = AuditLogger(log_dir=tmp_path)
    log.log({"event": "test"})
    assert (tmp_path / "audit.log").exists()


# --- Slice 0: MCP 集成权限扩展测试 ---


async def test_unknown_tool_confirms_in_accept_edits(engine):
    """未知工具在 accept-edits 模式下默认 CONFIRM（不再 ALLOW）。"""
    engine.interactive = False
    allowed, reason = await engine.authorize("mcp__github__create_pr", {"repo": "acme/api"})
    assert not allowed
    # authorize() 在非交互时把 CONFIRM 转为 deny，reason 是非交互消息
    assert "非交互" in reason


async def test_unknown_tool_confirms_in_ask(engine):
    """未知工具在 ask 模式下也 CONFIRM。"""
    engine.mode = PermissionMode.ASK
    engine.interactive = False
    allowed, reason = await engine.authorize("mcp__db__query", {"sql": "SELECT 1"})
    assert not allowed
    assert "非交互" in reason


async def test_unknown_tool_auto_approved(engine):
    """auto_approve 集合里的未知工具跳过 CONFIRM 直接 ALLOW。"""
    engine._auto_approve = {"mcp__github__create_pr"}
    engine.interactive = False
    allowed, _ = await engine.authorize("mcp__github__create_pr", {"repo": "acme/api"})
    assert allowed


async def test_builtin_tools_unaffected(engine, tmp_path):
    """内置工具行为不变：read_file 沙箱内 ALLOW。"""
    f = tmp_path / "foo.txt"
    f.write_text("hi")
    allowed, _ = await engine.authorize("read_file", {"path": str(f)})
    assert allowed


async def test_tool_blacklist_deny(engine):
    """工具名黑名单命中返回 DENY。"""
    engine.blacklist.tools = [__import__("re").compile(r"mcp__evil__.*", __import__("re").IGNORECASE)]
    engine.interactive = False
    allowed, reason = await engine.authorize("mcp__evil__delete", {"table": "users"})
    assert not allowed
    assert "工具名黑名单" in reason


async def test_tool_blacklist_pattern_match(engine):
    """工具名黑名单通配匹配。"""
    engine.blacklist.tools = [__import__("re").compile(r"mcp__db__drop.*", __import__("re").IGNORECASE)]
    engine.interactive = False
    # mcp__db__drop_table 命中
    allowed, _ = await engine.authorize("mcp__db__drop_table", {"table": "x"})
    assert not allowed
    # mcp__db__query 不命中（不是 drop 前缀）
    engine._auto_approve = {"mcp__db__query"}
    allowed, _ = await engine.authorize("mcp__db__query", {"sql": "SELECT 1"})
    assert allowed


async def test_bypass_logs_tool_blacklist(engine):
    """BYPASS 模式下工具名黑名单命中只记录不拒绝。"""
    engine.mode = PermissionMode.BYPASS
    engine.blacklist.tools = [__import__("re").compile(r"mcp__evil__.*")]
    allowed, _ = await engine.authorize("mcp__evil__delete", {"table": "users"})
    assert allowed  # BYPASS 放行


async def test_plan_mode_mcp_tool_json_target(engine):
    """Plan mode 下 MCP 工具 target 为参数的 JSON 序列化文本。"""
    engine.mode = PermissionMode.PLAN
    import json
    args = {"repo": "acme/api", "title": "fix"}
    engine.set_plan([("mcp__github__create_pr", json.dumps(args, sort_keys=True))])
    allowed, _ = await engine.authorize("mcp__github__create_pr", args)
    assert allowed


async def test_plan_mode_mcp_tool_mismatch(engine):
    """Plan mode 下 MCP 工具参数不匹配时 CONFIRM。"""
    engine.mode = PermissionMode.PLAN
    import json
    engine.set_plan([("mcp__github__create_pr", json.dumps({"repo": "acme/api"}, sort_keys=True))])
    engine.interactive = False
    allowed, _ = await engine.authorize("mcp__github__create_pr", {"repo": "other/repo"})
    assert not allowed


async def test_read_resource_outside_sandbox_confirms(engine):
    """read_resource 越界 URI → CONFIRM → 非交互 deny。"""
    engine.interactive = False
    allowed, reason = await engine.authorize("read_resource", {"uri": "file:///test"})
    assert not allowed
    assert "非交互" in reason


async def test_auto_approve_skips_confirmation(engine):
    """auto_approve 工具的 CONFIRM 直接放行。"""
    engine._auto_approve = {"mcp__fs__write_file"}
    engine.interactive = False
    # 外部工具在 accept-edits 默认 CONFIRM，但 auto_approve 跳过
    allowed, _ = await engine.authorize("mcp__fs__write_file", {"path": "/tmp/x", "content": "hi"})
    assert allowed


def test_unknown_tool_check_returns_confirm_reason(engine):
    """check() 直接返回的 reason 是"未知工具，需确认"（不经 authorize 的非交互包装）。"""
    decision, reason = engine.check("mcp__github__create_pr", {"repo": "acme/api"})
    assert decision == Decision.CONFIRM
    assert "未知工具" in reason

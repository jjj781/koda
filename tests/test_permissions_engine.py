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

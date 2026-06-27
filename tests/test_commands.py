"""Slash command 框架测试。"""
import pytest
from pathlib import Path

from koda.commands.base import Command, CommandResult
from koda.commands.registry import CommandRegistry
from koda.commands.builtin import ModeCommand, HelpCommand, McpCommand, SkillCommand
from koda.mcp import MCPConnectionError
from koda.permissions import PermissionMode


# ---------------------------------------------------------------------------
# Fake 依赖
# ---------------------------------------------------------------------------

class FakePermissionEngine:
    def __init__(self, mode: PermissionMode = PermissionMode.ACCEPT_EDITS):
        self.mode = mode
        self.switched_to: PermissionMode | None = None

    def switch_mode(self, mode: PermissionMode) -> None:
        self.switched_to = mode
        self.mode = mode


class FakeMCPRegistry:
    def __init__(self, prompts=None, get_prompt_side_effect=None):
        self._prompts = prompts or []
        self._get_prompt_side_effect = get_prompt_side_effect

    def list_all_prompts(self) -> list[tuple[str, str, str]]:
        return self._prompts

    async def get_prompt(self, server: str, name: str, arguments: dict) -> list[dict]:
        if self._get_prompt_side_effect:
            raise self._get_prompt_side_effect
        return [{"role": "user", "content": f"fake prompt from {server}.{name}"}]


# ---------------------------------------------------------------------------
# Registry / 派发器
# ---------------------------------------------------------------------------

class FakeHandledCommand(Command):
    name = "handled"
    description = "A command that handles"

    async def execute(self, args: str) -> CommandResult:
        return CommandResult(action="handled")


class FakeInjectCommand(Command):
    name = "inject"
    description = "A command that injects"

    async def execute(self, args: str) -> CommandResult:
        return CommandResult(action="inject", text=f"injected: {args}")


@pytest.fixture
def registry():
    return CommandRegistry()


@pytest.mark.asyncio
async def test_register_and_route(registry):
    cmd = FakeHandledCommand()
    registry.register(cmd)
    assert registry.route("handled") is cmd


@pytest.mark.asyncio
async def test_route_miss_returns_none(registry):
    assert registry.route("nonexistent") is None


@pytest.mark.asyncio
async def test_list_commands(registry):
    registry.register(FakeHandledCommand())
    registry.register(FakeInjectCommand())
    names = {c.name for c in registry.list_commands()}
    assert names == {"handled", "inject"}


@pytest.mark.asyncio
async def test_dispatch_not_slash_returns_none(registry):
    registry.register(FakeHandledCommand())
    result = await registry.dispatch("hello")
    assert result is None


@pytest.mark.asyncio
async def test_dispatch_unknown_command_returns_none(registry):
    result = await registry.dispatch("/unknown")
    assert result is None


@pytest.mark.asyncio
async def test_dispatch_handled(registry):
    registry.register(FakeHandledCommand())
    result = await registry.dispatch("/handled")
    assert result is not None
    assert result.action == "handled"


@pytest.mark.asyncio
async def test_dispatch_inject(registry):
    registry.register(FakeInjectCommand())
    result = await registry.dispatch("/inject hello world")
    assert result is not None
    assert result.action == "inject"
    assert result.text == "injected: hello world"


@pytest.mark.asyncio
async def test_dispatch_no_args(registry):
    registry.register(FakeInjectCommand())
    result = await registry.dispatch("/inject")
    assert result is not None
    assert result.action == "inject"
    assert result.text == "injected: "


# ---------------------------------------------------------------------------
# ModeCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mode_no_args_prints_usage(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=True)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "用法" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_valid_switch(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=True)
    result = await cmd.execute("bypass")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.BYPASS
    assert "已切换权限模式" in out


@pytest.mark.asyncio
async def test_mode_invalid_mode_prints_error(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=True)
    result = await cmd.execute("badmode")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "错误" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_non_interactive_blocks_ask(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=False)
    result = await cmd.execute("ask")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "非交互" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_non_interactive_blocks_plan(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=False)
    result = await cmd.execute("plan")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "非交互" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_non_interactive_allows_bypass(capsys):
    engine = FakePermissionEngine()
    cmd = ModeCommand(engine, interactive=False)
    result = await cmd.execute("bypass")
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.BYPASS


# ---------------------------------------------------------------------------
# HelpCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_help_lists_commands(capsys):
    registry = CommandRegistry()
    registry.register(FakeHandledCommand())
    registry.register(FakeInjectCommand())
    cmd = HelpCommand(registry)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "handled" in out
    assert "inject" in out
    assert "/plan" not in out
    assert "/implement" not in out


@pytest.mark.asyncio
async def test_help_circular_ref_works(capsys):
    """HelpCommand 注入 registry 自身引用，运行期 list 应正确。"""
    registry = CommandRegistry()
    # 先注册 HelpCommand（它持有 registry 引用），再注册其他命令
    help_cmd = HelpCommand(registry)
    registry.register(help_cmd)
    registry.register(FakeHandledCommand())
    result = await help_cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "handled" in out
    assert "help" in out  # 自己也在列表中


@pytest.mark.asyncio
async def test_help_alignment_preserved(capsys):
    """/help 用裸 print 对齐命令清单，对齐空格应保留（不被 markdown 折叠）。"""
    registry = CommandRegistry()
    registry.register(FakeHandledCommand())    # name 长 7
    registry.register(FakeInjectCommand())     # name 长 7
    await HelpCommand(registry).execute("")
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("  /")]
    # /handled 后应填充到 16 字符宽再接 description，即含连续对齐空格
    handled_line = next(ln for ln in lines if "handled" in ln)
    # "/handled" 8 字符 + 填充到 <16 = 至少 8 个连续空格才接 description
    assert "A command that handles" in handled_line
    assert "/handled" + " " * 8 in handled_line


# ---------------------------------------------------------------------------
# McpCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mcp_no_args_no_prompts(capsys):
    mcp = FakeMCPRegistry(prompts=[])
    cmd = McpCommand(mcp)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "暂无" in out


@pytest.mark.asyncio
async def test_mcp_no_args_lists_prompts(capsys):
    mcp = FakeMCPRegistry(prompts=[
        ("gh", "create_pr", "Create a pull request"),
        ("db", "query", None),
    ])
    cmd = McpCommand(mcp)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "gh.create_pr" in out
    assert "Create a pull request" in out
    assert "db.query" in out


@pytest.mark.asyncio
async def test_mcp_call_prompt_injects():
    mcp = FakeMCPRegistry()
    cmd = McpCommand(mcp)
    result = await cmd.execute("gh.create_pr title=fix")
    assert result.action == "inject"
    assert "gh.create_pr" in result.text


@pytest.mark.asyncio
async def test_mcp_call_prompt_no_dot_prints_error(capsys):
    mcp = FakeMCPRegistry()
    cmd = McpCommand(mcp)
    result = await cmd.execute("invalid_prompt_ref")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "错误" in out


@pytest.mark.asyncio
async def test_mcp_call_prompt_connection_error_handled(capsys):
    mcp = FakeMCPRegistry(get_prompt_side_effect=MCPConnectionError("gh", "连接失败"))
    cmd = McpCommand(mcp)
    result = await cmd.execute("gh.create_pr")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "连接失败" in out


# ---------------------------------------------------------------------------
# SkillCommand 测试
# ---------------------------------------------------------------------------

def _make_skill_registry(tmp_path: Path, skills: dict[str, str] | None = None):
    """在 tmp_path 里构造一个包含指定 skills 的 SkillRegistry。"""
    from koda.skills.registry import SkillRegistry
    if skills:
        for name, desc in skills.items():
            d = tmp_path / ".koda" / "skills" / name
            d.mkdir(parents=True)
            content = f"---\nname: {name}\ndescription: {desc}\n---\nbody of {name}\n"
            (d / "SKILL.md").write_text(content, encoding="utf-8")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)
    return reg


@pytest.mark.asyncio
async def test_skill_no_args_no_skills_prints_empty(tmp_path: Path, capsys):
    reg = _make_skill_registry(tmp_path)
    cmd = SkillCommand(reg)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "暂无可用" in out


@pytest.mark.asyncio
async def test_skill_no_args_lists_skills(tmp_path: Path, capsys):
    reg = _make_skill_registry(tmp_path, {"code-review": "怎么做代码评审"})
    cmd = SkillCommand(reg)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "code-review" in out
    assert "怎么做代码评审" in out


@pytest.mark.asyncio
async def test_skill_read_existing_returns_inject(tmp_path: Path):
    reg = _make_skill_registry(tmp_path, {"demo": "示例描述"})
    cmd = SkillCommand(reg)
    result = await cmd.execute("demo")
    assert result.action == "inject"
    assert "body of demo" in result.text


@pytest.mark.asyncio
async def test_skill_read_unknown_prints_error(tmp_path: Path, capsys):
    reg = _make_skill_registry(tmp_path)
    cmd = SkillCommand(reg)
    result = await cmd.execute("nonexistent")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "错误" in out
    assert "nonexistent" in out

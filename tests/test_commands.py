"""Slash command 框架测试。"""
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from koda.commands.base import Command, CommandResult
from koda.commands.registry import CommandRegistry
from koda.commands.builtin import (
    HelpCommand, ModeSwitchCommand, SkillInvokeCommand, McpPromptInvokeCommand,
    CompactCommand, ClearCommand, ReviewCommand,
)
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
# ModeSwitchCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mode_switch_bypass_prints(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("bypass", PermissionMode.BYPASS, engine, interactive=True)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.BYPASS
    assert "已切换权限模式" in out


@pytest.mark.asyncio
async def test_mode_switch_accept_edits(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("accept-edits", PermissionMode.ACCEPT_EDITS, engine, interactive=True)
    result = await cmd.execute("")
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.ACCEPT_EDITS


@pytest.mark.asyncio
async def test_mode_switch_plan_interactive(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("plan", PermissionMode.PLAN, engine, interactive=True)
    result = await cmd.execute("")
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.PLAN


@pytest.mark.asyncio
async def test_mode_switch_non_interactive_blocks_ask(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("ask", PermissionMode.ASK, engine, interactive=False)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "非交互" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_switch_non_interactive_blocks_plan(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("plan", PermissionMode.PLAN, engine, interactive=False)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "非交互" in out
    assert engine.switched_to is None


@pytest.mark.asyncio
async def test_mode_switch_non_interactive_allows_bypass(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("bypass", PermissionMode.BYPASS, engine, interactive=False)
    result = await cmd.execute("")
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.BYPASS


@pytest.mark.asyncio
async def test_mode_switch_non_interactive_allows_accept_edits(capsys):
    engine = FakePermissionEngine()
    cmd = ModeSwitchCommand("accept-edits", PermissionMode.ACCEPT_EDITS, engine, interactive=False)
    result = await cmd.execute("")
    assert result.action == "handled"
    assert engine.switched_to == PermissionMode.ACCEPT_EDITS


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


@pytest.mark.asyncio
async def test_help_circular_ref_works(capsys):
    """HelpCommand 注入 registry 自身引用，运行期 list 应正确。"""
    registry = CommandRegistry()
    help_cmd = HelpCommand(registry)
    registry.register(help_cmd)
    registry.register(FakeHandledCommand())
    result = await help_cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "handled" in out
    assert "help" in out


@pytest.mark.asyncio
async def test_help_alignment_preserved(capsys):
    registry = CommandRegistry()
    registry.register(FakeHandledCommand())
    registry.register(FakeInjectCommand())
    await HelpCommand(registry).execute("")
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("  /")]
    handled_line = next(ln for ln in lines if "handled" in ln)
    assert "A command that handles" in handled_line
    assert "/handled" + " " * 8 in handled_line


# ---------------------------------------------------------------------------
# McpPromptInvokeCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mcp_prompt_injects():
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr", "Create a pull request")
    result = await cmd.execute("title=fix")
    assert result.action == "inject"
    assert "gh.create_pr" in result.text


@pytest.mark.asyncio
async def test_mcp_prompt_no_args_injects():
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr")
    result = await cmd.execute("")
    assert result.action == "inject"
    assert "gh.create_pr" in result.text


@pytest.mark.asyncio
async def test_mcp_prompt_connection_error(capsys):
    mcp = FakeMCPRegistry(get_prompt_side_effect=MCPConnectionError("gh", "连接失败"))
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr")
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "连接失败" in out


@pytest.mark.asyncio
async def test_mcp_prompt_name_format():
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr")
    assert cmd.name == "gh.create_pr"


@pytest.mark.asyncio
async def test_mcp_prompt_default_description():
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr")
    assert "gh.create_pr" in cmd.description


@pytest.mark.asyncio
async def test_mcp_prompt_custom_description():
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr", "Create PR")
    assert cmd.description == "Create PR"


# ---------------------------------------------------------------------------
# SkillInvokeCommand
# ---------------------------------------------------------------------------

def _make_skill_registry(tmp_path: Path, skills: dict[str, str] | None = None):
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
async def test_skill_invoke_injects(tmp_path: Path):
    reg = _make_skill_registry(tmp_path, {"demo": "示例描述"})
    cmd = SkillInvokeCommand(reg, "demo", "示例描述")
    result = await cmd.execute("")
    assert result.action == "inject"
    assert "body of demo" in result.text


@pytest.mark.asyncio
async def test_skill_invoke_unknown_prints_error(tmp_path: Path, capsys):
    reg = _make_skill_registry(tmp_path)
    cmd = SkillInvokeCommand(reg, "nonexistent", "no such skill")
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "错误" in out
    assert "nonexistent" in out


@pytest.mark.asyncio
async def test_skill_invoke_name_set(tmp_path: Path):
    reg = _make_skill_registry(tmp_path, {"code-review": "怎么做代码评审"})
    cmd = SkillInvokeCommand(reg, "code-review", "怎么做代码评审")
    assert cmd.name == "code-review"
    assert cmd.description == "怎么做代码评审"


# ---------------------------------------------------------------------------
# SlashCompleter
# ---------------------------------------------------------------------------

from koda.tui.completer import SlashCompleter
from prompt_toolkit.document import Document


def test_completer_slash_triggers(registry):
    """以 '/' 起始时应给出候选。"""
    registry.register(FakeHandledCommand())
    registry.register(FakeInjectCommand())
    completer = SlashCompleter(registry)
    doc = Document("/h", 2)
    completions = list(completer.get_completions(doc, None))
    names = [c.display[0][1] for c in completions]
    assert "handled" in names
    assert "help" not in names  # help 未注册到 registry


def test_completer_non_slash_returns_empty(registry):
    registry.register(FakeHandledCommand())
    completer = SlashCompleter(registry)
    doc = Document("hello", 5)
    assert list(completer.get_completions(doc, None)) == []


def test_completer_prefix_filtering(registry):
    registry.register(FakeHandledCommand())
    registry.register(FakeInjectCommand())
    completer = SlashCompleter(registry)
    doc = Document("/in", 3)
    completions = list(completer.get_completions(doc, None))
    names = [c.display[0][1] for c in completions]
    assert "inject" in names
    assert "handled" not in names


def test_completer_meta_has_description(registry):
    registry.register(FakeHandledCommand())
    completer = SlashCompleter(registry)
    doc = Document("/", 1)
    completions = list(completer.get_completions(doc, None))
    handled = next(c for c in completions if c.display[0][1] == "handled")
    assert "A command that handles" in handled.display_meta[0][1]


def test_completer_args_no_completions(registry):
    """已进入参数段（含空格）不补全。"""
    registry.register(FakeHandledCommand())
    completer = SlashCompleter(registry)
    doc = Document("/handled arg", 12)
    assert list(completer.get_completions(doc, None)) == []


def test_completer_dot_in_name_supported(registry):
    """server.prompt 形式命令名可正常补全。"""
    mcp = FakeMCPRegistry()
    cmd = McpPromptInvokeCommand(mcp, "gh", "create_pr", "Create PR")
    registry.register(cmd)
    completer = SlashCompleter(registry)
    doc = Document("/gh.", 4)
    completions = list(completer.get_completions(doc, None))
    assert any(c.display[0][1] == "gh.create_pr" for c in completions)


def test_completer_start_position_replaces_full_text(registry):
    registry.register(FakeHandledCommand())
    completer = SlashCompleter(registry)
    doc = Document("/ha", 3)
    completions = list(completer.get_completions(doc, None))
    handled = next(c for c in completions if c.display[0][1] == "handled")
    assert handled.start_position == -3  # 替换 "/ha" 3 个字符


# ---------------------------------------------------------------------------
# CompactCommand
# ---------------------------------------------------------------------------

class FakeLoop:
    def __init__(self, messages=None):
        self.messages = messages or []


class FakeTokenCounter:
    def count_messages(self, messages):
        return len(messages) * 100


class FakeCompactor:
    def __init__(self):
        self.last_force = None

    async def maybe_compress(self, messages, schemas, force=False):
        self.last_force = force


class FakeTools:
    def get_schemas(self):
        return [{"name": "test_tool"}]


@pytest.mark.asyncio
async def test_compact_calls_force(capsys):
    loop = FakeLoop(["m1", "m2"])
    compactor = FakeCompactor()
    counter = FakeTokenCounter()
    tools = FakeTools()
    cmd = CompactCommand(loop, compactor, counter, tools)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert compactor.last_force is True
    assert "压缩完成" in out


@pytest.mark.asyncio
async def test_compact_no_compactor(capsys):
    cmd = CompactCommand(FakeLoop(), None, FakeTokenCounter(), FakeTools())
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "未配置" in out


@pytest.mark.asyncio
async def test_compact_name_and_description():
    cmd = CompactCommand(FakeLoop(), FakeCompactor(), FakeTokenCounter(), FakeTools())
    assert cmd.name == "compact"
    assert "压缩" in cmd.description


# ---------------------------------------------------------------------------
# ClearCommand
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_clear_empties_messages(capsys):
    loop = FakeLoop(["m1", "m2", "m3"])
    cmd = ClearCommand(loop)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert loop.messages == []
    assert "已清空" in out


@pytest.mark.asyncio
async def test_clear_empty_already(capsys):
    loop = FakeLoop()
    cmd = ClearCommand(loop)
    result = await cmd.execute("")
    assert result.action == "handled"
    assert loop.messages == []


@pytest.mark.asyncio
async def test_clear_name_and_description():
    cmd = ClearCommand(FakeLoop())
    assert cmd.name == "clear"
    assert "清空" in cmd.description


# ---------------------------------------------------------------------------
# ReviewCommand
# ---------------------------------------------------------------------------

def _init_git_repo(path: Path) -> None:
    """在 path 下初始化 git 仓库并做一次初始提交。"""
    import subprocess
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True, capture_output=True)
    (path / "f.txt").write_text("original", encoding="utf-8")
    subprocess.run(["git", "add", "f.txt"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


@pytest.mark.asyncio
async def test_review_injects_diff(tmp_path: Path):
    _init_git_repo(tmp_path)
    (tmp_path / "f.txt").write_text("changed", encoding="utf-8")
    cmd = ReviewCommand(tmp_path)
    result = await cmd.execute("")
    assert result.action == "inject"
    assert "```diff" in result.text
    assert "changed" in result.text


@pytest.mark.asyncio
async def test_review_no_changes(tmp_path: Path, capsys):
    _init_git_repo(tmp_path)
    cmd = ReviewCommand(tmp_path)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "无未提交改动" in out


@pytest.mark.asyncio
async def test_review_name_and_description(tmp_path: Path):
    cmd = ReviewCommand(tmp_path)
    assert cmd.name == "review"
    assert "git diff" in cmd.description


@pytest.mark.asyncio
async def test_review_git_not_found(tmp_path: Path, capsys, monkeypatch):
    """git 不存在时优雅降级。"""
    monkeypatch.setattr("subprocess.run", MagicMock(side_effect=FileNotFoundError))
    cmd = ReviewCommand(tmp_path)
    result = await cmd.execute("")
    out = capsys.readouterr().out
    assert result.action == "handled"
    assert "未找到 git" in out

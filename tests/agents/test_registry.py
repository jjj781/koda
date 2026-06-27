"""AgentRegistry 单测。"""
import pytest
from pathlib import Path

from koda.agents.registry import AgentRegistry, AgentProfile
from koda.tools.spawn_agent import _parse_role


def _write_agent(base: Path, name: str, description: str, *, body: str = "专家指令正文",
                 frontmatter_name: str | None = None,
                 allowed_tools: list[str] | None = None,
                 mode: str = "") -> Path:
    """在 base/.koda/agents/<name>/AGENT.md 写一个合法 agent 角色，返回 agent 目录。"""
    agent_dir = base / ".koda" / "agents" / name
    agent_dir.mkdir(parents=True, exist_ok=True)
    fname = frontmatter_name if frontmatter_name is not None else name

    fm_lines = [f"name: {fname}", f"description: {description}"]
    if allowed_tools:
        import yaml
        fm_lines.append(f"allowed_tools: {yaml.dump(allowed_tools, default_flow_style=True).strip()}")
    if mode:
        fm_lines.append(f"mode: {mode}")

    frontmatter = "\n".join(fm_lines)
    content = f"---\n{frontmatter}\n---\n{body}\n"
    (agent_dir / "AGENT.md").write_text(content, encoding="utf-8")
    return agent_dir


# ------------------------------------------------------------------
# 正常扫描
# ------------------------------------------------------------------

def test_single_user_agent(tmp_path: Path):
    _write_agent(tmp_path, "researcher", "调研专家")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.names == ["researcher"]
    assert not reg.is_empty
    p = reg.get("researcher")
    assert p is not None
    assert p.description == "调研专家"
    assert p.system_prefix == "专家指令正文"


def test_multiple_agents_sorted(tmp_path: Path):
    _write_agent(tmp_path, "reviewer", "审查专家")
    _write_agent(tmp_path, "analyst", "分析专家")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.names == ["analyst", "reviewer"]


def test_index_text_sorted(tmp_path: Path):
    _write_agent(tmp_path, "beta", "B agent")
    _write_agent(tmp_path, "alpha", "A agent")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    text = reg.agent_index_text
    assert "alpha" in text
    assert "beta" in text
    # alpha 在 beta 前面
    assert text.index("alpha") < text.index("beta")


def test_index_text_contains_meta_instruction(tmp_path: Path):
    _write_agent(tmp_path, "demo", "示例角色")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    text = reg.agent_index_text
    assert "@<role>:" in text  # 元指令提到 @role 语法
    assert "- demo: 示例角色" in text  # 清单行


def test_index_text_empty_when_no_agents(tmp_path: Path):
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)
    assert reg.agent_index_text == ""


# ------------------------------------------------------------------
# name 与目录名校验
# ------------------------------------------------------------------

def test_name_mismatch_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    _write_agent(tmp_path, "dir-name", "desc", frontmatter_name="other-name")
    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "不一致" in caplog.text


# ------------------------------------------------------------------
# 缺字段
# ------------------------------------------------------------------

def test_missing_description_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    agent_dir = tmp_path / ".koda" / "agents" / "no-desc"
    agent_dir.mkdir(parents=True)
    (agent_dir / "AGENT.md").write_text("---\nname: no-desc\n---\nbody\n", encoding="utf-8")

    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "description" in caplog.text


def test_missing_name_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    agent_dir = tmp_path / ".koda" / "agents" / "no-name"
    agent_dir.mkdir(parents=True)
    (agent_dir / "AGENT.md").write_text("---\ndescription: desc\n---\nbody\n", encoding="utf-8")

    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "name" in caplog.text


# ------------------------------------------------------------------
# 无 frontmatter / 闭合失败
# ------------------------------------------------------------------

def test_no_frontmatter_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    agent_dir = tmp_path / ".koda" / "agents" / "bare"
    agent_dir.mkdir(parents=True)
    (agent_dir / "AGENT.md").write_text("# 纯 markdown，无 frontmatter\n", encoding="utf-8")

    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "frontmatter" in caplog.text


def test_unclosed_frontmatter_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    agent_dir = tmp_path / ".koda" / "agents" / "unclosed"
    agent_dir.mkdir(parents=True)
    (agent_dir / "AGENT.md").write_text("---\nname: unclosed\ndescription: desc\n", encoding="utf-8")

    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "未闭合" in caplog.text


# ------------------------------------------------------------------
# 缺 AGENT.md
# ------------------------------------------------------------------

def test_missing_agent_md_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    agent_dir = tmp_path / ".koda" / "agents" / "empty-dir"
    agent_dir.mkdir(parents=True)

    reg = AgentRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "AGENT.md" in caplog.text


# ------------------------------------------------------------------
# 双层覆盖（项目级覆盖用户级）
# ------------------------------------------------------------------

def test_project_overrides_user(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    user_home = tmp_path / "home"
    project_dir = tmp_path / "project"

    _write_agent(user_home, "shared", "用户级描述", body="用户级正文")
    _write_agent(project_dir, "shared", "项目级描述", body="项目级正文")

    reg = AgentRegistry()
    with caplog.at_level("INFO"):
        reg.scan(project_dir, user_home)

    assert reg.names == ["shared"]
    p = reg.get("shared")
    assert p is not None
    assert "项目级描述" in reg.agent_index_text
    assert p.system_prefix == "项目级正文"
    assert "覆盖" in caplog.text


# ------------------------------------------------------------------
# 空目录
# ------------------------------------------------------------------

def test_no_agents(tmp_path: Path):
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.names == []
    assert reg.agent_index_text == ""
    assert reg.is_empty
    assert reg.get("anything") is None


def test_agents_subdir_not_exist(tmp_path: Path):
    """项目目录下无 agents 子目录时正常跳过，不报错。"""
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)
    assert reg.is_empty


# ------------------------------------------------------------------
# allowed_tools 与 mode
# ------------------------------------------------------------------

def test_allowed_tools_parsed(tmp_path: Path):
    _write_agent(tmp_path, "restricted", "受限角色",
                 allowed_tools=["read_file", "search"])
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    p = reg.get("restricted")
    assert p is not None
    assert p.allowed_tools == ["read_file", "search"]


def test_mode_parsed(tmp_path: Path):
    _write_agent(tmp_path, "readonly-agent", "只读角色", mode="readonly")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    p = reg.get("readonly-agent")
    assert p is not None
    assert p.mode == "readonly"


def test_description_with_body(tmp_path: Path):
    _write_agent(tmp_path, "researcher", "调研专家",
                 body="你是一名高级调研专家。\n擅长收集和分析信息。")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    p = reg.get("researcher")
    assert p is not None
    assert "高级调研专家" in p.system_prefix
    assert "擅长收集" in p.system_prefix


# ------------------------------------------------------------------
# get_description
# ------------------------------------------------------------------

def test_get_description_returns_desc(tmp_path: Path):
    _write_agent(tmp_path, "demo", "示例描述")
    reg = AgentRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.get_description("demo") == "示例描述"
    assert reg.get_description("nonexistent") == ""


# ------------------------------------------------------------------
# @role: 解析
# ------------------------------------------------------------------

class TestParseRole:
    """_parse_role 函数测试。"""

    def test_no_at_prefix(self):
        role, task, warning = _parse_role("普通任务", {"researcher"})
        assert role is None
        assert task == "普通任务"
        assert warning is None

    def test_known_role(self):
        role, task, warning = _parse_role("@researcher: 调研 X 模块", {"researcher"})
        assert role == "researcher"
        assert task == "调研 X 模块"
        assert warning is None

    def test_unknown_role(self):
        role, task, warning = _parse_role("@unknown: 任务", {"researcher"})
        assert role == "unknown"
        assert task == "任务"
        assert "未知角色" in warning

    def test_no_colon(self):
        role, task, warning = _parse_role("@nocolon 任务", {"researcher"})
        assert role is None
        assert task == "@nocolon 任务"
        assert warning is None

    def test_empty_role_name(self):
        role, task, warning = _parse_role("@: 任务", {"researcher"})
        assert role is None
        assert task == "@: 任务"  # @: 不是合法 role 前缀，原样返回
        assert warning is None

    def test_role_with_spaces(self):
        role, task, warning = _parse_role("@ code-reviewer: 审查代码", {"code-reviewer"})
        assert role is None  # 以空格开头的不算 role

    def test_known_role_with_extra_spaces(self):
        role, task, warning = _parse_role("@researcher:  调研 X", {"researcher"})
        assert role == "researcher"
        assert task == "调研 X"
        assert warning is None

    def test_empty_known_roles_set(self):
        role, task, warning = _parse_role("@researcher: 调研", set())
        assert role == "researcher"
        assert task == "调研"
        assert "未知角色" in warning

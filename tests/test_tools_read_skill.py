"""read_skill 工具单测。"""
import pytest
from pathlib import Path

from koda.tools.read_skill import ReadSkillTool
from koda.skills.registry import SkillRegistry


def _make_registry(tmp_path: Path, name: str = "demo", body: str = "指令正文") -> SkillRegistry:
    """在 tmp_path 里构造一个包含单个 skill 的 SkillRegistry。"""
    skill_dir = tmp_path / ".koda" / "skills" / name
    skill_dir.mkdir(parents=True)
    desc = f"{name} 的描述"
    content = f"---\nname: {name}\ndescription: {desc}\n---\n{body}\n"
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)
    return reg


@pytest.mark.asyncio
async def test_read_skill_returns_body(tmp_path: Path):
    reg = _make_registry(tmp_path, name="my-skill", body="# 指令内容\n\n详细步骤")
    tool = ReadSkillTool(reg)

    result = await tool.execute(name="my-skill")

    assert "# 指令内容" in result
    assert "详细步骤" in result


@pytest.mark.asyncio
async def test_read_skill_unknown_name_returns_error(tmp_path: Path):
    reg = _make_registry(tmp_path)
    tool = ReadSkillTool(reg)

    result = await tool.execute(name="nonexistent")

    assert "错误" in result
    assert "nonexistent" in result


@pytest.mark.asyncio
async def test_read_skill_no_crash_on_missing(tmp_path: Path):
    """不存在的 skill 不应抛异常，只返回错误文本。"""
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)
    tool = ReadSkillTool(reg)

    result = await tool.execute(name="anything")

    assert "错误" in result
    # 确保不抛异常，到这里说明正常返回了

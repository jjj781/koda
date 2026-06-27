"""SkillRegistry 单测。"""
import pytest
from pathlib import Path

from koda.skills.registry import SkillRegistry


def _write_skill(base: Path, name: str, description: str, *, body: str = "指令正文",
                 frontmatter_name: str | None = None) -> Path:
    """在 base/.koda/skills/<name>/SKILL.md 写一个合法 skill，返回 skill 目录。"""
    skill_dir = base / ".koda" / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    fname = frontmatter_name if frontmatter_name is not None else name
    content = f"---\nname: {fname}\ndescription: {description}\n---\n{body}\n"
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
    return skill_dir


# ------------------------------------------------------------------
# 正常扫描
# ------------------------------------------------------------------

def test_single_user_skill(tmp_path: Path):
    _write_skill(tmp_path, "code-review", "怎么做代码评审")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.names == ["code-review"]
    assert reg.get_path("code-review") is not None
    assert reg.get_path("code-review").name == "SKILL.md"
    assert not reg.is_empty


def test_index_text_sorted(tmp_path: Path):
    _write_skill(tmp_path, "beta", "B skill")
    _write_skill(tmp_path, "alpha", "A skill")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    text = reg.skill_index_text
    assert "alpha" in text
    assert "beta" in text
    # alpha 在 beta 前面
    assert text.index("alpha") < text.index("beta")


def test_index_text_contains_meta_instruction(tmp_path: Path):
    _write_skill(tmp_path, "demo", "示例 skill")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    text = reg.skill_index_text
    assert "read_skill" in text          # 元指令提到 read_skill
    assert "- demo: 示例 skill" in text   # 清单行


def test_get_path_returns_actual_file(tmp_path: Path):
    _write_skill(tmp_path, "my-skill", "desc")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    p = reg.get_path("my-skill")
    assert p is not None
    assert p.read_text(encoding="utf-8").startswith("---")


# ------------------------------------------------------------------
# name 与目录名校验
# ------------------------------------------------------------------

def test_name_mismatch_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    _write_skill(tmp_path, "dir-name", "desc", frontmatter_name="other-name")
    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "不一致" in caplog.text


# ------------------------------------------------------------------
# 缺字段
# ------------------------------------------------------------------

def test_missing_description_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "no-desc"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\nname: no-desc\n---\nbody\n", encoding="utf-8")

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "description" in caplog.text


def test_missing_name_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "no-name"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: desc\n---\nbody\n", encoding="utf-8")

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "name" in caplog.text


# ------------------------------------------------------------------
# 无 frontmatter / 闭合失败
# ------------------------------------------------------------------

def test_no_frontmatter_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "bare"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# 纯 markdown，无 frontmatter\n", encoding="utf-8")

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "frontmatter" in caplog.text


def test_unclosed_frontmatter_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "unclosed"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\nname: unclosed\ndescription: desc\n", encoding="utf-8")

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "未闭合" in caplog.text


# ------------------------------------------------------------------
# 缺 SKILL.md
# ------------------------------------------------------------------

def test_missing_skill_md_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "empty-dir"
    skill_dir.mkdir(parents=True)

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "SKILL.md" in caplog.text


# ------------------------------------------------------------------
# 双层覆盖（项目级覆盖用户级）
# ------------------------------------------------------------------

def test_project_overrides_user(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    user_home = tmp_path / "home"
    project_dir = tmp_path / "project"

    _write_skill(user_home, "shared", "用户级描述", body="用户级正文")
    _write_skill(project_dir, "shared", "项目级描述", body="项目级正文")

    reg = SkillRegistry()
    with caplog.at_level("INFO"):
        reg.scan(project_dir, user_home)

    # 名字只有一个
    assert reg.names == ["shared"]
    # 描述是项目级的
    assert "项目级描述" in reg.skill_index_text
    # 路径是项目级的
    p = reg.get_path("shared")
    assert p is not None
    assert "project" in str(p)
    assert "覆盖" in caplog.text


def test_user_only_no_override_log(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    user_home = tmp_path / "home"
    _write_skill(user_home, "user-skill", "仅用户级")

    reg = SkillRegistry()
    with caplog.at_level("INFO"):
        reg.scan(tmp_path, user_home)

    assert reg.names == ["user-skill"]
    assert "覆盖" not in caplog.text


# ------------------------------------------------------------------
# 空目录
# ------------------------------------------------------------------

def test_no_skills(tmp_path: Path):
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.names == []
    assert reg.skill_index_text == ""
    assert reg.is_empty
    assert reg.get_path("anything") is None


def test_skills_subdir_not_exist(tmp_path: Path):
    """项目目录下无 skills 子目录时正常跳过，不报错。"""
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)   # tmp_path 下无 skills/
    assert reg.is_empty


# ------------------------------------------------------------------
# 非法 YAML
# ------------------------------------------------------------------

def test_invalid_yaml_frontmatter_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    skill_dir = tmp_path / ".koda" / "skills" / "bad-yaml"
    skill_dir.mkdir(parents=True)
    # 嵌套列表非法结构，yaml.safe_load 返回 list 不是 dict
    (skill_dir / "SKILL.md").write_text("---\n- a\n- b\n---\nbody\n", encoding="utf-8")

    reg = SkillRegistry()
    with caplog.at_level("WARNING"):
        reg.scan(tmp_path, tmp_path)

    assert reg.is_empty
    assert "不是对象" in caplog.text


# ------------------------------------------------------------------
# get_description
# ------------------------------------------------------------------

def test_get_description_returns_desc(tmp_path: Path):
    _write_skill(tmp_path, "demo", "示例描述")
    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    assert reg.get_description("demo") == "示例描述"
    assert reg.get_description("nonexistent") == ""


# ------------------------------------------------------------------
# frontmatter 逐行扫描（--- 子串不误匹配）
# ------------------------------------------------------------------

def test_description_with_triple_dash_substring(tmp_path: Path):
    """description 值里含 '---' 子串时不应截断 frontmatter。"""
    skill_dir = tmp_path / ".koda" / "skills" / "dash-desc"
    skill_dir.mkdir(parents=True)
    content = "---\nname: dash-desc\ndescription: 'A---B skill'\n---\nbody\n"
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")

    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    assert "dash-desc" in reg.names
    assert "A---B skill" in reg.skill_index_text


def test_body_horizontal_rule_not_mistaken_for_closer(tmp_path: Path):
    """正文里的 '---' 水平线不应被当作 frontmatter 闭合符。"""
    skill_dir = tmp_path / ".koda" / "skills" / "hr-body"
    skill_dir.mkdir(parents=True)
    content = "---\nname: hr-body\ndescription: desc\n---\nbody\n\n---\nmore body\n"
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")

    reg = SkillRegistry()
    reg.scan(tmp_path, tmp_path)

    assert "hr-body" in reg.names
    assert reg.get_description("hr-body") == "desc"

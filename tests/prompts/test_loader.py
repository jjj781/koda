"""load_default_prompts 的 skill_index_text 参数单测。"""
from koda.prompts.loader import load_default_prompts


def test_no_skill_index_default_behavior():
    """不传 skill_index_text 时行为与旧版一致。"""
    composer = load_default_prompts()
    ctx = type("FakeCtx", (), {"tools": [], "user_input": ""})()
    msg = composer.compose(ctx)

    assert "read_skill" not in msg.content
    assert "可用 skill" not in msg.content


def test_skill_index_text_appended():
    """传入清单文本后，system content 末尾包含该文本。"""
    index = "- code-review: 怎么做代码评审\n- migration: 怎么做数据库迁移"
    composer = load_default_prompts(skill_index_text=index)
    ctx = type("FakeCtx", (), {"tools": [], "user_input": ""})()
    msg = composer.compose(ctx)

    assert "- code-review: 怎么做代码评审" in msg.content
    assert "- migration: 怎么做数据库迁移" in msg.content


def test_skill_index_preserves_identity():
    """清单拼接后，原有身份/行为/工具变量仍在。"""
    index = "- demo: 示例"
    composer = load_default_prompts(skill_index_text=index)
    tools_schema = [{"name": "read_file", "description": "读文件", "input_schema": {}}]
    ctx = type("FakeCtx", (), {"tools": tools_schema, "user_input": ""})()
    msg = composer.compose(ctx)

    assert "Koda" in msg.content          # 身份
    assert "read_file" in msg.content     # 工具变量渲染
    assert "- demo: 示例" in msg.content  # skill 清单


def test_empty_skill_index_no_change():
    """空字符串 skill_index_text 与不传完全一致。"""
    composer = load_default_prompts(skill_index_text="")
    ctx = type("FakeCtx", (), {"tools": [], "user_input": ""})()
    msg = composer.compose(ctx)

    assert "read_skill" not in msg.content

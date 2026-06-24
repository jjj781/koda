"""PromptTemplate 渲染测试。"""
import pytest

from koda.prompts.base import PromptRenderError, PromptTemplate


def test_template_替换变量():
    t = PromptTemplate(name="t", content="Hello {{name}}!", variables=("name",))
    assert t.render({"name": "Koda"}) == "Hello Koda!"


def test_template_保留未声明变量():
    t = PromptTemplate(name="t", content="Hello {{name}}!")
    assert t.render({"name": "Koda"}) == "Hello Koda!"


def test_template_缺少必需变量报错():
    t = PromptTemplate(name="t", content="Hello {{name}}!", variables=("name",))
    with pytest.raises(PromptRenderError):
        t.render({})


def test_template_多行内容保留():
    content = "line1\nline2\n{{var}}"
    t = PromptTemplate(name="t", content=content)
    assert t.render({"var": "end"}) == "line1\nline2\nend"


def test_template_标签读取():
    t = PromptTemplate(name="t", content="x", tags=("a", "b"))
    assert t.tags == ("a", "b")

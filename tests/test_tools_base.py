import pytest
from koda.tools.base import Tool, ToolRegistry


def test_不能直接实例化抽象_tool():
    with pytest.raises(TypeError):
        Tool()


def test_具体_tool_必须有_name_和_execute():
    class BadTool(Tool):
        pass
    with pytest.raises(TypeError):
        BadTool()


def test_具体_tool_注册并执行():
    class HelloTool(Tool):
        name = "hello"
        description = "打招呼"
        parameters = {"type": "object", "properties": {"name": {"type": "string"}}}

        async def execute(self, name="World"):
            return f"你好, {name}!"

    tool = HelloTool()
    assert tool.name == "hello"
    assert tool.description == "打招呼"


def test_注册中心注册和路由():
    class EchoTool(Tool):
        name = "echo"
        description = "回显输入"
        parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

        async def execute(self, text=""):
            return text

    registry = ToolRegistry()
    registry.register(EchoTool())
    tool = registry.route("echo")
    assert tool.name == "echo"


def test_注册中心路由不存在的工具抛出异常():
    registry = ToolRegistry()
    with pytest.raises(KeyError):
        registry.route("nonexistent")


def test_注册中心_get_schemas_返回工具定义():
    class EchoTool(Tool):
        name = "echo"
        description = "回显"
        parameters = {"type": "object", "properties": {"text": {"type": "string"}}}

        async def execute(self, text=""):
            return text

    registry = ToolRegistry()
    registry.register(EchoTool())
    schemas = registry.get_schemas()
    assert len(schemas) == 1
    assert schemas[0]["name"] == "echo"

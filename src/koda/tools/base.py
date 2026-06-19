"""Tool 基类和注册中心。"""
from abc import ABC, abstractmethod


class Tool(ABC):
    name: str
    description: str
    parameters: dict  # 工具参数的 JSON Schema

    @abstractmethod
    async def execute(self, **kwargs) -> str:
        """执行工具，返回结果字符串。"""
        ...


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def route(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"工具 '{name}' 未注册")
        return self._tools[name]

    def get_schemas(self) -> list[dict]:
        schemas = []
        for tool in self._tools.values():
            schemas.append({
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.parameters,
            })
        return schemas

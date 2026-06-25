"""MCP 工具适配器。"""
from koda.tools.base import Tool
from koda.mcp.session import MCPClientSession, MCPConnectionError


class MCPTool(Tool):
    """单个 MCP 工具的适配器，模仿 SpawnAgentTool 的依赖注入模式。"""

    def __init__(
        self,
        session: MCPClientSession,
        server_name: str,
        tool_schema: dict,
        readonly: bool,
        registered_name: str,
    ):
        self._session = session
        self._server_name = server_name
        self._remote_name = tool_schema["name"]
        self.name = registered_name
        self.description = tool_schema.get("description", "")
        self.parameters = tool_schema.get("inputSchema", {"type": "object"})
        self.readonly = readonly

    async def execute(self, **kwargs) -> str:
        try:
            return await self._session.call_tool(self._remote_name, kwargs)
        except MCPConnectionError as e:
            return f"错误: MCP server '{self._server_name}' 调用失败: {e}"


class ReadResourceTool(Tool):
    """内置工具：读取 MCP server 暴露的资源，按 URI 寻址。"""

    name = "read_resource"
    parameters = {
        "type": "object",
        "properties": {
            "uri": {"type": "string", "description": "资源 URI"},
        },
        "required": ["uri"],
    }

    def __init__(self, mcp_registry):
        self._registry = mcp_registry
        self.description = (
            f"读取 MCP server 暴露的资源。可用资源 URI：\n"
            f"{mcp_registry.build_resource_catalog()}"
        )

    async def execute(self, uri: str = "") -> str:
        if not uri:
            return "错误：请提供 'uri' 参数。"
        try:
            return await self._registry.read_resource_by_uri(uri)
        except MCPConnectionError as e:
            return f"错误: 读取资源失败: {e}"


class UseMcpPromptTool(Tool):
    """内置工具：调用 MCP server 的 Prompt template，取回消息列表拍平为文本。"""

    name = "use_mcp_prompt"
    parameters = {
        "type": "object",
        "properties": {
            "server": {"type": "string", "description": "MCP server 名称"},
            "name": {"type": "string", "description": "Prompt template 名称"},
            "args": {"type": "object", "description": "Prompt 参数（可选）"},
        },
        "required": ["server", "name"],
    }

    def __init__(self, mcp_registry):
        self._registry = mcp_registry
        self.description = "调用 MCP server 的 Prompt template，取回消息列表拍平为文本。"

    async def execute(self, server: str = "", name: str = "", args: dict | None = None) -> str:
        if not server or not name:
            return "错误：请提供 'server' 和 'name' 参数。"
        try:
            messages = await self._registry.get_prompt(server, name, args or {})
            return "\n\n".join(f"[{m['role']}] {m['content']}" for m in messages)
        except MCPConnectionError as e:
            return f"错误: {e}"

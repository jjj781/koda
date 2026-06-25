"""MCP 注册中心：聚合多个 server，提供并行发现 + 批量注册。"""
import asyncio
import hashlib
import logging
from typing import Callable

from koda.mcp.config import MCPConfig, MCPServerConfig
from koda.mcp.session import MCPClientSession, MCPConnectionError
from koda.mcp.tools import MCPTool
from koda.tools.base import ToolRegistry

logger = logging.getLogger(__name__)


class MCPRegistry:
    """聚合多个 MCPClientSession，提供并行发现 + 批量注册到 ToolRegistry。"""

    MAX_NAME_LEN = 64
    BUILTIN_READONLY_TOOLS = {"read_resource"}

    def __init__(self, config: MCPConfig):
        self._config = config
        self._sessions: dict[str, MCPClientSession] = {
            name: MCPClientSession(cfg)
            for name, cfg in config.servers.items()
            if cfg.enabled
        }
        self._name_map: dict[str, tuple[str, str]] = {}  # registered_name -> (server, remote_name)
        self._compress_map: dict[str, str] = {}           # remote_full_name -> registered_name (compressed)
        self._tools: list[MCPTool] = []
        self._resource_catalog: dict[str, list[dict]] = {}  # server -> [{uri, name, description, mimeType}]
        self._uri_to_server: dict[str, str] = {}            # uri -> server_name
        self._prompt_catalog: dict[str, list[dict]] = {}    # server -> [{name, description, arguments}]

    async def discover_and_build(
        self, registry: ToolRegistry,
    ) -> tuple[list[MCPTool], dict[str, Exception]]:
        """对所有 enabled server 并行 list_tools，构造 MCPTool 注册进 registry。

        返回 (成功工具列表, {server_name: 异常})。失败 server 不拖垮其他。
        """
        results = await asyncio.gather(
            *[self._discover_server(name, session) for name, session in self._sessions.items()],
            return_exceptions=False,
        )

        errors: dict[str, Exception] = {}
        for name, result in results:
            if isinstance(result, Exception):
                errors[name] = result
                continue
            for tool_schema in result:
                registered_name = self._make_registered_name(name, tool_schema["name"])
                mcp_tool = MCPTool(
                    session=self._sessions[name],
                    server_name=name,
                    tool_schema=tool_schema,
                    readonly=self._config.servers[name].readonly,
                    registered_name=registered_name,
                )
                self._name_map[registered_name] = (name, tool_schema["name"])
                self._tools.append(mcp_tool)
                registry.register(mcp_tool)

        return self._tools, errors

    async def discover_resources(self) -> None:
        """对所有 enabled server 并行 list_resources，建 URI→server 映射。"""
        results = await asyncio.gather(
            *[self._list_resources_server(name, session) for name, session in self._sessions.items()],
            return_exceptions=False,
        )
        for name, result in results:
            if isinstance(result, Exception):
                logger.debug("MCP server '%s' 资源发现失败: %s", name, result)
                continue
            self._resource_catalog[name] = result
            for r in result:
                self._uri_to_server[r["uri"]] = name

    async def discover_prompts(self) -> None:
        """对所有 enabled server 并行 list_prompts，存内部映射。"""
        results = await asyncio.gather(
            *[self._list_prompts_server(name, session) for name, session in self._sessions.items()],
            return_exceptions=False,
        )
        for name, result in results:
            if isinstance(result, Exception):
                logger.debug("MCP server '%s' prompt 发现失败: %s", name, result)
                continue
            self._prompt_catalog[name] = result

    def build_resource_catalog(self) -> str:
        """把所有 server 的资源 URI 清单拼成文本，供 ReadResourceTool.description 使用。"""
        if not self._resource_catalog:
            return "（暂无可用资源）"
        lines = []
        for server, resources in self._resource_catalog.items():
            for r in resources:
                desc = f" — {r['description']}" if r.get("description") else ""
                lines.append(f"  {r['uri']}{desc}")
        return "\n".join(lines) if lines else "（暂无可用资源）"

    async def read_resource_by_uri(self, uri: str) -> str:
        """按 URI 路由到对应 server 的 read_resource。"""
        server = self._uri_to_server.get(uri)
        if server is None:
            # 回退：遍历所有 server 尝试
            for name, session in self._sessions.items():
                try:
                    return await session.read_resource(uri)
                except MCPConnectionError:
                    continue
            raise MCPConnectionError("unknown", f"未找到资源 URI: {uri}")
        session = self._sessions.get(server)
        if session is None:
            raise MCPConnectionError(server, f"server '{server}' 不可用")
        return await session.read_resource(uri)

    async def get_prompt(self, server: str, name: str, arguments: dict) -> list[dict]:
        """路由到指定 server 的 get_prompt。"""
        session = self._sessions.get(server)
        if session is None:
            raise MCPConnectionError(server, f"server '{server}' 不可用")
        return await session.get_prompt(name, arguments)

    def list_all_prompts(self) -> list[tuple[str, str, str]]:
        """返回 [(server, prompt_name, description)] 供 /mcp 命令列出。"""
        result = []
        for server, prompts in self._prompt_catalog.items():
            for p in prompts:
                result.append((server, p["name"], p.get("description", "")))
        return result

    def auto_approve_tools(self) -> set[str]:
        """返回所有 auto_approve server 的工具 registered_name 集合，供 PermissionEngine。"""
        result = set()
        for mcp_tool in self._tools:
            server_cfg = self._config.servers.get(mcp_tool._server_name)
            if server_cfg and server_cfg.auto_approve:
                result.add(mcp_tool.name)
        return result

    def readonly_judge(self) -> Callable[[str], bool]:
        """只读判定回调：查工具→server→config.readonly。read_resource 硬编码判只读。"""
        tool_map = {t.name: t for t in self._tools}

        def _judge(tool_name: str) -> bool:
            if tool_name in self.BUILTIN_READONLY_TOOLS:
                return True
            mcp_tool = tool_map.get(tool_name)
            if mcp_tool is not None:
                server_cfg = self._config.servers.get(mcp_tool._server_name)
                if server_cfg and server_cfg.readonly:
                    return True
            return False

        return _judge

    async def close_all(self) -> None:
        """关闭所有 server 连接。"""
        for session in self._sessions.values():
            try:
                await session.close()
            except Exception as e:
                logger.debug("关闭 MCP session 时出错: %s", e)

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    async def _discover_server(
        self, name: str, session: MCPClientSession,
    ) -> tuple[str, list[dict] | Exception]:
        """单个 server 的 list_tools，返回 (name, tools | exception)。"""
        try:
            tools = await session.list_tools()
            return name, tools
        except Exception as e:
            return name, e

    async def _list_resources_server(
        self, name: str, session: MCPClientSession,
    ) -> tuple[str, list[dict] | Exception]:
        try:
            resources = await session.list_resources()
            return name, resources
        except Exception as e:
            return name, e

    async def _list_prompts_server(
        self, name: str, session: MCPClientSession,
    ) -> tuple[str, list[dict] | Exception]:
        try:
            prompts = await session.list_prompts()
            return name, prompts
        except Exception as e:
            return name, e

    def _make_registered_name(self, server: str, remote: str) -> str:
        """mcp__{server}__{remote}；超 64 字符用 mcp__{server}__{sha1(remote)[:8]} 压缩。"""
        full = f"mcp__{server}__{remote}"
        if len(full) <= self.MAX_NAME_LEN:
            # 检查碰撞
            if full not in self._compress_map:
                self._compress_map[full] = full
            return full

        # 需要压缩
        short_hash = hashlib.sha1(remote.encode()).hexdigest()[:8]
        compressed = f"mcp__{server}__{short_hash}"
        # 碰撞检测：同 server 内 sha1[:8] 撞了就追加序号
        suffix = 2
        while compressed in self._compress_map:
            compressed = f"mcp__{server}__{short_hash}_{suffix}"
            suffix += 1
        self._compress_map[full] = compressed
        return compressed

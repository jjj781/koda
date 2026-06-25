"""MCP 客户端会话：懒建立 + 并发排队 + 空闲关闭。"""
import asyncio
import enum
import logging
from contextlib import AsyncExitStack

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamablehttp_client
from mcp.types import TextContent, ImageContent, EmbeddedResource

from koda.mcp.config import MCPServerConfig

logger = logging.getLogger(__name__)


class MCPConnectionError(Exception):
    """MCP server 连接或调用失败。"""
    def __init__(self, server_name: str, cause: BaseException | str):
        self.server_name = server_name
        self.cause = cause
        super().__init__(f"MCP server '{server_name}': {cause}")


class ConnectionState(enum.Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    READY = "ready"
    CLOSED = "closed"


class MCPClientSession:
    """单个 MCP server 的会话包装。

    职责：懒建立连接、并发排队（per-server 锁）、空闲超时关闭、content 适配。
    持有官方 mcp.ClientSession，对上层暴露 list_tools / call_tool / close。
    """
    IDLE_TIMEOUT = 300  # 5 分钟

    def __init__(self, config: MCPServerConfig):
        self.config = config
        self._state = ConnectionState.DISCONNECTED
        self._lock = asyncio.Lock()
        self._session: ClientSession | None = None
        self._exit_stack: AsyncExitStack | None = None
        self._idle_handle: asyncio.TimerHandle | None = None
        self._last_used: float = 0.0

    async def list_tools(self) -> list[dict]:
        """轻量发现：确保连接后调 tools/list，返回 [{name, description, inputSchema}]。"""
        session = await self._ensure_connected()
        try:
            result = await session.list_tools()
            return [
                {
                    "name": t.name,
                    "description": t.description or "",
                    "inputSchema": t.inputSchema if isinstance(t.inputSchema, dict) else {"type": "object"},
                }
                for t in result.tools
            ]
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def call_tool(self, name: str, arguments: dict) -> str:
        """完整调用：确保连接后调 tools/call，content 适配为 str。"""
        session = await self._ensure_connected()
        try:
            result = await session.call_tool(name, arguments)
            return self._adapt_content(result)
        except MCPConnectionError:
            raise
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def list_resources(self) -> list[dict]:
        """调 resources/list，返回 [{uri, name, description, mimeType}]。"""
        session = await self._ensure_connected()
        try:
            result = await session.list_resources()
            return [
                {
                    "uri": r.uri,
                    "name": r.name,
                    "description": r.description or "",
                    "mimeType": r.mimeType or "",
                }
                for r in result.resources
            ]
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def read_resource(self, uri: str) -> str:
        """调 resources/read，适配 content。"""
        session = await self._ensure_connected()
        try:
            result = await session.read_resource(uri)
            return self._adapt_resource_content(result)
        except MCPConnectionError:
            raise
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def list_prompts(self) -> list[dict]:
        """调 prompts/list，返回 [{name, description, arguments}]。"""
        session = await self._ensure_connected()
        try:
            result = await session.list_prompts()
            return [
                {
                    "name": p.name,
                    "description": p.description or "",
                    "arguments": [a.model_dump() for a in (p.arguments or [])],
                }
                for p in result.prompts
            ]
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def get_prompt(self, name: str, arguments: dict) -> list[dict]:
        """调 prompts/get，返回消息列表 [{role, content}]。"""
        session = await self._ensure_connected()
        try:
            result = await session.get_prompt(name, arguments)
            return [
                {"role": m.role, "content": self._extract_text(m.content)}
                for m in result.messages
            ]
        except MCPConnectionError:
            raise
        except Exception as e:
            self._state = ConnectionState.CLOSED
            raise MCPConnectionError(self.config.name, e) from e

    async def close(self) -> None:
        """关闭连接，释放资源。"""
        self._cancel_idle_timer()
        if self._exit_stack is not None:
            try:
                await self._exit_stack.aclose()
            except Exception as e:
                logger.debug("关闭 MCP session '%s' 时出错: %s", self.config.name, e)
            self._exit_stack = None
        self._session = None
        self._state = ConnectionState.CLOSED

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    async def _ensure_connected(self) -> ClientSession:
        """状态机：锁内只保护握手阶段，握手完释放锁供并发复用。"""
        if self._state == ConnectionState.READY and self._session is not None:
            self._touch()
            return self._session

        async with self._lock:
            # 双重检查：等锁期间可能已被其他协程连接好
            if self._state == ConnectionState.READY and self._session is not None:
                self._touch()
                return self._session

            self._state = ConnectionState.CONNECTING
            try:
                exit_stack = AsyncExitStack()
                self._exit_stack = exit_stack

                if self.config.transport == "stdio":
                    params = StdioServerParameters(
                        command=self.config.command,
                        args=self.config.args,
                    )
                    transport = await exit_stack.enter_async_context(stdio_client(params))
                    read_stream, write_stream = transport
                else:
                    transport = await exit_stack.enter_async_context(
                        streamablehttp_client(self.config.url, headers=self.config.headers)
                    )
                    read_stream, write_stream, _ = transport

                session = await exit_stack.enter_async_context(
                    ClientSession(read_stream, write_stream)
                )
                await session.initialize()

                self._session = session
                self._state = ConnectionState.READY
                self._touch()
                return self._session

            except Exception as e:
                self._state = ConnectionState.CLOSED
                if self._exit_stack is not None:
                    try:
                        await self._exit_stack.aclose()
                    except Exception:
                        pass
                    self._exit_stack = None
                raise MCPConnectionError(self.config.name, e) from e

    def _touch(self) -> None:
        """更新最后使用时间，重置空闲关闭计时器。"""
        import time
        self._last_used = time.monotonic()
        self._cancel_idle_timer()
        self._schedule_idle_close()

    def _schedule_idle_close(self) -> None:
        """安排空闲关闭。"""
        try:
            loop = asyncio.get_running_loop()
            self._idle_handle = loop.call_later(self.IDLE_TIMEOUT, self._on_idle)
        except RuntimeError:
            pass

    def _cancel_idle_timer(self) -> None:
        if self._idle_handle is not None:
            self._idle_handle.cancel()
            self._idle_handle = None

    def _on_idle(self) -> None:
        """空闲超时回调：标记为 CLOSED，下次调用时重建连接。"""
        logger.info("MCP server '%s' 空闲 %ds，关闭连接", self.config.name, self.IDLE_TIMEOUT)
        self._state = ConnectionState.CLOSED
        # 不在回调里 await close()，只标记状态；下次 _ensure_connected 会重建
        # exit_stack 需要在下次连接前清理，在 _ensure_connected 里处理
        if self._exit_stack is not None:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._cleanup_exit_stack())
            except RuntimeError:
                pass

    async def _cleanup_exit_stack(self) -> None:
        if self._exit_stack is not None:
            try:
                await self._exit_stack.aclose()
            except Exception:
                pass
            self._exit_stack = None
            self._session = None

    def _adapt_content(self, result) -> str:
        """将 MCP CallToolResult 的 content 块适配为 str。"""
        parts = []
        for item in result.content:
            if isinstance(item, TextContent):
                parts.append(item.text)
            elif isinstance(item, ImageContent):
                parts.append(f"[image: {item.mimeType}]")
            elif isinstance(item, EmbeddedResource):
                uri = getattr(item, 'uri', 'unknown')
                mime = getattr(item, 'mimeType', '')
                parts.append(f"[resource: {uri}, {mime}]")
            else:
                parts.append(f"[unknown content type: {type(item).__name__}]")
        return "\n".join(parts) if parts else ""

    def _adapt_resource_content(self, result) -> str:
        """将 MCP ReadResourceResult 的 content 块适配为 str。"""
        parts = []
        for item in result.contents:
            if hasattr(item, "text"):
                parts.append(item.text)
            elif hasattr(item, "blob"):
                mime = getattr(item, "mimeType", "unknown")
                parts.append(f"[blob: {mime}]")
            else:
                parts.append(f"[unknown resource content: {type(item).__name__}]")
        return "\n".join(parts) if parts else ""

    def _extract_text(self, content) -> str:
        """提取消息 content 的文本。"""
        if isinstance(content, str):
            return content
        if hasattr(content, "text"):
            return content.text
        if hasattr(content, "type") and content.type == "text":
            return content.text
        return str(content)

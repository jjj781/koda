"""MCP 工具与注册中心测试（用 FakeClientSession stub）。"""
import pytest

from koda.mcp.config import MCPConfig, MCPServerConfig
from koda.mcp.session import MCPConnectionError
from koda.mcp.tools import MCPTool
from koda.mcp.registry import MCPRegistry
from koda.tools.base import ToolRegistry


# --- Stub ---

class FakeMCPClientSession:
    """可控的 MCPClientSession stub，记录调用、可注入失败。"""

    def __init__(self, tools=None, call_result="ok", fail=False):
        self._tools = tools or []
        self._call_result = call_result
        self._fail = fail
        self.call_count = 0
        self.list_tools_count = 0
        self.closed = False

    async def list_tools(self):
        self.list_tools_count += 1
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return self._tools

    async def call_tool(self, name, arguments):
        self.call_count += 1
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return self._call_result

    async def list_resources(self):
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return []

    async def read_resource(self, uri):
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return f"content of {uri}"

    async def list_prompts(self):
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return []

    async def get_prompt(self, name, arguments):
        if self._fail:
            raise MCPConnectionError("test", RuntimeError("boom"))
        return [{"role": "user", "content": f"prompt {name}"}]

    async def close(self):
        self.closed = True


# --- MCPTool tests ---

class TestMCPTool:
    def test_attributes_from_schema(self):
        session = FakeMCPClientSession()
        schema = {
            "name": "read_file",
            "description": "Read a file",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        }
        tool = MCPTool(
            session=session, server_name="fs",
            tool_schema=schema, readonly=True,
            registered_name="mcp__fs__read_file",
        )
        assert tool.name == "mcp__fs__read_file"
        assert tool.description == "Read a file"
        assert tool.readonly is True
        assert tool._remote_name == "read_file"
        assert tool._server_name == "fs"

    async def test_execute_returns_str(self):
        session = FakeMCPClientSession(call_result="file content here")
        schema = {"name": "read_file", "description": "", "inputSchema": {"type": "object"}}
        tool = MCPTool(session=session, server_name="fs", tool_schema=schema,
                       readonly=True, registered_name="mcp__fs__read_file")
        result = await tool.execute(path="foo.txt")
        assert result == "file content here"
        assert session.call_count == 1

    async def test_execute_connection_error_returns_error_text(self):
        session = FakeMCPClientSession(fail=True)
        schema = {"name": "read_file", "description": "", "inputSchema": {"type": "object"}}
        tool = MCPTool(session=session, server_name="fs", tool_schema=schema,
                       readonly=False, registered_name="mcp__fs__read_file")
        result = await tool.execute(path="foo.txt")
        assert "错误" in result
        assert "fs" in result


# --- MCPRegistry tests ---

class TestMCPRegistry:
    def test_make_registered_name_short(self):
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        name = reg._make_registered_name("fs", "read_file")
        assert name == "mcp__fs__read_file"

    def test_make_registered_name_compressed(self):
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        # mcp__fs__ = 9 chars, need remote to push total > 64
        long_remote = "a" * 60
        name = reg._make_registered_name("fs", long_remote)
        assert len(name) <= MCPRegistry.MAX_NAME_LEN
        assert name.startswith("mcp__fs__")
        assert long_remote not in name  # 被压缩了

    def test_make_registered_name_collision(self):
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        # 两个不同的 remote 可能碰撞 sha1[:8]（极小概率），测试追加序号逻辑
        long1 = "x" * 50
        long2 = "y" * 50
        name1 = reg._make_registered_name("fs", long1)
        name2 = reg._make_registered_name("fs", long2)
        # 至少两个名字不相同
        assert name1 != name2

    async def test_discover_and_build_registers_mcp_tools(self):
        tools_schema = [
            {"name": "read_file", "description": "read", "inputSchema": {"type": "object"}},
            {"name": "write_file", "description": "write", "inputSchema": {"type": "object"}},
        ]
        session = FakeMCPClientSession(tools=tools_schema)
        cfg = MCPConfig(servers={
            "fs": MCPServerConfig(name="fs", transport="stdio", command="cmd"),
        })
        reg = MCPRegistry(cfg)
        reg._sessions["fs"] = session  # 注入 stub

        koda_registry = ToolRegistry()
        mcp_tools, errors = await reg.discover_and_build(koda_registry)

        assert len(mcp_tools) == 2
        assert len(errors) == 0
        assert session.list_tools_count == 1

        # 工具注册进了 Koda 的 ToolRegistry
        schemas = koda_registry.get_schemas()
        names = [s["name"] for s in schemas]
        assert "mcp__fs__read_file" in names
        assert "mcp__fs__write_file" in names

    async def test_discover_failure_isolated(self):
        """失败 server 不拖垮其他 server。"""
        good_session = FakeMCPClientSession(
            tools=[{"name": "query", "description": "", "inputSchema": {"type": "object"}}]
        )
        bad_session = FakeMCPClientSession(fail=True)
        cfg = MCPConfig(servers={
            "db": MCPServerConfig(name="db", transport="stdio", command="good"),
            "evil": MCPServerConfig(name="evil", transport="stdio", command="bad"),
        })
        reg = MCPRegistry(cfg)
        reg._sessions["db"] = good_session
        reg._sessions["evil"] = bad_session

        koda_registry = ToolRegistry()
        mcp_tools, errors = await reg.discover_and_build(koda_registry)

        assert len(mcp_tools) == 1  # db 的工具成功
        assert "evil" in errors      # evil 报错
        assert "db" not in errors

    def test_auto_approve_tools(self):
        cfg = MCPConfig(servers={
            "fs": MCPServerConfig(name="fs", transport="stdio", command="cmd", auto_approve=True),
            "db": MCPServerConfig(name="db", transport="stdio", command="cmd", auto_approve=False),
        })
        reg = MCPRegistry(cfg)
        # 模拟已发现的工具
        session = FakeMCPClientSession()
        reg._tools = [
            MCPTool(session, "fs", {"name": "read"}, False, "mcp__fs__read"),
            MCPTool(session, "db", {"name": "query"}, False, "mcp__db__query"),
        ]
        approved = reg.auto_approve_tools()
        assert "mcp__fs__read" in approved
        assert "mcp__db__query" not in approved

    def test_readonly_judge(self):
        cfg = MCPConfig(servers={
            "fs": MCPServerConfig(name="fs", transport="stdio", command="cmd", readonly=True),
            "db": MCPServerConfig(name="db", transport="stdio", command="cmd", readonly=False),
        })
        reg = MCPRegistry(cfg)
        session = FakeMCPClientSession()
        reg._tools = [
            MCPTool(session, "fs", {"name": "read"}, True, "mcp__fs__read"),
            MCPTool(session, "db", {"name": "query"}, False, "mcp__db__query"),
        ]
        judge = reg.readonly_judge()
        assert judge("mcp__fs__read") is True     # readonly server
        assert judge("mcp__db__query") is False    # non-readonly server
        assert judge("read_resource") is True      # 内置只读工具
        assert judge("read_file") is False          # 不在 judge 范围

    async def test_build_resource_catalog(self):
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        reg._resource_catalog = {
            "fs": [
                {"uri": "file:///a.txt", "name": "a.txt", "description": "file A", "mimeType": "text/plain"},
                {"uri": "file:///b.txt", "name": "b.txt", "description": "", "mimeType": "text/plain"},
            ]
        }
        catalog = reg.build_resource_catalog()
        assert "file:///a.txt" in catalog
        assert "file A" in catalog
        assert "file:///b.txt" in catalog

    async def test_read_resource_by_uri(self):
        session = FakeMCPClientSession()
        cfg = MCPConfig(servers={
            "fs": MCPServerConfig(name="fs", transport="stdio", command="cmd"),
        })
        reg = MCPRegistry(cfg)
        reg._sessions["fs"] = session
        reg._uri_to_server["file:///test"] = "fs"

        result = await reg.read_resource_by_uri("file:///test")
        assert result == "content of file:///test"

    async def test_close_all(self):
        s1 = FakeMCPClientSession()
        s2 = FakeMCPClientSession()
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        reg._sessions = {"a": s1, "b": s2}
        await reg.close_all()
        assert s1.closed is True
        assert s2.closed is True


# --- ReadResourceTool tests ---

class TestReadResourceTool:
    def test_name_and_schema(self):
        from koda.mcp.tools import ReadResourceTool
        session = FakeMCPClientSession()
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        tool = ReadResourceTool(reg)
        assert tool.name == "read_resource"
        assert "uri" in tool.parameters["properties"]
        assert "uri" in tool.parameters["required"]

    def test_description_includes_catalog(self):
        from koda.mcp.tools import ReadResourceTool
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        reg._resource_catalog = {
            "fs": [{"uri": "file:///a.txt", "name": "a.txt", "description": "file A", "mimeType": "text/plain"}]
        }
        tool = ReadResourceTool(reg)
        assert "file:///a.txt" in tool.description
        assert "file A" in tool.description

    async def test_execute_returns_content(self):
        from koda.mcp.tools import ReadResourceTool
        session = FakeMCPClientSession()
        cfg = MCPConfig(servers={
            "fs": MCPServerConfig(name="fs", transport="stdio", command="cmd"),
        })
        reg = MCPRegistry(cfg)
        reg._sessions["fs"] = session
        reg._uri_to_server["file:///test"] = "fs"
        tool = ReadResourceTool(reg)
        result = await tool.execute(uri="file:///test")
        assert result == "content of file:///test"

    async def test_execute_empty_uri_returns_error(self):
        from koda.mcp.tools import ReadResourceTool
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        tool = ReadResourceTool(reg)
        result = await tool.execute(uri="")
        assert "错误" in result


# --- UseMcpPromptTool tests ---

class TestUseMcpPromptTool:
    def test_name_and_schema(self):
        from koda.mcp.tools import UseMcpPromptTool
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        tool = UseMcpPromptTool(reg)
        assert tool.name == "use_mcp_prompt"
        assert "server" in tool.parameters["properties"]
        assert "name" in tool.parameters["properties"]

    async def test_execute_flatten_messages(self):
        from koda.mcp.tools import UseMcpPromptTool
        session = FakeMCPClientSession()
        cfg = MCPConfig(servers={
            "srv": MCPServerConfig(name="srv", transport="stdio", command="cmd"),
        })
        reg = MCPRegistry(cfg)
        reg._sessions["srv"] = session
        tool = UseMcpPromptTool(reg)
        result = await tool.execute(server="srv", name="code_review", args={"file": "foo.py"})
        assert "[user]" in result
        assert "prompt code_review" in result

    async def test_execute_missing_params(self):
        from koda.mcp.tools import UseMcpPromptTool
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        tool = UseMcpPromptTool(reg)
        result = await tool.execute(server="", name="")
        assert "错误" in result

    async def test_execute_server_not_found(self):
        from koda.mcp.tools import UseMcpPromptTool
        cfg = MCPConfig(servers={})
        reg = MCPRegistry(cfg)
        tool = UseMcpPromptTool(reg)
        result = await tool.execute(server="nonexistent", name="foo")
        assert "错误" in result

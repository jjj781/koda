"""MCP 配置加载与合并。"""
import json
import logging
import warnings
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """单个 MCP server 的配置。"""
    name: str
    transport: str            # "stdio" | "http"
    command: str | None = None
    args: list[str] = field(default_factory=list)
    url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    enabled: bool = True
    auto_approve: bool = False
    readonly: bool = False


@dataclass
class MCPConfig:
    """所有 MCP server 的配置集合。"""
    servers: dict[str, MCPServerConfig] = field(default_factory=dict)


def _parse_server(name: str, data: dict) -> MCPServerConfig | None:
    """解析单个 server 配置，非法返回 None 并记 warning。"""
    transport = data.get("transport", "")
    if transport not in ("stdio", "http"):
        logger.warning("MCP server '%s': transport 必须为 'stdio' 或 'http'，已跳过", name)
        return None
    if transport == "stdio" and not data.get("command"):
        logger.warning("MCP server '%s': stdio 必须有 command，已跳过", name)
        return None
    if transport == "http" and not data.get("url"):
        logger.warning("MCP server '%s': http 必须有 url，已跳过", name)
        return None
    return MCPServerConfig(
        name=name,
        transport=transport,
        command=data.get("command"),
        args=data.get("args", []),
        url=data.get("url"),
        headers=data.get("headers", {}),
        enabled=data.get("enabled", True),
        auto_approve=data.get("auto_approve", False),
        readonly=data.get("readonly", False),
    )


def load_mcp_config(project_dir: Path, user_home: Path | None = None) -> MCPConfig:
    """合并 ~/.koda/mcp.json 和 <project>/.koda/mcp.json，项目级整体覆盖同名 server。

    文件不存在返回空 MCPConfig。非法 server 记 warning 跳过。
    """
    user_home = user_home or Path.home()
    user_path = user_home / ".koda" / "mcp.json"
    project_path = project_dir / ".koda" / "mcp.json"

    user_servers = _load_file(user_path)
    project_servers = _load_file(project_path)

    # 项目级整体覆盖同名 server
    merged = {**user_servers, **project_servers}
    return MCPConfig(servers=merged)


def _load_file(path: Path) -> dict[str, MCPServerConfig]:
    """读取 JSON 文件并解析 server 配置，文件不存在返回空 dict。"""
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("MCP 配置文件 %s 读取失败: %s，已跳过", path, e)
        return {}

    servers_raw = raw.get("servers", {})
    result: dict[str, MCPServerConfig] = {}
    for name, data in servers_raw.items():
        cfg = _parse_server(name, data)
        if cfg is not None:
            result[name] = cfg
    return result

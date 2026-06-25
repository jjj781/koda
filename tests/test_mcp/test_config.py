"""MCP 配置加载测试。"""
import json
from pathlib import Path

from koda.mcp.config import load_mcp_config, MCPServerConfig


def test_load_empty_when_no_files(tmp_path):
    cfg = load_mcp_config(tmp_path)
    assert cfg.servers == {}


def test_load_project_config(tmp_path):
    mcp_dir = tmp_path / ".koda"
    mcp_dir.mkdir()
    (mcp_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "fs": {
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
            }
        }
    }), encoding="utf-8")
    cfg = load_mcp_config(tmp_path)
    assert "fs" in cfg.servers
    assert cfg.servers["fs"].transport == "stdio"
    assert cfg.servers["fs"].command == "npx"
    assert cfg.servers["fs"].auto_approve is False
    assert cfg.servers["fs"].readonly is False


def test_project_overrides_user(tmp_path):
    """项目级覆盖用户级同名 server。"""
    user_home = tmp_path / "home"
    user_home.mkdir()
    user_dir = user_home / ".koda"
    user_dir.mkdir()
    (user_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "fs": {"transport": "stdio", "command": "old-cmd"},
            "db": {"transport": "stdio", "command": "db-cmd"},
        }
    }), encoding="utf-8")

    proj_dir = tmp_path / ".koda"
    proj_dir.mkdir()
    (proj_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "fs": {"transport": "stdio", "command": "new-cmd"},
        }
    }), encoding="utf-8")

    cfg = load_mcp_config(tmp_path, user_home)
    # fs 被项目级覆盖
    assert cfg.servers["fs"].command == "new-cmd"
    # db 未被覆盖，保留用户级
    assert cfg.servers["db"].command == "db-cmd"


def test_invalid_transport_skipped(tmp_path):
    mcp_dir = tmp_path / ".koda"
    mcp_dir.mkdir()
    (mcp_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "bad": {"transport": "tcp"},
            "good": {"transport": "stdio", "command": "cmd"},
        }
    }), encoding="utf-8")
    cfg = load_mcp_config(tmp_path)
    assert "bad" not in cfg.servers
    assert "good" in cfg.servers


def test_stdio_missing_command_skipped(tmp_path):
    mcp_dir = tmp_path / ".koda"
    mcp_dir.mkdir()
    (mcp_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "bad": {"transport": "stdio"},
        }
    }), encoding="utf-8")
    cfg = load_mcp_config(tmp_path)
    assert "bad" not in cfg.servers


def test_http_missing_url_skipped(tmp_path):
    mcp_dir = tmp_path / ".koda"
    mcp_dir.mkdir()
    (mcp_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "bad": {"transport": "http"},
        }
    }), encoding="utf-8")
    cfg = load_mcp_config(tmp_path)
    assert "bad" not in cfg.servers


def test_auto_approve_and_readonly(tmp_path):
    mcp_dir = tmp_path / ".koda"
    mcp_dir.mkdir()
    (mcp_dir / "mcp.json").write_text(json.dumps({
        "servers": {
            "fs": {
                "transport": "stdio",
                "command": "cmd",
                "auto_approve": True,
                "readonly": True,
            }
        }
    }), encoding="utf-8")
    cfg = load_mcp_config(tmp_path)
    assert cfg.servers["fs"].auto_approve is True
    assert cfg.servers["fs"].readonly is True

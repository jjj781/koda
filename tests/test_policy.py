"""策略文件测试。"""
import yaml
from pathlib import Path

from koda.permissions.policy import load_policy, merge_policy, Policy


def test_load_default_policy():
    policy = load_policy(Path("/nonexistent/policy.yml"))
    assert policy.mode == "accept-edits"
    assert policy.blacklist_commands == []


def test_load_policy_from_file(tmp_path):
    path = tmp_path / "policy.yml"
    path.write_text(
        yaml.safe_dump({
            "permission_mode": "ask",
            "sandbox": {"root": "/tmp/project"},
            "blacklist": {
                "commands": ["dangerous"],
                "paths": ["secret"],
            },
        }),
        encoding="utf-8",
    )
    policy = load_policy(path)
    assert policy.mode == "ask"
    assert policy.sandbox_root == "/tmp/project"
    assert "dangerous" in policy.blacklist_commands
    assert "secret" in policy.blacklist_paths


def test_merge_policy_keeps_builtin():
    user = Policy(
        mode="bypass",
        blacklist_commands=["custom"],
        blacklist_paths=["custom_path"],
    )
    merged = merge_policy(user)
    assert merged.mode == "bypass"
    assert any("rm" in c for c in merged.blacklist_commands)
    assert "custom" in merged.blacklist_commands
    assert "custom_path" in merged.blacklist_paths


# --- Slice 0: MCP 工具名黑名单策略测试 ---


def test_load_policy_blacklist_tools(tmp_path):
    path = tmp_path / "policy.yml"
    path.write_text(
        yaml.safe_dump({
            "blacklist": {
                "tools": ["mcp__evil__*", "mcp__db__drop_table"],
            },
        }),
        encoding="utf-8",
    )
    policy = load_policy(path)
    assert policy.blacklist_tools == ["mcp__evil__*", "mcp__db__drop_table"]


def test_load_policy_no_blacklist_tools(tmp_path):
    """没有 blacklist.tools 时默认空列表。"""
    path = tmp_path / "policy.yml"
    path.write_text(yaml.safe_dump({}), encoding="utf-8")
    policy = load_policy(path)
    assert policy.blacklist_tools == []


def test_merge_policy_blacklist_tools():
    user = Policy(
        blacklist_tools=["mcp__evil__*", "custom_tool"],
    )
    merged = merge_policy(user)
    assert "mcp__evil__*" in merged.blacklist_tools
    assert "custom_tool" in merged.blacklist_tools
    # 没有内置工具名黑名单，所以不追加内置项

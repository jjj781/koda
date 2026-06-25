"""权限策略与黑名单定义。"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml


BUILTIN_BLACKLIST_COMMANDS = [
    r"rm\s+-rf",
    r"git\s+reset\s+--hard",
    r"git\s+push\s+--force",
    r"\bDROP\b",
    r"\bDELETE\s+FROM\b",
    r"\bshutdown\b",
    r"\breboot\b",
]

BUILTIN_BLACKLIST_PATHS = [
    r"\.env($|\.)",
    r"\.ssh/",
    r"\.aws/",
    r"\.gnupg/",
    r"id_rsa",
    r"\.pem$",
    r"^/etc/",
]


@dataclass
class Policy:
    """从配置加载的权限策略。"""

    mode: str = "accept-edits"
    sandbox_root: str | None = None
    blacklist_commands: list[str] = field(default_factory=list)
    blacklist_paths: list[str] = field(default_factory=list)
    blacklist_tools: list[str] = field(default_factory=list)


def load_policy(path: Path) -> Policy:
    """从 YAML 文件加载策略；文件不存在返回默认策略。"""
    if not path.exists():
        return Policy()

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    blacklist = data.get("blacklist", {})
    return Policy(
        mode=data.get("permission_mode", "accept-edits"),
        sandbox_root=data.get("sandbox", {}).get("root"),
        blacklist_commands=blacklist.get("commands", []),
        blacklist_paths=blacklist.get("paths", []),
        blacklist_tools=blacklist.get("tools", []),
    )


def merge_policy(policy: Policy) -> Policy:
    """合并用户策略与内置默认值；内置黑名单始终保留。"""
    return Policy(
        mode=policy.mode,
        sandbox_root=policy.sandbox_root,
        blacklist_commands=BUILTIN_BLACKLIST_COMMANDS + policy.blacklist_commands,
        blacklist_paths=BUILTIN_BLACKLIST_PATHS + policy.blacklist_paths,
        blacklist_tools=policy.blacklist_tools,
    )

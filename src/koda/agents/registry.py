"""Agent 角色注册表——扫描磁盘上的角色包，提供清单文本。"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

_SCAN_DIRS = (".koda",)        # 项目级 / 用户级共享目录前缀
_AGENTS_DIR = "agents"         # <root>/.koda/agents/<name>/AGENT.md


@dataclass(frozen=True)
class AgentProfile:
    """一个 Agent 角色的解析结果。"""
    name: str
    description: str
    system_prefix: str = ""
    allowed_tools: list[str] = field(default_factory=list)
    mode: str = ""  # "" 表示继承父 agent 的 permission_mode


class AgentRegistry:
    """Agent 角色注册表——扫描、存储、查询。"""

    def __init__(self) -> None:
        self._profiles: dict[str, AgentProfile] = {}

    # ------------------------------------------------------------------
    # 公开属性 / 查询
    # ------------------------------------------------------------------

    @property
    def names(self) -> list[str]:
        """已注册角色名，排序。"""
        return sorted(self._profiles.keys())

    @property
    def is_empty(self) -> bool:
        return not self._profiles

    def get(self, name: str) -> AgentProfile | None:
        return self._profiles.get(name)

    def get_description(self, name: str) -> str:
        p = self._profiles.get(name)
        return p.description if p else ""

    # ------------------------------------------------------------------
    # 清单文本（注入 system prompt）
    # ------------------------------------------------------------------

    _INDEX_META = (
        "## Agent 角色\n"
        "\n"
        "你可以通过 spawn_agent 的 task 参数使用 `@<role>:` 前缀指派以下角色给子 Agent。"
        "每个角色有独立的系统提示词前缀和工具集约束。\n"
        "如果结果不达标，你可以迭代多次 spawn 同一角色直到收敛。\n"
    )

    @property
    def agent_index_text(self) -> str:
        """可注入 system prompt 的角色清单文本；无角色时返回空串。"""
        if not self._profiles:
            return ""
        lines = [self._INDEX_META]
        for name in sorted(self._profiles):
            p = self._profiles[name]
            lines.append(f"- {name}: {p.description}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 扫描
    # ------------------------------------------------------------------

    def scan(self, project_dir: Path, home_dir: Path) -> None:
        """扫描项目级 + 用户级 agents 目录，项目级覆盖用户级同名。"""
        self._profiles.clear()

        user_dir = home_dir / _SCAN_DIRS[0] / _AGENTS_DIR
        project_dir_inner = project_dir / _SCAN_DIRS[0] / _AGENTS_DIR

        # 先扫用户级，再扫项目级（后者覆盖前者）
        for scan_dir in (user_dir, project_dir_inner):
            if not scan_dir.is_dir():
                continue
            for entry in sorted(scan_dir.iterdir()):
                if not entry.is_dir():
                    continue
                self._try_load(entry, is_override=(scan_dir == project_dir_inner and entry.name in self._profiles))

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _try_load(self, agent_dir: Path, *, is_override: bool) -> None:
        """尝试从一个 agent 目录加载角色。失败跳过记 warning。"""
        md_path = agent_dir / "AGENT.md"
        if not md_path.is_file():
            logger.warning("Agent 目录 %s 缺少 AGENT.md，跳过。", agent_dir.name)
            return

        raw = md_path.read_text(encoding="utf-8")
        fm, body = _parse_frontmatter(raw)
        if fm is None:
            return  # 解析失败已记 warning

        name = fm.get("name", "")
        if not name:
            logger.warning("Agent '%s' 的 AGENT.md 缺少 name 字段，跳过。", agent_dir.name)
            return
        if name != agent_dir.name:
            logger.warning(
                "Agent '%s' 的 name 字段 '%s' 与目录名不一致，跳过。",
                agent_dir.name, name,
            )
            return

        description = fm.get("description", "")
        if not description:
            logger.warning("Agent '%s' 的 AGENT.md 缺少 description 字段，跳过。", name)
            return

        allowed = fm.get("allowed_tools") or []
        if not isinstance(allowed, list):
            allowed = []
        mode = fm.get("mode", "")

        profile = AgentProfile(
            name=name,
            description=description,
            system_prefix=body.strip(),
            allowed_tools=allowed,
            mode=mode,
        )
        if is_override:
            logger.info("Agent '%s' 项目级覆盖用户级。", name)
        self._profiles[name] = profile


def _parse_frontmatter(raw: str) -> tuple[dict | None, str]:
    """解析 YAML frontmatter + body；失败返回 (None, "") 并记 warning。"""
    if not raw.startswith("---"):
        logger.warning("AGENT.md 缺少 frontmatter（--- 起始），跳过。")
        return None, ""

    lines = raw.split("\n")
    end_idx = -1
    for i, line in enumerate(lines):
        if i == 0:
            continue
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx < 0:
        logger.warning("AGENT.md 的 frontmatter 未闭合，跳过。")
        return None, ""

    fm_text = "\n".join(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1:])
    try:
        fm = yaml.safe_load(fm_text)
    except yaml.YAMLError as e:
        logger.warning("AGENT.md 的 frontmatter YAML 解析失败: %s，跳过。", e)
        return None, ""

    if not isinstance(fm, dict):
        logger.warning("AGENT.md 的 frontmatter 不是对象，跳过。")
        return None, ""

    return fm, body

"""SkillRegistry：扫描 skill 目录、解析 frontmatter、生成清单文本。"""
import logging
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

SKILL_DIR_NAME = "skills"
SKILL_FILE_NAME = "SKILL.md"


class SkillRegistry:
    """启动时扫描 .koda/skills/ + ~/.koda/skills/，构建 name→路径映射与清单文本。

    项目级同名覆盖用户级。坏 SKILL.md 逐个跳过并记警告。
    进程内不热重载——Skill 是静态本地文件，无运行期变化源。
    """

    def __init__(self) -> None:
        self._skills: dict[str, dict] = {}   # name -> {"description": str, "path": Path}

    def scan(self, project_dir: Path, home_dir: Path) -> None:
        """扫描两个 skill 根目录，项目级覆盖用户级同名。"""
        user_dir = home_dir / ".koda" / SKILL_DIR_NAME
        project_dir = project_dir / ".koda" / SKILL_DIR_NAME

        # 先扫用户级，项目级后扫覆盖同名
        if user_dir.is_dir():
            for d in sorted(user_dir.iterdir()):
                self._scan_one(d, override=False)

        if project_dir.is_dir():
            for d in sorted(project_dir.iterdir()):
                self._scan_one(d, override=True)

    # ---- 公开接口 ----

    def get_path(self, name: str) -> Path | None:
        """返回 skill SKILL.md 的路径；不存在返回 None。"""
        entry = self._skills.get(name)
        return entry["path"] if entry else None

    @property
    def names(self) -> list[str]:
        """所有 skill 名，字母序。"""
        return sorted(self._skills.keys())

    @property
    def is_empty(self) -> bool:
        return not self._skills

    def get_description(self, name: str) -> str:
        """返回 skill 的 description；不存在返回空字符串。"""
        entry = self._skills.get(name)
        return entry["description"] if entry else ""

    @property
    def skill_index_text(self) -> str:
        """注入 system prompt 的清单文本。无 skill 时返回空字符串。"""
        if self.is_empty:
            return ""
        lines = [
            "以下是当前可用的 skill。每个 skill 是一类工作的专家指令。"
            "仅当用户任务与某个 skill 的描述高度相关时，才调用 read_skill(name) 读取该 skill 的完整指令内容；"
            "否则不要主动读取。",
            "",
        ]
        for name in self.names:
            desc = self._skills[name]["description"]
            lines.append(f"- {name}: {desc}")
        return "\n".join(lines)

    # ---- 内部 ----

    def _scan_one(self, skill_dir: Path, *, override: bool) -> None:
        """扫描单个 skill 目录，坏的跳过记 warning。"""
        if not skill_dir.is_dir():
            return

        name = skill_dir.name
        md_path = skill_dir / SKILL_FILE_NAME
        if not md_path.is_file():
            logger.warning("Skill '%s': 目录下无 SKILL.md，已跳过（%s）", name, md_path)
            return

        try:
            raw = md_path.read_text(encoding="utf-8")
        except OSError as e:
            logger.warning("Skill '%s': SKILL.md 读取失败: %s，已跳过", name, e)
            return

        meta = self._parse_frontmatter(raw, name)
        if meta is None:
            return

        if override and name in self._skills:
            logger.info("Skill '%s': 项目级覆盖用户级", name)

        self._skills[name] = {"description": meta["description"], "path": md_path}

    @staticmethod
    def _parse_frontmatter(text: str, dir_name: str) -> dict | None:
        """解析 YAML frontmatter，返回 {"name": str, "description": str} 或 None（跳过）。"""
        lines = text.split("\n")
        if not lines or lines[0].strip() != "---":
            logger.warning("Skill '%s': SKILL.md 无 YAML frontmatter，已跳过", dir_name)
            return None

        close_idx = -1
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                close_idx = i
                break

        if close_idx == -1:
            logger.warning("Skill '%s': YAML frontmatter 未闭合，已跳过", dir_name)
            return None

        raw_yaml = "\n".join(lines[1:close_idx]).strip()
        if not raw_yaml:
            logger.warning("Skill '%s': YAML frontmatter 为空，已跳过", dir_name)
            return None

        try:
            data = yaml.safe_load(raw_yaml)
        except yaml.YAMLError as e:
            logger.warning("Skill '%s': YAML 解析失败: %s，已跳过", dir_name, e)
            return None

        if not isinstance(data, dict):
            logger.warning("Skill '%s': YAML frontmatter 不是对象，已跳过", dir_name)
            return None

        name = data.get("name")
        if not name or not isinstance(name, str):
            logger.warning("Skill '%s': frontmatter 缺少 name，已跳过", dir_name)
            return None

        if name != dir_name:
            logger.warning(
                "Skill '%s': frontmatter name '%s' 与目录名不一致，已跳过",
                dir_name, name,
            )
            return None

        desc = data.get("description")
        if not desc or not isinstance(desc, str):
            logger.warning("Skill '%s': frontmatter 缺少 description，已跳过", dir_name)
            return None

        return {"name": name, "description": desc.strip()}

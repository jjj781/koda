"""搜索工具——按内容 grep 或按文件名 glob。"""
import asyncio
import locale
import re
from pathlib import Path
from koda.tools.base import Tool

_SYS_ENCODING = locale.getpreferredencoding(do_setlocale=False) or "utf-8"


def _read_text(path: Path) -> str:
    """尝试系统编码读取，失败回退 UTF-8。"""
    try:
        return path.read_text(encoding=_SYS_ENCODING)
    except (UnicodeDecodeError, LookupError):
        return path.read_text(encoding="utf-8", errors="replace")


class SearchTool(Tool):
    name = "search"
    description = (
        "在目录中搜索文件。mode='grep' 按正则匹配文件内容，"
        "mode='glob' 按文件名模式匹配（如 '*.py'、'**/*.ts'）。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "正则（grep）或 glob 模式（glob）"},
            "path": {"type": "string", "description": "搜索的目录或文件"},
            "mode": {
                "type": "string",
                "enum": ["grep", "glob"],
                "description": "搜索模式：grep 按内容搜，glob 按文件名搜",
            },
        },
        "required": ["pattern", "path", "mode"],
    }

    async def execute(self, pattern: str, path: str, mode: str) -> str:
        try:
            base = Path(path)
            if mode == "grep":
                return await asyncio.to_thread(self._grep, pattern, base)
            elif mode == "glob":
                return await asyncio.to_thread(self._glob, pattern, base)
            else:
                return f"未知模式: {mode}"
        except Exception as e:
            return f"搜索出错: {e}"

    def _grep(self, pattern: str, base: Path) -> str:
        results = []
        targets = [base] if base.is_file() else list(base.rglob("*"))
        compiled = re.compile(pattern)
        for f in targets:
            if not f.is_file():
                continue
            try:
                for i, line in enumerate(_read_text(f).splitlines(), 1):
                    if compiled.search(line):
                        results.append(f"{f}:{i}: {line.strip()}")
            except Exception:
                continue
        return "\n".join(results) if results else "未找到匹配。"

    def _glob(self, pattern: str, base: Path) -> str:
        matches = sorted(base.glob(pattern))
        rel_matches = [str(m.relative_to(base)) for m in matches if m.is_file()]
        return "\n".join(rel_matches) if rel_matches else "未找到文件。"

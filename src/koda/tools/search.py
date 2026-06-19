"""搜索工具——按内容 grep 或按文件名 glob。"""
import asyncio
import re
from pathlib import Path
from koda.tools.base import Tool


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
                for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    if compiled.search(line):
                        results.append(f"{f}:{i}: {line.strip()}")
            except Exception:
                continue
        return "\n".join(results) if results else "未找到匹配。"

    def _glob(self, pattern: str, base: Path) -> str:
        matches = sorted(base.glob(pattern))
        rel_matches = [str(m.relative_to(base)) for m in matches if m.is_file()]
        return "\n".join(rel_matches) if rel_matches else "未找到文件。"

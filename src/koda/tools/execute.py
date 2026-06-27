"""Shell 命令执行工具。"""
import asyncio
import locale
from pathlib import Path
from typing import Callable
from koda.tools.base import Tool

EXECUTE_TIMEOUT = 60  # 秒

# 系统编码：Windows 中文环境返回 cp936 (GBK)，其他返回 UTF-8
_SYS_ENCODING = locale.getpreferredencoding(do_setlocale=False) or "utf-8"


def _safe_decode(data: bytes) -> str:
    """尝试系统编码，失败则用 UTF-8 兜底。"""
    try:
        return data.decode(_SYS_ENCODING)
    except (UnicodeDecodeError, LookupError):
        return data.decode("utf-8", errors="replace")


class ExecuteTool(Tool):
    name = "execute"
    description = "执行 shell 命令并返回输出。"
    parameters = {
        "type": "object",
        "properties": {
            "cmd": {"type": "string", "description": "要执行的 shell 命令"}
        },
        "required": ["cmd"],
    }

    def __init__(self, cwd_provider: Callable[[], Path] | None = None) -> None:
        self._cwd_provider = cwd_provider

    async def execute(self, cmd: str) -> str:
        try:
            cwd = self._cwd_provider() if self._cwd_provider else None
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(cwd) if cwd else None,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=EXECUTE_TIMEOUT
            )
            if proc.returncode != 0:
                return f"错误（退出码 {proc.returncode}）: {_safe_decode(stderr).strip()}"
            return _safe_decode(stdout).strip() or "OK"
        except asyncio.TimeoutError:
            return f"错误：命令超时（{EXECUTE_TIMEOUT}s）: {cmd}"
        except Exception as e:
            return f"执行命令出错: {e}"

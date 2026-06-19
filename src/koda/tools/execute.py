"""Shell 命令执行工具。"""
import asyncio
from koda.tools.base import Tool

EXECUTE_TIMEOUT = 60  # 秒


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

    async def execute(self, cmd: str) -> str:
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=EXECUTE_TIMEOUT
            )
            if proc.returncode != 0:
                return f"错误（退出码 {proc.returncode}）: {stderr.decode(errors='replace').strip()}"
            return stdout.decode(errors="replace").strip() or "OK"
        except asyncio.TimeoutError:
            return f"错误：命令超时（{EXECUTE_TIMEOUT}s）: {cmd}"
        except Exception as e:
            return f"执行命令出错: {e}"

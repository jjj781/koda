"""危险操作的权限系统。"""
import asyncio

DANGEROUS_PATTERNS = [
    "rm -rf",
    "git reset --hard",
    "git push --force",
    "DROP",
    "DELETE FROM",
    "shutdown",
    "reboot",
]


def is_dangerous(command: str) -> bool:
    """检查 shell 命令是否匹配已知危险模式。"""
    lower = command.lower()
    for pattern in DANGEROUS_PATTERNS:
        if pattern.lower() in lower:
            return True
    return False


async def confirm_action(action_description: str) -> bool:
    """执行前询问用户确认（异步，不阻塞 event loop）。"""
    print(f"\n[警告] {action_description}")
    response = await asyncio.to_thread(
        input, "确认执行？(y/N): "
    )
    return response.strip().lower() in ("y", "yes")

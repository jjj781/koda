"""Worktree 工具——LLM 可调用的 Git worktree 编排入口。

暴露 add/list/goto/remove 四个动作，由注入的 WorktreeManager 执行。
与 /worktree Slash command 并存——前者 LLM 用、后者用户手动用。
"""
from koda.tools.base import Tool
from koda.worktree.manager import WorktreeManager


class WorktreeTool(Tool):
    name = "worktree"
    description = (
        "Git worktree 编排工具。worktree 共享 .git、各自分支，"
        "execute 跑 git 提交落在该 worktree 绑定的分支、主 worktree 看不到工作文件变化。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["add", "list", "goto", "remove"],
                "description": "操作类型：add（创建）、list（列举）、goto（切换活跃 worktree）、remove（删除）"
            },
            "path": {
                "type": "string",
                "description": "add/goto/remove 用的目标路径（相对于启动 cwd 或绝对路径）。list 时可省略。"
            },
            "branch": {
                "type": "string",
                "description": "add 时可选，绑定的分支名。"
            },
        },
        "required": ["action"],
    }

    def __init__(self, manager: WorktreeManager) -> None:
        self._manager = manager

    async def execute(self, action: str, path: str | None = None, branch: str | None = None) -> str:
        if action == "list":
            return await self._manager.list()

        if action == "add":
            if not path:
                return "错误：add 需要指定 path 参数。"
            return await self._manager.add(path, branch=branch)

        if action == "goto":
            if not path:
                return "错误：goto 需要指定 path 参数。"
            return await self._manager.goto(path)

        if action == "remove":
            if not path:
                return "错误：remove 需要指定 path 参数。"
            return await self._manager.remove(path)

        return f"错误：未知 worktree 动作 '{action}'，可用: add/list/goto/remove。"

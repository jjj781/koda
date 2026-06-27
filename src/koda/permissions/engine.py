"""权限决策引擎。"""
import asyncio
import datetime
import inspect
import fnmatch
import json
import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable


class PermissionMode(str, Enum):
    ASK = "ask"
    ACCEPT_EDITS = "accept-edits"
    PLAN = "plan"
    BYPASS = "bypass"


class Decision(Enum):
    ALLOW = "allow"
    DENY = "deny"
    CONFIRM = "confirm"


@dataclass
class Blacklist:
    commands: list[re.Pattern]
    paths: list[re.Pattern]
    tools: list[re.Pattern] = None

    def __post_init__(self):
        if self.tools is None:
            self.tools = []


class AuditLogger:
    """简单的 JSON 行审计日志，按天轮转。"""

    def __init__(self, log_dir: Path | None = None):
        self.log_dir = Path(log_dir or Path.home() / ".koda")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.base = self.log_dir / "audit.log"

    def log(self, event: dict) -> None:
        self._rotate_if_needed()
        with self.base.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    def _rotate_if_needed(self) -> None:
        if not self.base.exists():
            return
        mtime = datetime.datetime.fromtimestamp(self.base.stat().st_mtime)
        now = datetime.datetime.now()
        if mtime.date() != now.date():
            suffix = mtime.strftime("%Y-%m-%d")
            self.base.rename(self.log_dir / f"audit.log.{suffix}")


ConfirmCallback = Callable[[str], bool]


def _default_confirm(prompt: str) -> bool:
    print(prompt)
    return input("允许这次操作？[y/N]: ").strip().lower() in ("y", "yes")


class PermissionEngine:
    """统一的权限决策入口。"""

    def __init__(
        self,
        mode: PermissionMode,
        sandbox_root: Path,
        blacklist: Blacklist,
        audit_logger: AuditLogger,
        interactive: bool = True,
        confirm_callback: ConfirmCallback | None = None,
        auto_approve_tools: set[str] | None = None,
        readonly_tool_judge: Callable[[str], bool] | None = None,
        sandbox_roots_provider: Callable[[], list[Path]] | None = None,
    ):
        self.mode = mode
        self.sandbox_root = sandbox_root.resolve()
        self.blacklist = blacklist
        self.audit = audit_logger
        self.interactive = interactive
        self._confirm_callback = confirm_callback or _default_confirm
        self._session_memory: dict[tuple[str, str], bool] = {}
        self._plan: list[tuple[str, str]] | None = None
        self._auto_approve = auto_approve_tools or set()
        self._readonly_judge = readonly_tool_judge
        self._sandbox_roots_provider = sandbox_roots_provider

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_plan(self, steps: list[tuple[str, str]]) -> None:
        self._plan = steps

    def clear_plan(self) -> None:
        self._plan = None

    def waiting_for_plan(self) -> bool:
        return self.mode == PermissionMode.PLAN and self._plan is None

    def copy(self) -> "PermissionEngine":
        """创建一个共享策略但清空会话记忆和 Plan 的副本，用于子 Agent。"""
        return PermissionEngine(
            mode=self.mode,
            sandbox_root=self.sandbox_root,
            blacklist=self.blacklist,
            audit_logger=self.audit,
            interactive=self.interactive,
            confirm_callback=self._confirm_callback,
            auto_approve_tools=self._auto_approve,
            readonly_tool_judge=self._readonly_judge,
            sandbox_roots_provider=self._sandbox_roots_provider,
        )

    def switch_mode(self, mode: PermissionMode) -> None:
        self.mode = mode
        self.audit.log({
            "ts": _now(),
            "event": "mode_switch",
            "mode": mode.value,
        })

    async def authorize(self, tool_name: str, args: dict) -> tuple[bool, str]:
        """返回 (是否允许, 原因/提示)。"""
        if self.mode == PermissionMode.BYPASS:
            reason = self._matches_blacklist(tool_name, self._target(tool_name, args))
            tool_reason = self._matches_tool_blacklist(tool_name)
            if reason or tool_reason:
                self.audit.log({
                    "ts": _now(),
                    "event": "bypass_blacklist",
                    "tool": tool_name,
                    "args": args,
                    "reason": reason or tool_reason,
                })
            return True, ""

        decision, reason = self.check(tool_name, args)

        if decision == Decision.ALLOW:
            return True, ""

        if decision == Decision.DENY:
            self.audit.log({
                "ts": _now(),
                "event": "deny",
                "tool": tool_name,
                "args": args,
                "reason": reason,
                "mode": self.mode.value,
            })
            return False, reason

        # Decision.CONFIRM
        if tool_name in self._auto_approve:
            self.audit.log({
                "ts": _now(),
                "event": "auto_approve_skip",
                "tool": tool_name,
                "args": args,
                "reason": reason,
                "mode": self.mode.value,
            })
            return True, ""

        if not self.interactive:
            msg = "当前为非交互环境，无法确认此操作。"
            self.audit.log({
                "ts": _now(),
                "event": "deny",
                "tool": tool_name,
                "args": args,
                "reason": msg,
                "mode": self.mode.value,
            })
            return False, msg

        target = self._target(tool_name, args)
        key = (tool_name, target)
        if key in self._session_memory:
            return self._session_memory[key], ""

        prompt = self._build_confirm_prompt(tool_name, args, reason)
        approved = await self._call_confirm_callback(prompt)

        self.audit.log({
            "ts": _now(),
            "event": "confirm_approve" if approved else "confirm_deny",
            "tool": tool_name,
            "args": args,
            "reason": reason,
            "mode": self.mode.value,
        })

        if approved:
            self._session_memory[key] = True
        return approved, "操作已被用户取消。"

    def check(self, tool_name: str, args: dict) -> tuple[Decision, str]:
        """返回决策和原因（原因在 DENY/CONFIRM 时使用）。"""
        target = self._target(tool_name, args)

        # 黑名单是底线：写入/执行命中路径黑名单直接拒绝；读取命中路径黑名单需确认。
        blacklist_reason = self._matches_blacklist(tool_name, target)
        if blacklist_reason:
            if tool_name in ("read_file", "search", "read_resource", "read_skill"):
                return Decision.CONFIRM, f"敏感路径：{blacklist_reason}"
            return Decision.DENY, f"命中黑名单：{blacklist_reason}"

        # 工具名黑名单（第三类底线，独立于命令/路径黑名单）
        tool_blacklist_reason = self._matches_tool_blacklist(tool_name)
        if tool_blacklist_reason:
            return Decision.DENY, f"命中工具名黑名单：{tool_blacklist_reason}"

        if self.mode == PermissionMode.ASK:
            return self._check_ask(tool_name, args)

        if self.mode == PermissionMode.ACCEPT_EDITS:
            return self._check_accept_edits(tool_name, args)

        if self.mode == PermissionMode.PLAN:
            return self._check_plan(tool_name, args)

        # BYPASS handled in authorize; fallback
        return Decision.ALLOW, ""

    # ------------------------------------------------------------------
    # Mode-specific helpers
    # ------------------------------------------------------------------
    def _check_ask(self, tool_name: str, args: dict) -> tuple[Decision, str]:
        if tool_name in ("write_file", "execute", "spawn_agent"):
            return Decision.CONFIRM, "Ask permissions 模式要求确认每个修改性操作"

        if tool_name in ("read_file", "search", "read_resource"):
            path = args.get("path", args.get("uri", "."))
            if not self._inside_sandbox(path):
                return Decision.CONFIRM, "越界读取"

        # read_skill 读预扫描注册表数据，name 非文件路径，不走沙箱判定
        if tool_name == "read_skill":
            return Decision.ALLOW, ""

        # worktree: list 只读放行；add/goto/remove 需确认
        if tool_name == "worktree":
            action = args.get("action", "list")
            if action == "list":
                return Decision.ALLOW, ""
            return Decision.CONFIRM, "Ask 模式下 worktree 修改操作需确认"

        # 内置只读工具到此已 ALLOW；未知名/外部工具需确认
        if tool_name in ("read_file", "search", "write_file", "execute", "spawn_agent", "read_resource"):
            return Decision.ALLOW, ""
        return Decision.CONFIRM, "未知工具，需确认"

    def _check_accept_edits(self, tool_name: str, args: dict) -> tuple[Decision, str]:
        if tool_name == "write_file":
            path = args.get("path", ".")
            if self._inside_sandbox(path):
                return Decision.ALLOW, ""
            return Decision.CONFIRM, "写入项目外路径"

        # read_skill 读预扫描注册表数据，name 非文件路径，不走沙箱判定
        if tool_name == "read_skill":
            return Decision.ALLOW, ""

        # worktree: list/add/goto 在 accept-edits 自动放行；remove 需确认
        if tool_name == "worktree":
            action = args.get("action", "list")
            if action in ("list", "add", "goto"):
                return Decision.ALLOW, ""
            return Decision.CONFIRM, "删除 worktree 需要确认"

        if tool_name in ("read_file", "search", "read_resource"):
            path = args.get("path", args.get("uri", "."))
            if self._inside_sandbox(path):
                return Decision.ALLOW, ""
            return Decision.CONFIRM, "读取项目外路径"

        if tool_name in ("execute", "spawn_agent"):
            return Decision.CONFIRM, "执行 shell 命令或生成子 Agent"

        # 内置工具到此已处理；未知名/外部工具默认需确认
        return Decision.CONFIRM, "未知工具，需确认"

    def _check_plan(self, tool_name: str, args: dict) -> tuple[Decision, str]:
        if self._plan is None:
            return Decision.DENY, "Plan mode 下尚未批准 Plan"

        if tool_name in ("read_file", "search", "read_resource"):
            path = args.get("path", args.get("uri", "."))
            if self._inside_sandbox(path):
                return Decision.ALLOW, ""
            return Decision.CONFIRM, "Plan mode 下读取项目外路径"

        # read_skill 读预扫描注册表数据，name 非文件路径，不走沙箱判定
        if tool_name == "read_skill":
            return Decision.ALLOW, ""

        target = self._target(tool_name, args)
        if self._plan_allows(tool_name, target):
            return Decision.ALLOW, ""
        return Decision.CONFIRM, "不在已批准的 Plan 内"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _target(self, tool_name: str, args: dict) -> str:
        if tool_name in ("read_file", "write_file", "search"):
            return args.get("path", ".")
        if tool_name == "read_skill":
            return args.get("name", "")
        if tool_name == "execute":
            return args.get("cmd", "")
        if tool_name == "spawn_agent":
            task = args.get("task", "")
            tasks = args.get("tasks")
            if task:
                return task
            if tasks:
                return tasks[0] if isinstance(tasks, list) else str(tasks)
            return ""
        if tool_name == "read_resource":
            return args.get("uri", "")
        if tool_name == "worktree":
            action = args.get("action", "list")
            path = args.get("path", "")
            return f"{action}:{path}" if path else action
        # 未知工具（含 MCP 外部工具）：返回参数 JSON 文本，供 Plan mode 匹配
        return json.dumps(args, ensure_ascii=False, sort_keys=True)

    def _inside_sandbox(self, path_str: str) -> bool:
        try:
            path = Path(path_str).expanduser().resolve()
        except (RuntimeError, OSError):
            return False
        roots = self._sandbox_roots_provider() if self._sandbox_roots_provider else [self.sandbox_root]
        for root in roots:
            try:
                path.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def _matches_blacklist(self, tool_name: str, target: str) -> str | None:
        if tool_name == "execute":
            for pattern in self.blacklist.commands:
                if pattern.search(target):
                    return f"命令黑名单匹配 {pattern.pattern}"
        # read_resource 的 URI 不是文件路径，不走路径黑名单，只走工具名黑名单
        if tool_name in ("read_file", "write_file", "search"):
            for pattern in self.blacklist.paths:
                if pattern.search(target):
                    return f"路径黑名单匹配 {pattern.pattern}"
        return None

    def _matches_tool_blacklist(self, tool_name: str) -> str | None:
        """工具名黑名单：按 mcp__server__tool 全名或通配匹配，命中返回原因。"""
        for pattern in self.blacklist.tools:
            if pattern.search(tool_name):
                return f"工具名黑名单匹配 {pattern.pattern}"
        return None

    def _plan_allows(self, tool_name: str, target: str) -> bool:
        if self._plan is None:
            return False
        for step_tool, step_pattern in self._plan:
            if step_tool != tool_name:
                continue
            if tool_name in ("read_file", "write_file", "search"):
                if fnmatch.fnmatch(target, step_pattern):
                    return True
            else:
                if re.search(step_pattern, target):
                    return True
        return False

    def _build_confirm_prompt(self, tool_name: str, args: dict, reason: str) -> str:
        lines = [
            "",
            "Koda 请求执行以下操作：",
            f"  工具: {tool_name}",
            f"  参数: {args}",
        ]
        if reason:
            lines.append(f"  原因: {reason}")
        return "\n".join(lines)

    async def _call_confirm_callback(self, prompt: str) -> bool:
        if inspect.iscoroutinefunction(self._confirm_callback):
            return bool(await self._confirm_callback(prompt))
        return bool(await asyncio.to_thread(self._confirm_callback, prompt))


def _now() -> str:
    return datetime.datetime.now().isoformat()


def build_engine(
    mode: str | PermissionMode,
    sandbox_root: Path,
    blacklist_commands: list[str],
    blacklist_paths: list[str],
    interactive: bool = True,
    confirm_callback: ConfirmCallback | None = None,
    blacklist_tools: list[str] | None = None,
    auto_approve_tools: set[str] | None = None,
    readonly_tool_judge: Callable[[str], bool] | None = None,
    sandbox_roots_provider: Callable[[], list[Path]] | None = None,
) -> PermissionEngine:
    """从原始配置构造 PermissionEngine。"""
    if isinstance(mode, str):
        mode = PermissionMode(mode)
    blacklist = Blacklist(
        commands=[re.compile(p, re.IGNORECASE) for p in blacklist_commands],
        paths=[re.compile(p, re.IGNORECASE) for p in blacklist_paths],
        tools=[re.compile(p, re.IGNORECASE) for p in (blacklist_tools or [])],
    )
    return PermissionEngine(
        mode=mode,
        sandbox_root=sandbox_root,
        blacklist=blacklist,
        audit_logger=AuditLogger(),
        interactive=interactive,
        confirm_callback=confirm_callback,
        auto_approve_tools=auto_approve_tools,
        readonly_tool_judge=readonly_tool_judge,
        sandbox_roots_provider=sandbox_roots_provider,
    )

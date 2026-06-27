"""WorktreeManager——Git worktree 编排核心。

持有"活跃 worktree"软状态（不调 os.chdir），供文件类工具读作基准 cwd。
复用 git 原生 worktree，不在内部模拟版本控制。
"""
from __future__ import annotations

import locale
import os
import subprocess
from pathlib import Path

_SYS_ENCODING = locale.getpreferredencoding(do_setlocale=False) or "utf-8"


def _safe_decode(data: bytes) -> str:
    """尝试系统编码，失败回退 UTF-8。"""
    try:
        return data.decode(_SYS_ENCODING)
    except (UnicodeDecodeError, LookupError):
        return data.decode("utf-8", errors="replace")


def _run_git(*args: str, cwd: Path | None = None) -> tuple[int, str, str]:
    """调用 git 命令，返回 (returncode, stdout, stderr)。"""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            check=False,
        )
        return result.returncode, _safe_decode(result.stdout).strip(), _safe_decode(result.stderr).strip()
    except FileNotFoundError:
        return 127, "", "git: command not found"


def _resolve_path(path_str: str, base: Path) -> Path:
    """将路径字符串解析为绝对路径，相对路径相对于 base。"""
    p = Path(path_str)
    if p.is_absolute():
        return p.resolve()
    return (base / p).resolve()


def _detect_git_root(cwd: Path) -> Path | None:
    """检测 cwd 所在 Git 仓库的根目录；不在 Git 仓库返回 None。"""
    rc, out, _ = _run_git("rev-parse", "--show-toplevel", cwd=cwd)
    if rc == 0 and out:
        return Path(out).resolve()
    return None


class WorktreeManager:
    """Git worktree 编排器。

    Parameters
    ----------
    repo_root : Path
        启动时探测到的 Git 仓库根目录（主 worktree 的 Git 根），永远保留。
    startup_cwd : Path
        koda 启动时的工作目录（进程 cwd），相对路径从此算起，固定不变。
    """

    def __init__(self, repo_root: Path, startup_cwd: Path) -> None:
        self._repo_root: Path = repo_root.resolve()
        self._startup_cwd: Path = startup_cwd.resolve()
        # 初始活跃 worktree = 启动 cwd（主 worktree 内）
        self._active_path: Path = self._startup_cwd

    # ------------------------------------------------------------------
    # Public properties
    # ------------------------------------------------------------------

    @property
    def active_path(self) -> Path:
        """当前活跃 worktree 的工作目录路径（只读软状态）。"""
        return self._active_path

    @property
    def repo_root(self) -> Path:
        """永远保留的原仓库根目录（主 worktree 的 Git 根）。"""
        return self._repo_root

    @property
    def startup_cwd(self) -> Path:
        """koda 启动时的工作目录，固定不变，相对路径从此算起。"""
        return self._startup_cwd

    def current_sandbox_roots(self) -> list[Path]:
        """返回当前 Sandbox 准入集：[活跃根, 原仓库根]，去重。

        goto 后活跃根变化，离开即收回；原仓库根永远在内。
        """
        active_root = self._active_path.resolve()
        repo = self._repo_root.resolve()
        if active_root == repo:
            return [repo]
        return [active_root, repo]

    def is_active(self, path: str) -> bool:
        """判断给定路径是否为当前活跃 worktree 根。"""
        return _resolve_path(path, self._startup_cwd) == self._active_path

    # ------------------------------------------------------------------
    # Git worktree 操作（返回文本，不抛异常）
    # ------------------------------------------------------------------

    async def add(self, path: str, branch: str | None = None) -> str:
        """创建新 worktree，相对路径相对于启动 cwd。

        Parameters
        ----------
        path : str
            新 worktree 的路径（相对于启动 cwd 或绝对路径）。
        branch : str | None
            可选，绑定的分支名；None 则沿用当前 HEAD。
        """
        abs_path = _resolve_path(path, self._startup_cwd)
        cmd = ["worktree", "add"]
        if branch:
            cmd += ["-b", branch]
        cmd.append(str(abs_path))
        rc, out, err = _run_git(*cmd, cwd=self._repo_root)
        if rc != 0:
            return f"错误（git worktree add 退出码 {rc}）: {err or out}"
        parts = [f"已创建 worktree: {abs_path}"]
        if branch:
            parts.append(f"分支: {branch}")
        return "；".join(parts)

    async def list(self) -> str:
        """列出当前仓库下所有 worktree。"""
        rc, out, err = _run_git("worktree", "list", "--porcelain", cwd=self._repo_root)
        if rc != 0:
            return f"错误（git worktree list 退出码 {rc}）: {err or out}"
        if not out:
            return "无 worktree。"
        return self._format_list(out)

    async def goto(self, path: str) -> str:
        """切换活跃 worktree，相对路径相对于启动 cwd。

        校验该路径存在于 git worktree list，设置 active_path（软状态）。
        """
        abs_path = _resolve_path(path, self._startup_cwd)
        if not abs_path.is_dir():
            return f"错误：路径不存在或不是目录: {abs_path}"
        # 校验该路径是否在 git worktree list 里
        rc, out, err = _run_git("worktree", "list", "--porcelain", cwd=self._repo_root)
        if rc != 0:
            return f"错误（git worktree list 退出码 {rc}）: {err or out}"
        known = self._parse_worktree_paths(out)
        if str(abs_path) not in [str(p) for p in known]:
            return f"错误：{abs_path} 不是本仓库的 worktree。已知 worktree: {[str(p) for p in known]}"
        self._active_path = abs_path
        return f"已切换活跃 worktree: {abs_path}"

    async def remove(self, path: str) -> str:
        """删除 worktree，相对路径相对于启动 cwd。

        若目标为当前活跃 worktree，直接拒绝。
        """
        abs_path = _resolve_path(path, self._startup_cwd)
        if abs_path == self._active_path:
            return "错误：不能删除当前活跃 worktree，请先 goto 到其他 worktree 或主仓库。"
        rc, out, err = _run_git("worktree", "remove", str(abs_path), cwd=self._repo_root)
        if rc != 0:
            return f"错误（git worktree remove 退出码 {rc}）: {err or out}"
        return f"已删除 worktree: {abs_path}"

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_worktree_paths(porcelain: str) -> list[Path]:
        """从 git worktree list --porcelain 输出解析所有 worktree 路径。"""
        paths: list[Path] = []
        for line in porcelain.splitlines():
            if line.startswith("worktree "):
                paths.append(Path(line[len("worktree "):]).resolve())
        return paths

    @staticmethod
    def _format_list(porcelain: str) -> str:
        """将 porcelain 格式化为人可读清单。"""
        lines = porcelain.splitlines()
        entries: list[str] = []
        current: dict[str, str] = {}

        def _flush(d: dict[str, str]) -> str:
            path = d.get("worktree", "")
            branch = d.get("branch", "").removeprefix("refs/heads/")
            head = d.get("HEAD", "")
            bare = d.get("bare", "")
            detached = d.get("detached", "")
            label = f"  {path}"
            if bare:
                label += "  (bare)"
            elif detached:
                label += f"  (detached HEAD {head[:9]})"
            elif branch:
                label += f"  ({branch})"
            if d.get("locked"):
                label += "  [locked]"
            if d.get("prunable"):
                label += "  [prunable]"
            return label

        for line in lines:
            # 空行分隔不同 worktree 条目
            if not line:
                if current:
                    entries.append(_flush(current))
                    current = {}
                continue
            # porcelain 格式："key<space>value"，不使用冒号
            parts = line.split(" ", 1)
            if len(parts) == 2:
                current[parts[0]] = parts[1]
        if current:
            entries.append(_flush(current))
        return "Worktree 列表:\n" + "\n".join(entries) if entries else "无 worktree。"

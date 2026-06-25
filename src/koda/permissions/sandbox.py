"""沙箱边界检测。"""
import os
import subprocess
from pathlib import Path


def _home_path() -> Path:
    return Path.home().resolve()


def detect_sandbox_root(
    cwd: str | Path | None = None,
    env_override: str | None = None,
) -> Path:
    """确定文件操作的沙箱根目录。

    优先级：
    1. env_override / KODA_SANDBOX_ROOT 显式指定
    2. Git 仓库根目录
    3. 当前工作目录

    如果 Git 根目录等于用户主目录，则降级到当前工作目录，避免把家目录
    误当作安全边界。
    """
    if env_override is None:
        env_override = os.getenv("KODA_SANDBOX_ROOT")
    if env_override:
        return Path(env_override).expanduser().resolve()

    cwd_path = Path.cwd() if cwd is None else Path(cwd).resolve()

    git_root = _git_root(cwd_path)
    if git_root is not None:
        if git_root.resolve() == _home_path():
            print(f"[警告] Git 根目录 {git_root} 等于用户主目录，沙箱降级为 {cwd_path}")
            return cwd_path
        return git_root.resolve()

    return cwd_path


def _git_root(cwd: Path) -> Path | None:
    """返回 cwd 所在 Git 仓库的根目录；不在 Git 仓库中返回 None。"""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
        )
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip())
    except FileNotFoundError:
        pass
    return None

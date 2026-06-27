"""WorktreeManager 单元测试——通过 mock _run_git 隔离 git 操作。"""
import pytest
from pathlib import Path
from unittest.mock import patch

from koda.worktree.manager import WorktreeManager


_REPO = Path("/fake/repo")
_CWD = Path("/fake/repo/src")


@pytest.fixture
def mgr():
    return WorktreeManager(repo_root=_REPO, startup_cwd=_CWD)


# ---------------------------------------------------------------------------
# 初始状态
# ---------------------------------------------------------------------------

def test_initial_active_path_is_startup_cwd(mgr):
    assert mgr.active_path == _CWD.resolve()


def test_repo_root(mgr):
    assert mgr.repo_root == _REPO.resolve()


def test_startup_cwd(mgr):
    assert mgr.startup_cwd == _CWD.resolve()


# ---------------------------------------------------------------------------
# current_sandbox_roots
# ---------------------------------------------------------------------------

def test_sandbox_roots_deduped_when_active_equals_repo(mgr):
    """活跃路径 == 原仓库根时，只返回一个。"""
    mgr._active_path = _REPO.resolve()
    roots = mgr.current_sandbox_roots()
    assert len(roots) == 1
    assert roots[0] == _REPO.resolve()


def test_sandbox_roots_two_when_active_differs(mgr):
    """活跃路径 != 原仓库根时，返回两个。"""
    other = Path("/fake/repo/other")
    mgr._active_path = other.resolve()
    roots = mgr.current_sandbox_roots()
    assert len(roots) == 2
    assert other.resolve() in roots
    assert _REPO.resolve() in roots


# ---------------------------------------------------------------------------
# is_active
# ---------------------------------------------------------------------------

def test_is_active_true_for_current(mgr):
    assert mgr.is_active(str(_CWD))


def test_is_active_false_for_other(mgr):
    assert not mgr.is_active("/some/other/path")


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_add_calls_git_worktree_add(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(0, "", "")) as mock:
        result = await mgr.add("../wt-a")
    mock.assert_called_once()
    args = mock.call_args
    assert args[0][:2] == ("worktree", "add")
    assert "已创建 worktree" in result


@pytest.mark.asyncio
async def test_add_with_branch(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(0, "", "")) as mock:
        result = await mgr.add("../wt-b", branch="feat-x")
    args = mock.call_args[0]
    assert "-b" in args
    assert "feat-x" in args
    assert "分支: feat-x" in result


@pytest.mark.asyncio
async def test_add_git_error(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(128, "", "fatal: err")):
        result = await mgr.add("../wt-err")
    assert "错误" in result
    assert "fatal: err" in result


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------

_PORCELAIN = (
    "worktree /fake/repo\nHEAD abc123\ndefaultbranch refs/heads/main\n\n"
    "worktree /fake/repo/wt-a\nHEAD def456\nbranch refs/heads/feat-a\n"
)


@pytest.mark.asyncio
async def test_list_formats_porcelain(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(0, _PORCELAIN, "")):
        result = await mgr.list()
    assert "Worktree 列表" in result
    assert "/fake/repo" in result
    assert "feat-a" in result


@pytest.mark.asyncio
async def test_list_empty(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(0, "", "")):
        result = await mgr.list()
    assert result == "无 worktree。"


@pytest.mark.asyncio
async def test_list_git_error(mgr):
    with patch("koda.worktree.manager._run_git", return_value=(1, "", "err")):
        result = await mgr.list()
    assert "错误" in result


# ---------------------------------------------------------------------------
# goto
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_goto_sets_active_path(mgr, tmp_path):
    wt = tmp_path / "wt-a"
    wt.mkdir()
    porcelain = f"worktree {wt}\ndefaultbranch refs/heads/main\n"
    with patch("koda.worktree.manager._run_git", return_value=(0, porcelain, "")):
        result = await mgr.goto(str(wt))
    assert mgr.active_path == wt.resolve()
    assert "已切换" in result


@pytest.mark.asyncio
async def test_goto_rejects_unknown_path(mgr, tmp_path):
    wt = tmp_path / "unknown"
    wt.mkdir()
    porcelain = "worktree /some/other\n"
    with patch("koda.worktree.manager._run_git", return_value=(0, porcelain, "")):
        result = await mgr.goto(str(wt))
    assert "不是本仓库的 worktree" in result
    # active_path 不变
    assert mgr.active_path == _CWD.resolve()


@pytest.mark.asyncio
async def test_goto_rejects_nonexistent_dir(mgr):
    result = await mgr.goto("/no/such/dir")
    assert "不存在" in result


# ---------------------------------------------------------------------------
# remove
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_remove_calls_git(mgr, tmp_path):
    wt = tmp_path / "wt-del"
    wt.mkdir()
    with patch("koda.worktree.manager._run_git", return_value=(0, "", "")) as mock:
        result = await mgr.remove(str(wt))
    mock.assert_called_once()
    assert "已删除" in result


@pytest.mark.asyncio
async def test_remove_rejects_active_worktree(mgr):
    """当前活跃 worktree 不能被删除。"""
    result = await mgr.remove(str(_CWD))
    assert "不能删除" in result
    assert "先 goto" in result


@pytest.mark.asyncio
async def test_remove_git_error(mgr, tmp_path):
    wt = tmp_path / "wt-err"
    wt.mkdir()
    with patch("koda.worktree.manager._run_git", return_value=(1, "", "fatal: busy")):
        result = await mgr.remove(str(wt))
    assert "错误" in result
    assert "busy" in result

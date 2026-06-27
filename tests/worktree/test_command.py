"""WorktreeCommand (/worktree) 测试——子命令解析与输出。"""
import pytest
from unittest.mock import AsyncMock

from koda.commands.builtin import WorktreeCommand


@pytest.fixture
def mock_mgr():
    m = AsyncMock()
    m.list.return_value = "listed"
    m.add.return_value = "added"
    m.goto.return_value = "goto-ok"
    m.remove.return_value = "removed"
    return m


@pytest.fixture
def cmd(mock_mgr):
    return WorktreeCommand(mock_mgr)


@pytest.mark.asyncio
async def test_no_args_lists(cmd, mock_mgr):
    result = await cmd.execute("")
    assert result.action == "handled"
    mock_mgr.list.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_sub(cmd, mock_mgr):
    result = await cmd.execute("list")
    assert result.action == "handled"
    mock_mgr.list.assert_awaited_once()


@pytest.mark.asyncio
async def test_add_sub(cmd, mock_mgr):
    result = await cmd.execute("add ../wt")
    assert result.action == "handled"
    mock_mgr.add.assert_awaited_once_with("../wt", branch=None)


@pytest.mark.asyncio
async def test_add_with_branch(cmd, mock_mgr):
    result = await cmd.execute("add ../wt --branch feat-x")
    assert result.action == "handled"
    mock_mgr.add.assert_awaited_once_with("../wt", branch="feat-x")


@pytest.mark.asyncio
async def test_add_no_path(cmd):
    result = await cmd.execute("add")
    assert result.action == "handled"


@pytest.mark.asyncio
async def test_goto_sub(cmd, mock_mgr):
    result = await cmd.execute("goto ../wt")
    assert result.action == "handled"
    mock_mgr.goto.assert_awaited_once_with("../wt")


@pytest.mark.asyncio
async def test_goto_no_path(cmd):
    result = await cmd.execute("goto")
    assert result.action == "handled"


@pytest.mark.asyncio
async def test_remove_sub(cmd, mock_mgr):
    result = await cmd.execute("remove ../wt")
    assert result.action == "handled"
    mock_mgr.remove.assert_awaited_once_with("../wt")


@pytest.mark.asyncio
async def test_remove_no_path(cmd):
    result = await cmd.execute("remove")
    assert result.action == "handled"


@pytest.mark.asyncio
async def test_unknown_sub(cmd):
    result = await cmd.execute("explode")
    assert result.action == "handled"


def test_parse_add_args_no_branch():
    path, branch = WorktreeCommand._parse_add_args(["../wt"])
    assert path == "../wt"
    assert branch is None


def test_parse_add_args_with_branch():
    path, branch = WorktreeCommand._parse_add_args(["../wt", "--branch", "feat"])
    assert path == "../wt"
    assert branch == "feat"


def test_parse_add_args_empty():
    path, branch = WorktreeCommand._parse_add_args([])
    assert path is None
    assert branch is None

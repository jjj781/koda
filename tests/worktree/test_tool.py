"""WorktreeTool 测试——验证四动作派发与错误返回。"""
import pytest
from pathlib import Path
from unittest.mock import AsyncMock

from koda.tools.worktree import WorktreeTool


@pytest.fixture
def mock_mgr():
    m = AsyncMock()
    m.list.return_value = "listed"
    m.add.return_value = "added"
    m.goto.return_value = "goto-ok"
    m.remove.return_value = "removed"
    return m


@pytest.fixture
def tool(mock_mgr):
    return WorktreeTool(mock_mgr)


@pytest.mark.asyncio
async def test_list(tool, mock_mgr):
    result = await tool.execute(action="list")
    assert result == "listed"
    mock_mgr.list.assert_awaited_once()


@pytest.mark.asyncio
async def test_add(tool, mock_mgr):
    result = await tool.execute(action="add", path="../wt")
    assert result == "added"
    mock_mgr.add.assert_awaited_once_with("../wt", branch=None)


@pytest.mark.asyncio
async def test_add_with_branch(tool, mock_mgr):
    await tool.execute(action="add", path="../wt", branch="feat")
    mock_mgr.add.assert_awaited_once_with("../wt", branch="feat")


@pytest.mark.asyncio
async def test_add_missing_path(tool):
    result = await tool.execute(action="add")
    assert "错误" in result
    assert "path" in result


@pytest.mark.asyncio
async def test_goto(tool, mock_mgr):
    result = await tool.execute(action="goto", path="../wt")
    assert result == "goto-ok"
    mock_mgr.goto.assert_awaited_once_with("../wt")


@pytest.mark.asyncio
async def test_goto_missing_path(tool):
    result = await tool.execute(action="goto")
    assert "错误" in result


@pytest.mark.asyncio
async def test_remove(tool, mock_mgr):
    result = await tool.execute(action="remove", path="../wt")
    assert result == "removed"
    mock_mgr.remove.assert_awaited_once_with("../wt")


@pytest.mark.asyncio
async def test_remove_missing_path(tool):
    result = await tool.execute(action="remove")
    assert "错误" in result


@pytest.mark.asyncio
async def test_unknown_action(tool):
    result = await tool.execute(action="explode")
    assert "未知" in result

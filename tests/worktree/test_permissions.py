"""权限引擎 worktree 测试——验证各模式下 worktree 动作的权限决策。"""
import pytest
from pathlib import Path

from koda.permissions.engine import (
    Decision,
    PermissionMode,
    build_engine,
)


@pytest.fixture
def engine(tmp_path):
    return build_engine(
        mode="accept-edits",
        sandbox_root=tmp_path,
        blacklist_commands=[],
        blacklist_paths=[],
    )


# ---------------------------------------------------------------------------
# accept-edits
# ---------------------------------------------------------------------------

async def test_accept_edits_list_allow(engine):
    decision, _ = engine.check("worktree", {"action": "list"})
    assert decision == Decision.ALLOW


async def test_accept_edits_add_allow(engine):
    decision, _ = engine.check("worktree", {"action": "add", "path": "../wt"})
    assert decision == Decision.ALLOW


async def test_accept_edits_goto_allow(engine):
    decision, _ = engine.check("worktree", {"action": "goto", "path": "../wt"})
    assert decision == Decision.ALLOW


async def test_accept_edits_remove_confirm(engine):
    decision, reason = engine.check("worktree", {"action": "remove", "path": "../wt"})
    assert decision == Decision.CONFIRM
    assert "删除" in reason or "确认" in reason


# ---------------------------------------------------------------------------
# ask
# ---------------------------------------------------------------------------

async def test_ask_list_allow(engine):
    engine.mode = PermissionMode.ASK
    decision, _ = engine.check("worktree", {"action": "list"})
    assert decision == Decision.ALLOW


async def test_ask_add_confirm(engine):
    engine.mode = PermissionMode.ASK
    decision, _ = engine.check("worktree", {"action": "add", "path": "../wt"})
    assert decision == Decision.CONFIRM


async def test_ask_remove_confirm(engine):
    engine.mode = PermissionMode.ASK
    decision, _ = engine.check("worktree", {"action": "remove", "path": "../wt"})
    assert decision == Decision.CONFIRM


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------

async def test_plan_without_approved_plan_deny(engine):
    engine.mode = PermissionMode.PLAN
    decision, _ = engine.check("worktree", {"action": "add", "path": "../wt"})
    assert decision == Decision.DENY


async def test_plan_with_matching_step_allow(engine):
    engine.mode = PermissionMode.PLAN
    engine.set_plan([("worktree", "add:*")])
    decision, _ = engine.check("worktree", {"action": "add", "path": "../wt"})
    assert decision == Decision.ALLOW


async def test_plan_with_non_matching_step_confirm(engine):
    engine.mode = PermissionMode.PLAN
    engine.set_plan([("worktree", "add:*")])
    decision, _ = engine.check("worktree", {"action": "remove", "path": "../wt"})
    assert decision == Decision.CONFIRM


# ---------------------------------------------------------------------------
# bypass
# ---------------------------------------------------------------------------

async def test_bypass_allows_all(engine):
    engine.mode = PermissionMode.BYPASS
    for action in ("list", "add", "goto", "remove"):
        allowed, _ = await engine.authorize("worktree", {"action": action, "path": "../wt"})
        assert allowed


# ---------------------------------------------------------------------------
# _target 格式
# ---------------------------------------------------------------------------

def test_target_format(engine):
    target = engine._target("worktree", {"action": "add", "path": "../wt"})
    assert target == "add:../wt"


def test_target_no_path(engine):
    target = engine._target("worktree", {"action": "list"})
    assert target == "list"


# ---------------------------------------------------------------------------
# sandbox_roots_provider
# ---------------------------------------------------------------------------

async def test_sandbox_roots_provider_multi_root(tmp_path):
    """sandbox_roots_provider 返回多根时，任意根内均放行。"""
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()

    engine = build_engine(
        mode="accept-edits",
        sandbox_root=root_a,
        blacklist_commands=[],
        blacklist_paths=[],
        sandbox_roots_provider=lambda: [root_a, root_b],
    )
    # root_b 内的文件在 sandbox 内（通过 provider）
    f = root_b / "x.txt"
    f.write_text("hi")
    decision, _ = engine.check("write_file", {"path": str(f)})
    assert decision == Decision.ALLOW


async def test_sandbox_roots_provider_fallback(tmp_path):
    """未给 provider 时回退到单一 sandbox_root。"""
    outside = tmp_path / "outside"
    outside.mkdir()

    engine = build_engine(
        mode="accept-edits",
        sandbox_root=tmp_path,
        blacklist_commands=[],
        blacklist_paths=[],
    )
    f = outside / "x.txt"
    f.write_text("hi")
    # outside 在 sandbox_root 之内（tmp_path 子目录），应 ALLOW
    decision, _ = engine.check("write_file", {"path": str(f)})
    assert decision == Decision.ALLOW

"""PromptRouter 测试。"""
import pytest

from koda.prompts.base import MatchRule, TaskPrompt
from koda.prompts.registry import PromptRegistry
from koda.prompts.router import PromptRouter


@pytest.fixture
def router():
    registry = PromptRegistry()
    registry.register(TaskPrompt(
        name="implement",
        content="implement",
        match_rules=(MatchRule(type="keyword", patterns=("写", "实现")),),
    ))
    registry.register(TaskPrompt(
        name="review",
        content="review",
        priority=60,
        match_rules=(
            MatchRule(type="keyword", patterns=("审查", "review")),
            MatchRule(type="command", value="/review"),
        ),
    ))
    registry.register(TaskPrompt(
        name="plan",
        content="plan",
        match_rules=(
            MatchRule(type="keyword", patterns=("计划", "plan", "方案")),
            MatchRule(type="command", value="/plan"),
        ),
    ))
    return PromptRouter(registry, default_task="implement")


def test_router_plan_关键词命中(router):
    task = router.route("帮我做个计划")
    assert task.name == "plan"


def test_router_plan_命令命中(router):
    task = router.route("/plan 怎么实现这个功能")
    assert task.name == "plan"


def test_router_显式任务优先(router):
    task = router.route("随便说什么", explicit_task="review")
    assert task.name == "review"


def test_router_命令命中(router):
    task = router.route("/review 检查这段代码")
    assert task.name == "review"


def test_router_关键词命中(router):
    task = router.route("帮我实现一个函数")
    assert task.name == "implement"


def test_router_多命中按优先级排序(router):
    # "实现一个审查" 同时命中 implement 和 review；review 优先级更高
    task = router.route("实现一个审查")
    assert task.name == "review"


def test_router_无命中fallback(router):
    task = router.route("今天天气怎么样")
    assert task.name == "implement"


def test_router_未知显式任务fallback(router):
    task = router.route("内容", explicit_task="missing")
    assert task.name == "implement"

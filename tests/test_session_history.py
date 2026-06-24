from koda.llm.types import Message
from koda.agent.loop import AgentLoop


class CountingProvider:
    def __init__(self):
        self.message_counts = []

    async def chat(self, messages, tools):
        self.message_counts.append(len(messages))
        return Message(role="assistant", content="完成")


class NoopRegistry:
    def get_schemas(self):
        return []
    def route(self, name):
        raise KeyError(name)


async def test_截断保证消息数不超过上限():
    provider = CountingProvider()
    tools = NoopRegistry()
    loop = AgentLoop(provider=provider, tools=tools, renderer=None)

    for i in range(150):
        await loop.run(f"msg {i}")

    for count in provider.message_counts:
        assert count <= AgentLoop.MAX_MESSAGES

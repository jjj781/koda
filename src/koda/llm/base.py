"""LLM provider 抽象基类。"""
from abc import ABC, abstractmethod
from koda.llm.types import Message


class AbstractProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[Message], tools: list[dict]) -> Message:
        """向 LLM 发送消息，返回 assistant Message。"""
        ...

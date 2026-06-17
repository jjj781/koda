import os
from unittest.mock import patch
from koda.config import load_config


def test_load_config_从环境变量读取_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    cfg = load_config()
    assert cfg["anthropic_api_key"] == "sk-ant-test-key"


def test_load_config_key_不存在时返回空字符串(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with patch("koda.config.load_dotenv"):
        cfg = load_config()
    assert cfg["anthropic_api_key"] == ""

"""从 .env 和环境变量加载配置。"""
import os
from dotenv import load_dotenv


def load_config() -> dict:
    load_dotenv()
    return {
        "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        "anthropic_base_url": os.getenv("ANTHROPIC_BASE_URL", ""),
        "model": os.getenv("KODA_MODEL", "claude-3-5-sonnet-20241022"),
    }

"""从 .env 和环境变量加载配置。"""
import os
from dotenv import load_dotenv


def load_config() -> dict:
    load_dotenv()
    return {
        "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        "anthropic_base_url": os.getenv("ANTHROPIC_BASE_URL", ""),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "provider": os.getenv("KODA_PROVIDER", "claude"),
        "model": os.getenv("KODA_MODEL", ""),
        "permission_mode": os.getenv("KODA_PERMISSION_MODE", ""),
        "sandbox_root": os.getenv("KODA_SANDBOX_ROOT", ""),
        "policy_file": os.getenv("KODA_POLICY_FILE", ".koda/policy.yml"),
    }

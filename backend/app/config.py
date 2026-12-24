import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def get_gemini_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def get_llm_model() -> str:
    return (os.getenv("LLM_MODEL") or "gemini-2.5-flash").strip()


def get_llm_temperature() -> float:
    raw = (os.getenv("LLM_TEMPERATURE") or "0.2").strip()
    try:
        temperature = float(raw)
    except ValueError as exc:
        raise ValueError("LLM_TEMPERATURE must be a valid number") from exc

    if not 0 <= temperature <= 2:
        raise ValueError("LLM_TEMPERATURE must be between 0 and 2")

    return temperature


def get_jwt_secret() -> str:
    return (os.getenv("JWT_SECRET") or "").strip()


def get_mcp_url() -> str:
    return (os.getenv("MCP_URL") or "http://127.0.0.1:8001/mcp").strip()


def get_cors_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]

def is_demo_mode() -> bool:
    return (os.getenv("DEMO_MODE") or "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
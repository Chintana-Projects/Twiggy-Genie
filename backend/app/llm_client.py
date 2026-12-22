from google import genai
from google.genai import types

from .config import get_gemini_api_key, get_llm_model, get_llm_temperature


class GeminiConfigurationError(RuntimeError):
    pass


class GeminiProviderError(RuntimeError):
    pass


def create_gemini_client():
    api_key = get_gemini_api_key()
    if not api_key:
        raise GeminiConfigurationError(
            "Gemini API key is missing. Set GEMINI_API_KEY in the environment."
        )
    return genai.Client(api_key=api_key)


async def generate_text(prompt: str) -> str:
    if not prompt or not prompt.strip():
        raise GeminiConfigurationError("Prompt must not be empty.")

    client = create_gemini_client()
    try:
        response = await client.aio.models.generate_content(
            model=get_llm_model(),
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=get_llm_temperature(),
            ),
        )
        if not response.text:
            raise GeminiProviderError("Gemini returned no text response.")
        return response.text
    except (GeminiConfigurationError, GeminiProviderError):
        raise
    except Exception as exc:
        raise GeminiProviderError(
            "Gemini request failed. Check provider credentials and availability."
        ) from exc

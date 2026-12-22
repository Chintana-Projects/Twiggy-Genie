import asyncio
from google.genai import types
from backend.app.llm_client import create_gemini_client
from backend.app.config import get_llm_model

async def main():
    client = create_gemini_client()

    response = await client.aio.models.generate_content(
        model=get_llm_model(),
        contents="Reply with exactly: OK",
        config=types.GenerateContentConfig(
            temperature=0,
            max_output_tokens=20,
        ),
    )

    print("Model:", get_llm_model())
    print("Response:", response.text)

asyncio.run(main())
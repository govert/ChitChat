import httpx, asyncio

class Polisher:
    def __init__(self, url: str, model: str):
        self.url = url
        self.model = model

    async def polish(self, transcript: str) -> str:
        payload = {
            "model": self.model,
            "prompt": f"""System: Convert the transcript to a concise, lossless instruction for a remote LLM. <=150 tokens.
User transcript:
{transcript}

Output: A single, clean instruction."""
        }
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(self.url, json=payload)
                r.raise_for_status()
                data = r.json()
                # Ollama /api/generate streams in chunks; for simplicity expect 'response'
                return data.get("response", "Please rewrite the transcript succinctly.")
        except Exception:
            return "Please rewrite the transcript succinctly."

import os, httpx, asyncio
from typing import AsyncIterator

class RemoteClient:
    def __init__(self, base_url: str, model: str, api_key_env: str):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.api_key = os.getenv(api_key_env, "")

    async def stream_completion(self, prompt: str) -> AsyncIterator[str]:
        """Agent: implement provider-specific streaming.
        Placeholder: yield the prompt back as if streaming."""
        for chunk in [prompt[i:i+80] for i in range(0, len(prompt), 80)]:
            yield chunk
            await asyncio.sleep(0.05)

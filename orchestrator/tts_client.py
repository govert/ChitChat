import httpx, asyncio

class TTSClient:
    def __init__(self, base_url: str, voice: str):
        self.base_url = base_url.rstrip('/')
        self.voice = voice

    async def speak_streaming(self, text_iter):
        """Agent: implement HTTP calls to Piper server and audio playback.
        Placeholder: do nothing.
        """
        async for _ in text_iter:
            await asyncio.sleep(0.01)

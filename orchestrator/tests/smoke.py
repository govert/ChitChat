import asyncio, time, types
from orchestrator.tts_client import TTSClient
from orchestrator.remote_client import RemoteClient

async def main():
    remote = RemoteClient("http://example.com", "dummy", "DUMMY_KEY")
    tts = TTSClient("http://127.0.0.1:8085", "en_US-lessac-medium")
    start = time.time()

    async def generator():
        async for chunk in remote.stream_completion("hello world"):
            yield chunk
    await tts.speak_streaming(generator())

    elapsed = time.time() - start
    assert elapsed < 2.0, f"Smoke path too slow: {elapsed:.2f}s"

if __name__ == '__main__':
    asyncio.run(main())

import asyncio, argparse, yaml, anyio
from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD
from orchestrator.stt_client import STTClient
from orchestrator.polisher import Polisher
from orchestrator.remote_client import RemoteClient
from orchestrator.tts_client import TTSClient

async def pipeline(cfg):
    audio = AudioSource()
    vad = EnergyVAD()
    stt = STTClient(cfg['stt']['url'])
    polisher = Polisher(cfg['llm_local']['url'], cfg['llm_local']['model'])
    remote = RemoteClient(cfg['remote']['base_url'], cfg['remote']['model'], cfg['remote']['api_key_env'])
    tts = TTSClient(cfg['tts']['url'], cfg['tts']['voice'])

    # Placeholder: instead of mic + VAD, just run a single mock utterance through the chain
    transcript = "This is a placeholder transcript for wiring the pipeline."
    polished = await polisher.polish(transcript)

    async def remote_stream():
        async for chunk in remote.stream_completion(polished):
            yield chunk

    await tts.speak_streaming(remote_stream())

def load_config(path: str):
    with open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

async def async_main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='config.yaml')
    args = parser.parse_args()
    cfg = load_config(args.config)
    await pipeline(cfg)

if __name__ == '__main__':
    asyncio.run(async_main())

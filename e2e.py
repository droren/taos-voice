"""End-to-end check against the running server: speaks with a synthetic voice, measures, interrupts. Run: python e2e.py"""
import asyncio
import json
import struct
import sys
import time

import numpy as np
from aiohttp import ClientSession

import server

URL = f'http://127.0.0.1:{server.PORT}'


def voice(text):
    from mlx_audio.tts.utils import load
    m = voice.m = getattr(voice, 'm', None) or load('mlx-community/Kokoro-82M-bf16')
    a = np.concatenate([np.array(r.audio).reshape(-1) for r in m.generate(text=text, voice='am_michael', lang_code='a')])
    n = int(len(a) * 16000 / 24000)
    return (np.clip(np.interp(np.arange(n) * 1.5, np.arange(len(a)), a), -1, 1) * 32767).astype('<i2')


class Client:
    def __init__(self, ws):
        self.ws, self.events, self.audio, self.turn = ws, [], [], 0
        self.line, self.play_until, self.outbox = [], 0, asyncio.Queue()

    async def read(self):
        async for m in self.ws:
            now = time.perf_counter()
            if isinstance(m.data, bytes):
                turn, sr = struct.unpack('<II', m.data[:8])
                self.audio.append((now, turn, (len(m.data) - 8) / 2 / sr))
                self.play_until = max(now, self.play_until) + self.audio[-1][2]
                if self.line:
                    await self.ws.send_json({'t': 'saying', 'turn': turn, 'i': self.line.pop(0)})
            else:
                e = json.loads(m.data)
                self.events.append((now, e))
                if e['t'] == 'say':
                    self.line.append(e['i'])
                elif e['t'] == 'stop':
                    self.play_until, self.line = 0, []
                elif e['t'] == 'end':
                    asyncio.create_task(self.finish(e['turn']))

    async def finish(self, turn):
        await asyncio.sleep(max(0, self.play_until - time.perf_counter()))
        await self.ws.send_json({'t': 'silent', 'turn': turn})

    async def mic(self):
        while True:
            pcm = np.zeros(512, '<i2') if self.outbox.empty() else self.outbox.get_nowait()
            await self.ws.send_bytes(pcm.tobytes())
            await asyncio.sleep(0.032)

    async def speak(self, text):
        pcm = await asyncio.to_thread(voice, text)
        pcm = np.pad(pcm, (0, -len(pcm) % 512))
        for i in range(0, len(pcm), 512):
            self.outbox.put_nowait(pcm[i:i + 512])
        await asyncio.sleep(len(pcm) / 16000)
        return time.perf_counter()

    async def ask(self, text, timeout=45, expect=True):
        n, a = len(self.events), len(self.audio)
        done = await self.speak(text)
        while time.perf_counter() - done < timeout:
            new = [e for _, e in self.events[n:]]
            heard = next((i for i, e in enumerate(new) if e['t'] == 'user'), None)
            if heard is not None and any(e['t'] == 'end' for e in new[heard:]):
                break
            await asyncio.sleep(0.05)
        new = [e for _, e in self.events[n:]]
        first = self.audio[a][0] - done if len(self.audio) > a else None
        print(f"\nSAID  {text}\nHEARD {[e['text'] for e in new if e['t'] == 'user']}\nTOOLS {[e['name'] for e in new if e['t'] == 'tool' and e['state'] == 'done']}"
              f"\nREPLY {' '.join(e['text'] for e in new if e['t'] == 'say')}\nTIME  {'no audio' if first is None else f'{first:.2f} s from end of speech to first sound'} {[(e['name'], e['ms']) for e in new if e['t'] == 'metric']}", flush=True)
        await asyncio.sleep(max(0, self.play_until - time.perf_counter()) + 0.3)
        return new, first


async def main():
    async with ClientSession() as http, http.ws_connect(URL + '/ws', headers={'Origin': URL}) as ws:
        c = Client(ws)
        tasks = [asyncio.create_task(c.read()), asyncio.create_task(c.mic())]
        ok = []
        new, _ = await c.ask('The weather is rather nice today.', timeout=4)
        ok.append(('ignores talk that is not for him', not any(e['t'] in ('user', 'say') for e in new)))
        new, t = await c.ask('Good evening Taos, are you there?')
        ok.append(('answers to his name', t is not None))
        new, t = await c.ask('What is your name, and where do you run?')
        said = ' '.join(e['text'] for e in new if e['t'] == 'say')
        ok += [('follow-up without the name', t is not None), ('calls himself Taos', 'Taos' in said and 'Jarvis' not in said)]
        new, _ = await c.ask('How are my home servers doing right now?')
        ok.append(('uses live home status', any(e['t'] == 'tool' and e['name'] == 'home_status' for e in new)))
        new, _ = await c.ask('Is the Pi five running?')
        n, a = len(c.events), len(c.audio)
        await c.speak('Tell me a long story about a lighthouse keeper, at least ten sentences.')
        limit = time.perf_counter() + 30
        while len(c.audio) == a and time.perf_counter() < limit:
            await asyncio.sleep(0.05)
        await asyncio.sleep(4)
        print('\nSTORY', [e.get('text', e.get('name')) for _, e in c.events[n:] if e['t'] in ('user', 'say', 'tool')][:4], 'playback left', round(c.play_until - time.perf_counter(), 1))
        await asyncio.to_thread(voice, 'Wait, stop there.')
        start = time.perf_counter()
        await c.speak('Wait, stop there.')
        await asyncio.sleep(1.5)
        print('AFTER', [(round(t - start, 2), e) for t, e in c.events if t > start and e['t'] != 'say'][:8])
        stop = next((t for t, e in c.events[n:] if e['t'] == 'stop' and t > start), None)
        ok.append((f'can be interrupted ({(stop or 0) - start:.2f} s after he starts speaking)', stop is not None and stop - start < 1))
        await asyncio.sleep(2)
        new, _ = await c.ask('What were you telling me about just now?')
        ok.append(('remembers the interrupted answer', 'light' in ' '.join(e['text'] for e in new if e['t'] == 'say').lower()))
        await c.speak('Thank you Taos, that will be all.')
        await asyncio.sleep(1.5)
        new, _ = await c.ask('The kitchen needs a new lamp.', timeout=4)
        ok.append(('goes quiet when dismissed', not any(e['t'] in ('user', 'say') for e in new)))
        print()
        for name, good in ok:
            print('PASS' if good else 'FAIL', name)
        for t in tasks:
            t.cancel()
        return all(g for _, g in ok)


if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main()) else 1)

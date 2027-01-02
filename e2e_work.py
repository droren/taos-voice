"""Real run of voice + Hermes. Uses its own server port and state, throwaway sessions, and never writes to the Matrix chat.
Run: TAOS_VOICE_PORT=8771 TAOS_VOICE_STATE=/some/empty/dir python e2e_work.py  (with a server started the same way)
"""
import asyncio
import json
import os
import re
import sys
import time
import uuid

from aiohttp import ClientSession

from config import HERE, HOME

import e2e
from hermes_link import Link

CMD = 'rm -rf ~/taos-voice-test-missing'  # does not exist


class Talk:
    def __init__(self, c):
        self.c, self.mark = c, 0

    def new(self):
        return [e for _, e in self.c.events[self.mark:]]

    async def until(self, test, limit=90):
        z = time.perf_counter()
        while time.perf_counter() - z < limit:
            if any(test(e) for e in self.new()):
                return next(e for e in self.new() if test(e))
            await asyncio.sleep(0.1)

    async def still(self, extra=1.0):
        """Wait until he has finished speaking."""
        await asyncio.sleep(0.6)
        while self.c.play_until > time.perf_counter():
            await asyncio.sleep(0.1)
        await asyncio.sleep(extra)

    async def type(self, text):
        self.mark = len(self.c.events)
        print('\nTYPED ', text, flush=True)
        await self.c.ws.send_json({'t': 'text', 'text': text})

    async def speak(self, text):
        print('SPOKEN', text, flush=True)
        await self.c.speak(text)

    def report(self):
        for e in self.new():
            if e['t'] in ('user', 'say', 'ask', 'asked', 'work', 'session', 'error') or (e['t'] == 'tool' and e['state'] == 'done'):
                print('   ', e['t'], {k: str(v)[:230] for k, v in e.items() if k in ('text', 'state', 'name', 'title', 'detail', 'asks', 'host')}, flush=True)


async def main():
    ok = []
    async with ClientSession() as http, http.ws_connect(e2e.URL + '/ws', headers={'Origin': e2e.URL}) as ws:
        c = e2e.Client(ws)
        tasks = [asyncio.create_task(c.read()), asyncio.create_task(c.mic())]
        for t in ('Yes, go ahead.', 'No.', 'Taos, ask Hermes how long the Mac mini has been running.'):
            await asyncio.to_thread(e2e.voice, t)
        t = Talk(c)
        links = {h: Link(http, h) for h in ('home', 'here')}
        done = lambda e: e['t'] == 'work' and e['state'] == 'done'
        try:
            print('\n== spoken order')
            await t.speak('Taos, ask Hermes how long the Mac mini has been running.')
            d = await t.until(done)
            await t.still(3)
            t.report()
            ok.append(('a spoken order is carried out by Hermes', bool(d and re.search(r'day|hour|up', d['text']))))

            for word, state, name in (('Yes, go ahead.', 'yes', 'a spoken yes approves exactly once'), ('No.', 'no', 'a spoken no blocks the command')):
                print('\n==', name)
                await t.type(f'Ask Hermes, as a new task called cleanup {state}, to run exactly this command once and report what happened: {CMD}')
                q = await t.until(lambda e: e['t'] == 'ask')
                await t.until(lambda e: e['t'] == 'say' and 'go ahead' in e['text'], 60)
                await t.still()
                await t.speak(word)
                a = await t.until(lambda e: e['t'] == 'asked', 20)
                d = await t.until(done)
                await t.still(3)
                t.report()
                ok.append((name, bool(q and CMD in q['detail'] and a and a['state'] == state and d and (state == 'yes' or re.search(r'den|block|not |n.t ', ' '.join(e['text'].lower() for e in t.new() if e['t'] == 'say').split('go ahead?')[-1])))))

            print('\n== sessions')
            await t.type('List my Hermes sessions.')
            e = await t.until(lambda e: e['t'] == 'tool' and e['name'] == 'list_sessions' and e['state'] == 'done')
            await t.still(1)
            t.report()
            rows = (e or {}).get('card', {}).get('rows', [])
            ok.append(('lists sessions from both machines and Matrix', any(HOME in r[0] for r in rows) and any(HERE in r[0] for r in rows) and any('Matrix' in r[1] for r in rows)))
            await t.type('Open my Matrix chat.')
            e = await t.until(lambda e: e['t'] == 'session', 40)
            await t.still(1)
            t.report()
            await c.ws.send_json({'t': 'text', 'text': 'Open your own voice session.'})
            assert await t.until(lambda e: e['t'] == 'session' and not e['title'], 40), 'could not leave the Matrix chat'
            ok.append(('opens the Matrix chat without sending anything', bool(e and e['source'] == 'matrix' and e['asks'] and not any(x['t'] == 'work' for x in t.new()))))

            print('\n== session that never asks')
            s = await links['here'].rpc('session.create', title='Voice gate test', model='Qwen4-35B-A3B-oQ4e-mtp', provider='omlx-local')
            one = uuid.uuid4().hex
            q = links['here'].watchers[s['session_id']] = asyncio.Queue()
            await links['here'].rpc('prompt.submit', session_id=s['session_id'], text='Reply only: OK', submission_id=one, input_id=one)
            while (await asyncio.wait_for(q.get(), 120))['type'] != 'message.complete':
                pass
            before = (await links['here'].rpc('session.resume', session_id=s['session_id'], omit_messages=True))['message_count']
            await t.type('List my Hermes sessions again, then open the one called Voice gate test.')
            e = await t.until(lambda e: e['t'] == 'session', 60)
            await t.still(1)
            t.report()
            # Hard stop: never send anything unless the throwaway session is the one in use.
            assert e and e['title'] == 'Voice gate test' and e['host'] == HERE, 'test session not open, nothing sent'
            await t.type('In the open session, ask Hermes to print the date.')
            q = await t.until(lambda e: e['t'] == 'ask', 40)
            await t.until(lambda e: e['t'] == 'say' and 'Shall I pass' in e['text'], 40)
            await t.still()
            await t.speak('No.')
            a = await t.until(lambda e: e['t'] == 'asked', 20)
            await asyncio.sleep(2)
            t.report()
            after = (await links['here'].rpc('session.resume', session_id=s['session_id'], omit_messages=True))['message_count']
            ok.append((f'{HERE} session: asks first, and no means nothing is sent', bool(e and e['host'] == HERE and q and a and a['state'] == 'no' and after == before)))
            print('created on this Mac:', s['session_id'])
        finally:
            for x in tasks:
                x.cancel()
            for l in links.values():
                await l.close()
    print()
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    return len(ok) == 6 and all(g for _, g in ok)

if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main()) else 1)

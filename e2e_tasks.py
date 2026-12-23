"""Real run of parallel Hermes tasks, links, drawings and self-knowledge, typed instead of spoken.
Needs a server on port 8771 with its own state and gallery, and TAOS_VOICE_OPEN=/usr/bin/true so that no browser opens.
Never touches the Matrix chat: only new tasks are created.
"""
import asyncio
import json
import re
import sys
import time

from aiohttp import ClientSession

from config import ARCHIVE_NAME

U = 'http://127.0.0.1:8771'
CMD = 'rm -rf /tmp/taos-voice-test-missing'


class Client:
    def __init__(self, http):
        self.http, self.events, self.mark = http, [], 0

    async def connect(self):
        self.ws = await self.http.ws_connect(U + '/ws', headers={'Origin': U}, max_msg_size=0)
        self.reader = asyncio.create_task(self.read(self.ws))

    async def read(self, ws):
        async for m in ws:
            if m.type.name == 'TEXT':
                e = json.loads(m.data)
                self.events.append(e)
                if e['t'] == 'end':
                    await ws.send_json({'t': 'silent', 'turn': e['turn']})
                if e['t'] in ('say', 'ask', 'asked', 'work', 'error', 'board') or e['t'] == 'tool' and e['state'] == 'run':
                    print(f"{time.strftime('%H:%M:%S')}   {e['t']}: {str(e.get('text') or e.get('state') or '')[:230]} {e.get('name') or e.get('title') or (e.get('item') or {}).get('id') or ''}", flush=True)

    async def say(self, text):
        self.mark = len(self.events)
        print('\nTYPED', text, flush=True)
        await self.ws.send_json({'t': 'text', 'text': text})

    async def until(self, test, limit=120):
        z = time.time()
        while time.time() - z < limit:
            for e in self.events[self.mark:]:
                if test(e):
                    return e
            await asyncio.sleep(0.1)

    async def answer(self, text, limit=60):
        await self.say(text)
        await self.until(lambda e: e['t'] == 'end', limit)
        return ' '.join(e['text'] for e in self.events[self.mark:] if e['t'] == 'say')

    def used(self):
        return [e['name'] for e in self.events[self.mark:] if e['t'] == 'tool' and e['state'] == 'run']


async def main():
    ok = []

    def check(name, good):
        ok.append(bool(good))
        print('PASS' if good else 'FAIL', name, flush=True)
    async with ClientSession() as http:
        c = Client(http)
        await c.connect()
        await c.answer('What do you remember about which AI models Taos uses?')
        a = await c.answer('So are we using any cloud tokens while we talk right now? Which model are you?')
        check('knows that he runs locally', re.search(r'qwen', a, re.I) and re.search(r'\bno\b|not|local|zero|none', a, re.I) and not re.search(r'runs? (?:on|through) (?:a|the) cloud|I am one of them', a, re.I))

        await c.answer('Ask Hermes, as two separate tasks at the same time: first, how long the Mac mini has been running. Second, how much free disk space the Mac mini has.')
        both = await c.until(lambda e: e['t'] == 'tasks' and len(e['rows']) >= 2, 40)
        check('two tasks run at the same time', both)
        m = c.mark
        await c.answer(f'Also start a third task called cleanup test: run exactly this command once and report what happened: {CMD}')
        c.mark = m
        three = await c.until(lambda e: e['t'] == 'tasks' and len(e['rows']) >= 3, 30)
        print('three at once:', bool(three))
        q = await c.until(lambda e: e['t'] == 'ask', 120)
        await asyncio.sleep(1)
        await c.say('How are the tasks going?')
        check('reports progress when asked', await c.until(lambda e: e['t'] == 'tool' and e['name'] == 'task_status', 30))
        await c.until(lambda e: e['t'] == 'say' and re.search(r'waiting|need|yes|approv|permission', e['text'], re.I), 15)
        await c.ws.send_json({'t': 'decide', 'key': q['key'], 'yes': False})
        c.mark = m
        check('a no reaches the right task', await c.until(lambda e: e['t'] == 'asked' and e['key'] == q['key'] and e['state'] == 'no', 20) and q['task'].lower().startswith('cleanup'))
        done = lambda: {e['title'] for e in c.events[m:] if e['t'] == 'work'}
        z = time.time()
        while len(done()) < 3 and time.time() - z < 200:
            await asyncio.sleep(0.5)
        check('all three results come back', len(done()) == 3)
        await asyncio.sleep(12)

        await c.answer('Ask Hermes, as a new task called slow count, to run the command sleep 25 and then tell me the word pineapple.')
        await c.until(lambda e: e['t'] == 'tasks' and any(r['steps'] for r in e['rows']), 60)
        await c.ws.close()
        await asyncio.sleep(2)
        print('-- reconnect')
        c.mark = len(c.events)
        await c.connect()
        e = await c.until(lambda e: e['t'] == 'work', 120)
        check('a task survives a lost connection', e and 'pineapple' in e['text'].lower())
        await asyncio.sleep(8)

        await c.answer('Search the web for the oMLX project on GitHub.')
        await c.answer('Open the best link in my browser.')
        check('opens a link that he found', 'open_link' in c.used() and not any(e['t'] == 'error' for e in c.events[c.mark:]))

        await c.answer('Find the network drawing and show it.')
        b = await c.until(lambda e: e['t'] == 'board', 20)
        check('finds and shows an old drawing', b and 'network' in b['item']['id'])
        await c.say(f'Change it: add a NAS called {ARCHIVE_NAME} connected to the router.')
        b2 = await c.until(lambda e: e['t'] in ('board', 'error'), 300)
        check('changes a drawing and keeps the old one', b and b2 and b2['t'] == 'board' and b2['item']['previous'] == b['item']['id'])
        await asyncio.sleep(6)
        await c.say('Take a picture of the web page https://example.com and tell me what it says.')
        b = await c.until(lambda e: e['t'] in ('board', 'error'), 90)
        check('captures a web page', b and b['t'] == 'board' and b['item']['kind'] == 'web page')
        await c.until(lambda e: e['t'] == 'end', 40)
        await asyncio.sleep(3)
        await c.say('Make a picture of a red lighthouse in a winter storm.')
        b = await c.until(lambda e: e['t'] in ('board', 'error'), 200)
        check('generates a picture', b and b['t'] == 'board' and b['item']['kind'] == 'picture')
        await asyncio.sleep(5)
        await c.ws.close()
    print(sum(ok), 'of', len(ok))
    return all(ok)

if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main()) else 1)

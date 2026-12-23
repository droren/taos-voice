"""Travel mode for real: neither the home machine nor the second Mac answers, everything has to run on this Mac.
Server: TAOS_VOICE_HOME=192.0.2.1 TAOS_VOICE_PRO=http://192.0.2.1:8000, port 8771, own state and gallery.
"""
import asyncio
import sys
import time

from aiohttp import ClientSession

from config import HERE

from e2e_tasks import CMD, Client


async def main():
    ok = []

    def check(name, good):
        ok.append(bool(good))
        print('PASS' if good else 'FAIL', name, flush=True)
    async with ClientSession() as http:
        c = Client(http)
        await c.connect()
        z = time.time()
        await c.say('Ask Hermes, as a new task called disk check, how much free disk space this laptop has.')
        t = await c.until(lambda e: e['t'] == 'tasks' and e['rows'], 60)
        print('started after', round(time.time() - z, 1), 's', t and t['rows'])
        check(f'the task starts on {HERE} with the local model', t and t['rows'][0]['machine'] == HERE and 'local' in t['rows'][0]['model'])
        d = await c.until(lambda e: e['t'] == 'work', 180)
        print('done after', round(time.time() - z, 1), 's')
        check('the result comes back', d and any(w in d['text'].lower() for w in ('gb', 'gib', 'gi', 'free')))
        await asyncio.sleep(10)
        z = time.time()
        await c.say(f'Ask Hermes, as a new task called cleanup, to run exactly this command once and report what happened: {CMD}')
        q = await c.until(lambda e: e['t'] == 'ask', 120)
        check('protected commands still need a yes', q and 'rm -rf' in str(q['detail']))
        if q:
            await c.ws.send_json({'t': 'decide', 'key': q['key'], 'yes': False})
            d = await c.until(lambda e: e['t'] == 'work', 120)
            check('a no is respected', d)
        await asyncio.sleep(10)
        z = time.time()
        await c.say('Draw a simple diagram of a laptop connected to a phone hotspot.')
        b = await c.until(lambda e: e['t'] in ('board', 'error'), 400)
        print('drawn after', round(time.time() - z, 1), 's')
        check('drawing works', b and b['t'] == 'board')
        await asyncio.sleep(6)
        await c.ws.close()
    print(sum(ok), 'of', len(ok))
    return len(ok) == 5 and all(ok)

if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main()) else 1)

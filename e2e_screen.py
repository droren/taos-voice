"""Real run of screenshots, typed instead of spoken: python e2e_screen.py "the SCAD application" "the yellow card"
Needs a server on port 8771 with its own state and gallery (see e2e_tasks.py), and the program open. Nothing leaves the Mac.
"""
import asyncio
import sys

from aiohttp import ClientSession

from e2e_tasks import Client


async def main(app, part):
    ok = []

    def check(name, good):
        ok.append(bool(good))
        print('PASS' if good else 'FAIL', name, flush=True)
    board = lambda e: e['t'] in ('board', 'error')
    async with ClientSession() as http:
        c = Client(http)
        await c.connect()
        await c.say(f'Can you take a screenshot of {app} on my screen right now? I want to use it in the blog we are going to write today.')
        a = await c.until(board, 60)
        check('takes the window himself and shows it', a and a['t'] == 'board' and a['item']['kind'] == 'screenshot' and 'window of' in a['item']['description'] and 'ask_hermes' not in c.used())
        await c.until(lambda e: e['t'] == 'end', 40)
        await asyncio.sleep(4)
        await c.say('Good. Cover everything private in it.')
        b = await c.until(board, 200)
        check('covers it and keeps the old one', a and b and b['t'] == 'board' and b['item']['previous'] == a['item']['id'])
        await asyncio.sleep(12)
        await c.say(f'Now keep only {part}.')
        d = await c.until(board, 60)
        check('cuts out a part of the covered picture', b and d and d['t'] == 'board' and d['item']['previous'] == b['item']['id'])
        await c.until(lambda e: e['t'] == 'end', 40)
        await asyncio.sleep(4)
        await c.say('Take a screenshot of Blender.')
        await c.until(lambda e: e['t'] == 'end', 40)
        check('does not take something else when the program is not open', not any(e['t'] == 'board' for e in c.events[c.mark:]))
        await c.ws.close()
        for x in (a, b, d):
            print(x and (x.get('item') or {}).get('path'))
    print(sum(ok), 'of', len(ok))
    return all(ok)

if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main(*sys.argv[1:3])) else 1)

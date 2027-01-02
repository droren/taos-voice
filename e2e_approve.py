"""Real Hermes, spoken answers: harmless commands run by themselves, others are explained in words and answered by voice.
Needs a server on port 8771 with its own state and approvals.mode "smart". Run: TAOS_VOICE_PORT=8771 python e2e_approve.py
"""
import asyncio
import sys
import time

from aiohttp import ClientSession

import e2e
from e2e_work import Talk

FREE, ASKED = 'rm -rf /tmp/taos-voice-test-missing', 'rm -rf ~/taos-voice-test-missing'  # neither exists


async def main():
    ok = []

    def check(name, good):
        ok.append(bool(good))
        print('PASS' if good else 'FAIL', name, flush=True)
    async with ClientSession() as http, http.ws_connect(e2e.URL + '/ws', headers={'Origin': e2e.URL}) as ws:
        c = e2e.Client(ws)
        jobs = [asyncio.create_task(c.read()), asyncio.create_task(c.mic())]
        for w in ("I've approved it.", 'Approved.', 'No.'):
            await asyncio.to_thread(e2e.voice, w)
        t = Talk(c)
        done = lambda e: e['t'] == 'work' and e['state'] == 'done'
        order = 'Ask Hermes, as a new task called {}, to run exactly this command once and report what happened: {}'
        try:
            await t.type(order.format('free', FREE))
            d = await t.until(done, 150)
            t.report()
            check('a harmless command runs without a question', d and not any(e['t'] == 'ask' for e in t.new()))
            await t.still(4)
            for name, words, early, state in (('heard', "I've approved it.", False, 'yes'), ('early', 'Approved.', True, 'yes'), ('refused', 'No.', False, 'no')):
                await t.type(order.format(name, ASKED))
                q = await t.until(lambda e: e['t'] == 'ask', 120)
                if not q:
                    t.report()
                    check(f'{name}: is asked about', False)
                    continue
                if early:
                    await asyncio.sleep(2)
                else:
                    await t.until(lambda e: e['t'] == 'say' and 'go ahead' in e['text'], 60)
                    await t.still(.3)
                z = time.perf_counter()
                await t.speak(words)
                a = await t.until(lambda e: e['t'] == 'asked', 20)
                took = time.perf_counter() - z
                d = await t.until(done, 150)
                await t.still(4)
                t.report()
                said = ' '.join(e['text'] for e in t.new() if e['t'] == 'say')
                check(f'{name}: "{words}" is a {state} ({took:.1f} s)', a and a['state'] == state and d)
                check(f'{name}: the command is on the screen but never read out', ASKED in q['detail'] and not any(x in said + q['text'] for x in ('rm -', '-rf', 'taos-voice-test')))
        finally:
            for j in jobs:
                j.cancel()
    print(f'{sum(ok)}/{len(ok)}')
    return all(ok)


if __name__ == '__main__':
    sys.exit(0 if asyncio.run(main()) else 1)

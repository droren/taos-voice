"""Does he remember? Typed questions to a server on port 8771 with its own state. Run twice with a restart in between: `first`, then `second`."""
import asyncio
import json
import re
import sys
import time

from aiohttp import ClientSession

U = 'http://127.0.0.1:8771'


async def ask(ws, text):
    await ws.send_json({'t': 'text', 'text': text})
    said, used, t, first = [], [], time.time(), None
    async for m in ws:
        if m.type.name != 'TEXT':
            continue
        e = json.loads(m.data)
        if e['t'] == 'say':
            first = first or time.time() - t
            said.append(e['text'])
            await ws.send_json({'t': 'saying', 'turn': e['turn'], 'i': e['i']})
        elif e['t'] == 'tool' and e['state'] == 'run':
            used.append(e['name'])
        elif e['t'] == 'end':
            await ws.send_json({'t': 'silent', 'turn': e['turn']})
            break
    plain = [re.sub(r'\W+', ' ', s.lower()).strip() for s in said]
    twice = [s for i, s in enumerate(plain) if len(s) > 8 and s in plain[:i]]
    print(f'\n> {text}\n< {" ".join(said)}\n  tools {used}, first words after {first or 0:.1f} s, repeated {twice}')
    return ' '.join(said).lower(), used, twice


async def main(part):
    ok = []
    async with ClientSession() as http, http.ws_connect(U + '/ws', headers={'Origin': U}) as ws:
        async def check(name, text, *words, tool=None):
            said, used, twice = await ask(ws, text)
            good = all(re.search(w, said) for w in words) and not twice and (tool is None or tool in used)
            ok.append(good)
            print('PASS' if good else 'FAIL', name)
        if part == 'first':
            await check('saves on request', 'Please remember that the code word for the test is marzipan.', tool='save_memory')
            await check('answers after a lookup without repeating', 'Search our earlier conversations: what did I say about the lighthouse or the plastic bottle lamp?', tool='recall_memory')
            await check('second lookup', 'And search for what we said about the gym.', r'gym', tool='recall_memory')
        else:
            await check('continues after a restart', 'What was the code word?', 'marzipan')
            await check('knows what was just discussed', 'What did I ask you to search for a moment ago?', r'gym|lighthouse|bottle')
    print(f'\n{sum(ok)}/{len(ok)}')
    sys.exit(sum(ok) != len(ok))


if __name__ == '__main__':
    asyncio.run(main(sys.argv[1]))

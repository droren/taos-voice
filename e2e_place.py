"""Where the model runs, for real: a strict stand-in for a cloud service, and a model on another machine.
The stand-in refuses every field that is not in the OpenAI API and lets the local model answer. It does not prove that a certain provider works.
Own state, port 8771. Run: python e2e_place.py [URL MODEL KEY_FILE of a model on another machine]
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aiohttp import ClientSession

import config

U = 'http://127.0.0.1:8771'
FIELDS = {'model', 'messages', 'stream', 'max_tokens', 'max_completion_tokens', 'temperature', 'tools', 'reasoning_effort'}
LOCAL = config.key_from(Path.home() / '.omlx/settings.json')
refused, keys, count = set(), set(), [0]


class Cloud(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        extra = set(d) - FIELDS
        refused.update(extra)
        keys.add(self.headers.get('Authorization'))
        count[0] += 1
        if extra or d['model'] != 'big-cloud-model':
            self.send_response(400)
            self.end_headers()
            return
        d.pop('reasoning_effort', None)
        d.update(model=config.MODEL, chat_template_kwargs={'enable_thinking': False})
        q = urllib.request.Request('http://127.0.0.1:8000/v1/chat/completions', json.dumps(d).encode(), {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + LOCAL})
        with urllib.request.urlopen(q, timeout=120) as r:
            self.send_response(200)
            self.end_headers()
            for line in r:
                self.wfile.write(line)
                self.wfile.flush()


async def talk(questions):
    out = []
    async with ClientSession() as h, h.ws_connect(U + '/ws', headers={'Origin': U}) as ws:
        place = json.loads((await ws.receive()).data).get('place')
        for q in questions:
            await ws.send_json({'t': 'text', 'text': q})
            said, tools, sound = [], [], 0
            while True:
                m = await asyncio.wait_for(ws.receive(), 90)
                if m.type.name == 'BINARY':
                    sound += len(m.data)
                    continue
                e = json.loads(m.data)
                if e['t'] == 'say':
                    said.append(e['text'])
                    await ws.send_json({'t': 'saying', 'turn': e['turn'], 'i': e['i']})
                elif e['t'] == 'tool' and e['state'] == 'run':
                    tools.append(e['name'])
                elif e['t'] == 'error':
                    said.append('[error]')
                elif e['t'] == 'end':
                    await ws.send_json({'t': 'silent', 'turn': e['turn']})
                    break
            print(f"  Q {q}\n  A {' '.join(said)[:400]}  {tools}", flush=True)
            out.append((' '.join(said), tools, sound))
    return place, out


def scenario(name, llm, questions):
    print('==', name, flush=True)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / 'config.json').write_text(json.dumps({'user': {'name': 'Alex'}, 'feeds': {}, 'llm': llm}))
        env = {**os.environ, 'TAOS_VOICE_CONFIG': str(t / 'config.json'), 'TAOS_VOICE_PORT': '8771', 'TAOS_VOICE_STATE': str(t / 'state'), 'TAOS_GALLERY': str(t / 'g'), 'HF_HUB_OFFLINE': '1'}
        p = subprocess.Popen([sys.executable, '-u', 'server.py'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, cwd=Path(__file__).parent)
        try:
            for _ in range(90):
                try:
                    urllib.request.urlopen(U + '/health', timeout=1)
                    break
                except (OSError, urllib.error.URLError):
                    time.sleep(1)
            return asyncio.run(talk(questions))
        finally:
            p.terminate()
            p.wait(20)


def main():
    ok = []

    def check(name, good):
        ok.append(bool(good))
        print('PASS' if good else 'FAIL', name, flush=True)
    where = 'Does what I say to you leave my home, or do you think on this Mac?'
    threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', 8772), Cloud).serve_forever, daemon=True).start()
    key = Path(tempfile.mkdtemp()) / 'cloud.key'
    key.write_text('test-cloud-key')
    place, a = scenario('strict cloud service', {'url': 'http://127.0.0.1:8772/v1', 'where': 'cloud', 'model': 'big-cloud-model', 'key_file': str(key), 'extra': {'max_completion_tokens': True, 'reasoning_effort': 'low'}},
                        ['In one sentence, why is the sky blue?', 'Please remember that my bicycle is green.', 'What colour is my bicycle?', where])
    check(f'the service accepts all {count[0]} requests', count[0] >= 5 and not refused)
    check('it answers with sound, uses tools and remembers', all(s for _, _, s in a) and 'save_memory' in a[1][1] and 'green' in a[2][0].lower())
    check('he says that it leaves the house', place == 'cloud' and re.search(r'leave|cloud|internet', a[3][0], re.I) and not re.search(r'nothing (?:you say )?leaves|entirely on (?:this|your)|does(?: not|n.t) leave your', a[3][0], re.I))
    check('only its own key was sent', keys == {'Bearer test-cloud-key'})
    if len(sys.argv) == 4:
        place, a = scenario('another machine at home', dict(zip(('url', 'model', 'key_file'), sys.argv[1:])), ['In one sentence, why is the sky blue?', where])
        check('he says that he thinks on another machine at home', place == 'network' and a[0][2] and re.search(r'another machine|home network|other machine|different machine', a[1][0], re.I))
    print(f'{sum(ok)}/{len(ok)}')
    return all(ok)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)

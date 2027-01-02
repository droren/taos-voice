"""The sound path is rebuilt after device changes and long silence. Muted headless Chrome, a fake server, no real microphone.

Run: .venv/bin/python e2e_sound.py
"""
import asyncio
import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from aiohttp import ClientSession, web

import studio

PORT, DEBUG = 8779, 9339
PAGE = Path(__file__).parent / 'ui/index.html'
GAME = '<body><script>addEventListener("keydown",e=>parent.postMessage(e.code,"*"))</script>'
got, frames, client, lid = [], [0], [None], [False]


async def ws(req):
    w = web.WebSocketResponse()
    await w.prepare(req)
    client[0] = w
    async for m in w:
        if m.type.name == 'TEXT':
            got.append(json.loads(m.data))
        elif m.type.name == 'BINARY':
            frames[0] += 1
    return w


async def speak(turn, seconds=1.0):
    await client[0].send_json({'t': 'say', 'turn': turn, 'i': 0, 'text': 'Hello there'})
    await client[0].send_bytes(struct.pack('<II', turn, 24000) + b'\x10\x10' * int(24000 * seconds))
    await client[0].send_json({'t': 'end', 'turn': turn})


def seen(kind, **k):
    return [m for m in got if m.get('t') == kind and all(m.get(a) == b for a, b in k.items())]


def check(name, ok):
    print('PASS' if ok else 'FAIL', name)
    if not ok:
        raise SystemExit(1)


async def main():
    app = web.Application()
    app.add_routes([web.get('/lid', lambda r: web.json_response({'closed': lid[0]})), web.get('/', lambda r: web.FileResponse(PAGE)), web.get('/ws', ws), web.get('/item/g/index.html', lambda r: web.Response(text=GAME, content_type='text/html'))])
    run = web.AppRunner(app)
    await run.setup()
    await web.TCPSite(run, '127.0.0.1', PORT).start()
    prof = tempfile.mkdtemp()
    p = subprocess.Popen([studio.CHROME, '--headless=new', f'--remote-debugging-port={DEBUG}', f'--user-data-dir={prof}', '--mute-audio', '--enable-unsafe-swiftshader', '--use-fake-device-for-media-stream',
                          '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', 'about:blank'], stderr=subprocess.DEVNULL)
    try:
        async with ClientSession() as h:
            for _ in range(50):
                try:
                    tab = [x for x in await (await h.get(f'http://127.0.0.1:{DEBUG}/json')).json() if x['type'] == 'page'][0]
                    break
                except Exception:
                    await asyncio.sleep(.3)
            async with h.ws_connect(tab['webSocketDebuggerUrl'], max_msg_size=0) as c:
                n = 0

                async def js(e):
                    nonlocal n
                    n += 1
                    await c.send_json({'id': n, 'method': 'Runtime.evaluate', 'params': {'expression': e, 'returnByValue': True, 'awaitPromise': True}})
                    while True:
                        r = json.loads((await c.receive()).data)
                        if r.get('id') == n:
                            assert 'exceptionDetails' not in r['result'], r
                            return r['result']['result'].get('value')
                await js(f"location.href='http://127.0.0.1:{PORT}/?quiet=6000';0")
                await asyncio.sleep(2)
                await js('wake().then(()=>0)')
                await asyncio.sleep(1)
                check('microphone delivers', frames[0] > 5)

                await speak(1)
                await asyncio.sleep(1.6)
                check('normal speech: heard to the end, no rebuild', seen('silent', turn=1) and not seen('rewired'))

                await speak(2, 4)
                await asyncio.sleep(.3)
                await js("window.first=ctx;navigator.mediaDevices.dispatchEvent(new Event('devicechange'));0")
                await asyncio.sleep(2.7)
                check('device change: speech is not cut', not seen('rewired') and await js('ctx===first&&sources.size>0'))
                await asyncio.sleep(2)
                check('device change: rebuilt when he is silent', len(seen('rewired', why='devices')) == 1 and seen('silent', turn=2) and await js("ctx!==first&&first.state==='closed'&&ctx.state==='running'"))
                before = frames[0]
                await asyncio.sleep(1)
                check('microphone delivers after the rebuild', frames[0] > before + 5 and await js("stream.getTracks().every(t=>t.readyState==='live')"))
                await asyncio.sleep(2)
                check('no rebuild loop', len(seen('rewired')) == 1)

                await asyncio.sleep(4)
                await speak(3)
                await asyncio.sleep(.02)
                early = seen('silent', turn=3)
                await asyncio.sleep(2.5)
                check('long silence: rebuilt first, then spoken in full', len(seen('rewired', why='quiet')) == 1 and seen('saying', turn=3) and len(seen('silent', turn=3)) == 1 and not early)
                order = [m['t'] for m in got if m['t'] in ('rewired', 'saying', 'silent')][-3:]
                check('order is rebuild, speech, end', order == ['rewired', 'saying', 'silent'])

                async def press(code, key, vk):
                    for t in ('keyDown', 'keyUp'):
                        await c.send_json({'id': 0, 'method': 'Input.dispatchKeyEvent', 'params': {'type': t, 'code': code, 'key': key, 'windowsVirtualKeyCode': vk, **({'text': key} if t == 'keyDown' and len(key) == 1 else {})}})
                    await asyncio.sleep(.3)
                await js("window.keys=[];addEventListener('message',e=>keys.push(e.data));0")
                await client[0].send_json({'t': 'board', 'item': {'id': 'g', 'file': 'index.html', 'title': 'Game', 'kind': 'game', 'created': '2026-01-01T10:00:00', 'path': 'x'}})
                await asyncio.sleep(1)
                await press('Space', ' ', 32)
                await press('ArrowRight', 'ArrowRight', 39)
                check('a game gets the keys at once, the microphone stays on', await js("keys.join()") == 'Space,ArrowRight' and await js('micOn'))
                await js("document.activeElement.blur();window.focus();0")
                await press('Space', ' ', 32)
                await press('Space', ' ', 32)
                check('after losing focus the game gets it back, the microphone stays on', await js("keys.length") >= 3 and await js('micOn'))
                await client[0].send_json({'t': 'close_board'})
                await asyncio.sleep(.5)
                await press('Space', ' ', 32)
                check('without a board, Space is the microphone switch', not await js('micOn') and 'Microphone off' in await js("$('state').textContent"))
                await js('mic(true).then(()=>0)')

                # A closed lid: the built-in microphone is the default and weak, a webcam hears well, a headset hears nothing.
                await js('''(()=>{const real=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);window.asked=[];
                  const names={cam:['Webcam',.2],head:['Headset',0],phone:['My iPhone Microphone',.9]};
                  navigator.mediaDevices.getUserMedia=async c=>{const id=c.audio.deviceId?.exact;asked.push(id||'default');const [label,loud]=names[id]||['MacBook Pro Microphone',window.zeros?0:.004];
                    const o=ctx.createOscillator(),g=ctx.createGain(),d=ctx.createMediaStreamDestination();g.gain.value=loud;o.connect(g);g.connect(d);o.start();Object.defineProperty(d.stream.getAudioTracks()[0],'label',{value:label});return d.stream};
                  navigator.mediaDevices.enumerateDevices=async()=>Object.entries(names).map(([deviceId,[label]])=>({kind:'audioinput',deviceId,label}));rewired=0;rewireSoon('devices')})()''')
                await asyncio.sleep(9)
                check('lid open: the built-in microphone is kept', await js("asked.every(x=>x==='default')&&stream.getAudioTracks()[0].label") == 'MacBook Pro Microphone')
                await js("window.loads=0;const add=AudioWorklet.prototype.addModule;AudioWorklet.prototype.addModule=function(...a){loads++;return add.apply(this,a)};0")
                lid[0] = True
                await asyncio.sleep(9)
                check('the sound module is not loaded twice', await js('loads') == 0)
                check('lid closed: the webcam is used, the phone is never opened', await js("stream.getAudioTracks()[0].label") == 'Webcam' and not await js("asked.includes('phone')") and len(seen('rewired', why='lid closed')) == 1)
                before = frames[0]
                await asyncio.sleep(1)
                check('it delivers', frames[0] > before + 5)
                lid[0] = False
                await js("window.zeros=true;rewired=0;rewireSoon('devices');0")
                await asyncio.sleep(10)
                check('a microphone with only zeros is replaced', await js("stream.getAudioTracks()[0].label") == 'Webcam' and len(seen('rewired', why='silent mic')) == 1)
                got[:] = [m for m in got if m.get('t') != 'rewired'] + [{'t': 'rewired'}] * 2

                await js('mic(false).then(()=>0)')
                await js("rewired=0;rewireSoon('devices');0")
                await asyncio.sleep(3)
                check('a microphone that is off stays off', await js('!micOn&&!stream') and len(seen('rewired')) == 3)
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(prof, ignore_errors=True)
        await run.cleanup()


asyncio.run(main())

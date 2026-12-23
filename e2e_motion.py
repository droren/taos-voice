"""How much the picture moves from frame to frame in each state. Headless Chrome, a fake server and fake sound.

Run: .venv/bin/python e2e_motion.py [other index.html to compare with]
"""
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from aiohttp import ClientSession, web

import studio

PORT, DEBUG = 8780, 9340
MEASURE = '''(async(open)=>{
  connect=()=>{};if(ws)ws.onclose=null;ctx={sampleRate:48000,currentTime:0};micOn=true;
  let k=0;const fake={getByteFrequencyData(b){k++;for(let i=0;i<b.length;i++)b[i]=Math.max(0,(150+70*Math.sin(k*.9+i*.05)*Math.sin(k*.23))*Math.exp(-i/90))}};ana=micAna=fake;
  const W=gl.drawingBufferWidth,H=gl.drawingBufferHeight,buf=new Uint8Array(W*H*4);let old=null;
  const run=async(s,n)=>{state=s;const d=[];for(let j=0;j<n;j++)await new Promise(ok=>requestAnimationFrame(()=>{gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,buf);
    const g=new Float32Array(W*H);for(let i=0;i<g.length;i++)g[i]=buf[i*4+2];if(old){let t=0;for(let i=0;i<g.length;i++)t+=Math.abs(g[i]-old[i]);d.push(t/g.length)}old=g;ok()}));return d};
  const mean=a=>a.reduce((x,y)=>x+y,0)/a.length,out={};
  T=open;await run('idle',50);out.idle=mean(await run('idle',30));out.listening=(await run('listening',30),mean(await run('listening',40)));
  micAna={getByteFrequencyData(b){b.fill(0)}};out.to_thinking=mean(await run('thinking',14));await run('thinking',30);out.thinking=mean(await run('thinking',30));
  out.to_speaking=mean(await run('speaking',14));await run('speaking',30);out.speaking=mean(await run('speaking',40));return JSON.stringify(out)})'''


async def ws(req):
    w = web.WebSocketResponse()
    await w.prepare(req)
    async for _ in w:
        pass
    return w


async def main():
    pages = {'now': Path(__file__).parent / 'ui/index.html', **({'other': Path(sys.argv[1])} if len(sys.argv) > 1 else {})}
    app = web.Application()
    app.add_routes([web.get('/ws', ws), *(web.get(f'/{n}', lambda r, p=p: web.FileResponse(p)) for n, p in pages.items())])
    run = web.AppRunner(app)
    await run.setup()
    await web.TCPSite(run, '127.0.0.1', PORT).start()
    prof = tempfile.mkdtemp()
    p = subprocess.Popen([studio.CHROME, '--headless=new', f'--remote-debugging-port={DEBUG}', f'--user-data-dir={prof}', '--mute-audio', '--enable-unsafe-swiftshader', '--window-size=420,420', 'about:blank'], stderr=subprocess.DEVNULL)
    found = {}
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
                for name in pages:
                    for opened in (10, 7200):
                        await js(f"location.href='http://127.0.0.1:{PORT}/{name}';0")
                        await asyncio.sleep(2)
                        found[name, opened] = m = json.loads(await js(f'{MEASURE}({opened})'))
                        print(f'{name:6} open {opened:5} s ', '  '.join(f'{k} {v:.2f}' for k, v in m.items()))
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(prof, ignore_errors=True)
        await run.cleanup()
    ok = True
    for opened in (10, 7200):
        m = found['now', opened]
        for name, good in (('thinking starts without a rush', m['to_thinking'] < 1.6 * m['thinking']), ('listening is calmer than speaking', m['listening'] < .75 * m['speaking'])):
            print('PASS' if good else 'FAIL', name, f'(open {opened} s)')
            ok &= good
    sys.exit(not ok)


if __name__ == '__main__':
    asyncio.run(main())

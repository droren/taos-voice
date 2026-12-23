"""Client for the Hermes gateways on this Mac and the home machine: the same local protocol that Hermes Desktop uses.

Both gateways listen on loopback only. The home machine is reached through SSH. Tickets are single-use and never stored.
"""
import asyncio
import json
import os
import re
import shlex
import socket
import uuid
from pathlib import Path

from aiohttp import ClientError, ClientTimeout, WSMsgType

from config import HERE, HOME, HOME_HOST, OFFLINE_PROFILE

# home: another Mac through SSH. here: this Mac. offline: a profile on this Mac that has local models only and asks before protected commands.
HOSTS = tuple(h for h, on in (('home', HOME_HOST), ('here', True), ('offline', HOME_HOST and OFFLINE_PROFILE)) if on)
NAMES = {'home': HOME, 'here': HERE, 'offline': HERE}
SSH = ['/usr/bin/ssh', '-T', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oForwardAgent=no', '-oConnectTimeout=5']
ATTACH = '"$HOME/.local/bin/hermes" gateway attach --json'
MAX_FRAME = 8 * 1024 * 1024


class HermesError(RuntimeError):
    """`str()` is a short reason that is safe to show."""


class Unreachable(HermesError):
    """No connection was made, so nothing was sent."""


class Link:
    """One connection to one gateway. Events are handed to the queue of the session they belong to."""

    def __init__(self, http, host):
        assert host in HOSTS
        self.http, self.host = http, host
        self.ws = self.tunnel = self.reader = None
        self.calls, self.watchers = {}, {}
        self.lock = asyncio.Lock()

    async def _attach(self):
        local = ATTACH.replace(' gateway', f' -p {shlex.quote(OFFLINE_PROFILE)} gateway') if self.host == 'offline' else ATTACH
        cmd = [*SSH, HOME_HOST, ATTACH] if self.host == 'home' else ['/bin/sh', '-c', local]
        env = {k: os.environ[k] for k in ('HOME', 'USER', 'PATH', 'LANG', 'SSH_AUTH_SOCK', 'TMPDIR') if k in os.environ}
        p = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env)
        try:
            out, _ = await asyncio.wait_for(p.communicate(), 30)
        except asyncio.TimeoutError:
            p.kill()
            raise HermesError('attach timed out')
        for line in out.decode(errors='replace').splitlines():
            if line.startswith('{'):
                d = json.loads(line)
                if d.get('state') == 'ready':
                    return d
        raise HermesError('gateway not ready')

    async def connect(self):
        async with self.lock:
            if self.ws and not self.ws.closed:
                return
            await self._drop()
            d = await self._attach()
            m = re.fullmatch(r'ws://127\.0\.0\.1:(\d{2,5})/api/ws', d['url'])
            if not m:
                raise HermesError('unexpected gateway address')
            port = int(m[1])
            if self.host == 'home':
                port = await self._forward(port)
            self.ws = await self.http.ws_connect(f'ws://127.0.0.1:{port}/api/ws', protocols=d['protocols'], max_msg_size=MAX_FRAME, autoping=True,
                                                 headers={'Host': f'127.0.0.1:{m[1]}'}, timeout=ClientTimeout(sock_connect=5))
            if self.ws.protocol != 'hermes-gateway-v1':
                await self._drop()
                raise HermesError('unexpected protocol')
            self.reader = asyncio.create_task(self._read(self.ws))

    async def _forward(self, remote):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            local = s.getsockname()[1]
        self.tunnel = await asyncio.create_subprocess_exec(
            *SSH, '-N', '-oExitOnForwardFailure=yes', '-oServerAliveInterval=20', '-oControlPath=none', '-L', f'127.0.0.1:{local}:127.0.0.1:{remote}', HOME_HOST,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        for _ in range(80):
            if self.tunnel.returncode is not None:
                break
            try:
                _, w = await asyncio.open_connection('127.0.0.1', local)
                w.close()
                return local
            except OSError:
                await asyncio.sleep(0.1)
        raise HermesError('no tunnel to ' + NAMES[self.host])

    async def _read(self, ws):
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                for line in m.data.splitlines():
                    if line.strip():
                        self._frame(json.loads(line))
        finally:
            for f in self.calls.values():
                if not f.done():
                    f.set_exception(HermesError('connection lost; the outcome is unknown'))
            self.calls.clear()
            for q in self.watchers.values():
                q.put_nowait(None)

    def _frame(self, f):
        if f.get('method') == 'event':
            p = f.get('params') or {}
            q = self.watchers.get(p.get('session_id'))
            if q:
                q.put_nowait(p)
        elif f.get('id') in self.calls and 'method' not in f:
            call = self.calls.pop(f['id'])
            if call.done():
                return
            if 'error' in f:
                e = f['error'] or {}
                reason = str((e.get('data') or {}).get('reason') or e.get('message') or 'request failed')
                call.set_exception(HermesError(re.sub(r'[^\w :.,/-]', '', reason)[:120]))
            else:
                call.set_result(f.get('result'))

    async def rpc(self, method, timeout=30, **params):
        try:
            await self.connect()
        except (HermesError, OSError, ClientError, ValueError, KeyError) as e:
            raise Unreachable(f'Hermes on {NAMES[self.host]} cannot be reached') from e
        i = uuid.uuid4().hex
        self.calls[i] = f = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send_str(json.dumps({'jsonrpc': '2.0', 'id': i, 'method': method, 'params': params}))
            return await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            raise HermesError('no answer from ' + NAMES[self.host])
        finally:
            self.calls.pop(i, None)

    async def _drop(self):
        if self.reader:
            self.reader.cancel()
        if self.ws:
            await self.ws.close()
        if self.tunnel and self.tunnel.returncode is None:
            self.tunnel.terminate()
        self.ws = self.reader = self.tunnel = None

    close = _drop

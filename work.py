"""Work in real Hermes sessions by voice. What the user answers is decided here, in code. Which commands need no question: approve.py."""
import asyncio
import datetime
import json
import os
import re
import time
import uuid

from config import HERE, HOME, HOME_HOST, MATRIX, NOTES, SPARE_PROVIDER, TASK_MODEL, USER, spare_worker
from hermes_link import HOSTS, NAMES, SSH, HermesError, Link, Unreachable

TITLE = 'Taos voice'
MAX_RUNS = 4  # the second Mac answers four requests at a time
MAX_LOCAL = 2  # on this Mac the tasks share the model with the conversation
AWAY = 60  # seconds before the home machine is tried again
RECHECK = (2, 5, 15)  # seconds between attempts to find a task again after a lost connection
# A yes is a sentence made only of these words, with at least one that grants something. Any other word ("but", "only", "not") makes it no yes.
GRANT = re.compile(r"\b(?:yes|yeah|yep|yup|sure|approved?|allow(?:ed)?|confirm(?:ed)?|go ahead|go for it|do it|run it|send it|of course|absolutely|you (?:may|can)|that's (?:fine|okay|ok)|ja|japp|godkän(?:n|ner|ns|t|ts)|kör)\b")
YES_WORDS = set("yes yeah yep yup sure ok okay please taos sir approve approved allow allowed confirm confirmed go ahead for it do run send of course absolutely you may can i i've i'm have "
                "already just that that's is it's fine this the command script then now right thanks thank uh um well and to with ja japp godkänn godkänner godkänt godkänns kör den det bara på".split())
NOT_YES = re.compile(r"^(?:(?:uh|um|well|and|okay|ok)\s)*(?:have|is|can|may|do i|did|should|shall|what|why|i can|i may|i do|i have to|kan)\b")
EXPLICIT = re.compile(r"\b(?:approved?|allow(?:ed)?|confirm(?:ed)?|godkän\w*)\b")  # cannot be small talk
NO = re.compile(r"(?:(?:no|nope|nej|taos|please|ok|okay|uh|um)[\s,.!]+)*(?:no|nope|nej|don't|do not|(?:don't|do not) (?:do|run|send|allow|approve) (?:it|that|this)|i (?:don't|do not) (?:approve|allow)(?: (?:it|that|this))?|not now|skip (?:it|that|this)|deny|denied|cancel(?: (?:it|that))?|stop|never ?mind|leave it|absolutely not|no thanks?|no thank you|avbryt|gör inte det)(?:[\s,.!]+(?:please|taos|do it|thanks|thank you|do that|don't|tack))*", re.I)
SHOWN = 1.5  # seconds a question must have been on the screen before "approved" counts without having been heard


def verdict(text):
    """True for a plain yes, False for a plain no, None for anything else. "Yes, but ..." is not a yes."""
    bare = re.sub(r"[^\w']+", ' ', text.replace('’', "'")).strip()
    if NO.fullmatch(bare):
        return False
    low = bare.lower()
    yes = GRANT.search(low) and set(low.split()) <= YES_WORDS and not NOT_YES.search(low) and '?' not in text
    return True if yes else None


def spoken_command(command, limit=110):
    one = ' '.join(str(command or '').split())
    return one if len(one) <= limit else one[:limit].rsplit(' ', 1)[0] + ' ... the rest is on the screen'


def key_of(name):
    return ' '.join(re.findall(r'\w+', name.lower()))


def written(message):
    """The text of a stored message. Hermes calls it `content`, as a string or in parts; older versions `text`."""
    c = message.get('content') or message.get('text') or ''
    if isinstance(c, list):
        c = '\n'.join(str(p.get('text') or '') for p in c if isinstance(p, dict))
    return str(c).strip()


def is_local(provider):
    return str(provider or '').startswith(('omlx', 'custom', 'local'))


class Work:
    """The Hermes tasks of one conversation window. Each task has a session of its own, so they run side by side."""

    def __init__(self, http, state_dir, tell, ask, show, review=None):
        self.review, self.log = review, state_dir / 'approvals.jsonl'  # review(command, reason) -> (may run, what it does, risks)
        self.links = {h: Link(http, h) for h in HOSTS}
        self.away_until = 0
        self.file = state_dir / 'hermes.json'
        self.tell, self.ask, self.show = tell, ask, show  # callbacks: result for the model, spoken question, screen event
        self.rows, self.current = [], None  # current: a session that the user opened himself
        self.tasks, self.runs, self.queue = {}, {}, []  # task key -> session; session id -> run; open questions, the first is being asked
        self.load()

    @property
    def pending(self):
        return self.queue[0] if self.queue else None

    def load(self):
        try:
            d = json.loads(self.file.read_text())
        except (OSError, ValueError):
            return
        old = [{'name': 'General', 'id': d['id'], 'at': 0}] if 'id' in d else []
        for t in d.get('tasks', old):
            if t.setdefault('host', HOSTS[0]) not in HOSTS:  # that machine is no longer set up
                continue
            self.tasks[key_of(t['name'])] = {'source': 'cli', 'title': f"{TITLE}: {t['name']}", **t}

    def store(self):
        rows = sorted(self.tasks.values(), key=lambda t: -t['at'])[:30]
        with open(os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
            json.dump({'tasks': [{k: t.get(k) for k in ('name', 'id', 'at', 'input', 'host')} for t in rows]}, f)

    # ---- choosing a session
    async def sessions(self):
        async def one(host):
            try:
                # Open sessions are only in the live list, closed ones only in the stored list.
                parts = [await self.links[host].rpc('session.list', scope=k, limit=40, picker=True) for k in ('live', 'stored')]
                matrix = (await self._matrix_now())[0] if host == 'home' and MATRIX else None
            except (HermesError, OSError, ValueError) as e:
                return [{'host': host, 'error': str(e) or type(e).__name__}]
            out, voice = [], 0
            found = {s['session_id']: s for p in reversed(parts) for s in p['sessions']}
            for s in sorted(found.values(), key=lambda s: -(s.get('last_active_at') or s.get('started_at') or 0)):
                if s.get('source') not in ('matrix', 'local', 'cli', 'tui', 'gui') or not s.get('title') and s['source'] != 'matrix':
                    continue
                if str(s.get('title')).startswith(TITLE):  # his own tasks must not push the real sessions off the list
                    voice += 1
                    if voice > 2:
                        continue
                if s['source'] == 'matrix' and s['session_id'] != matrix:  # only one Matrix chat is live
                    continue
                out.append({'host': host, 'id': s['session_id'], 'title': (s.get('title') or 'Matrix chat')[:80], 'source': s['source'], 'running': s['running'],
                            'at': s.get('last_active_at') or s.get('started_at') or 0, 'last_reply': (s.get('last_reply') or '')[:400]})
            return [r for i, r in enumerate(out) if i < 9 or r['source'] == 'matrix']
        rows = [r for part in await asyncio.gather(*(one(h) for h in HOSTS if h != 'offline')) for r in part]
        self.rows = sorted((r for r in rows if 'id' in r), key=lambda r: -r['at'])
        return self.rows, [r for r in rows if 'error' in r]

    async def open(self, which):
        which = which.strip().lower()
        if which in ('voice', 'default', 'own', 'home'):
            self.current = None
            await self.show(t='session', title='')
            return {'title': f'separate tasks on {NAMES[HOSTS[0]]}', 'host': HOSTS[0], 'asks': True, 'model': 'the local model'}
        if not self.rows or which == 'matrix':
            await self.sessions()
        if which == 'matrix':
            row = next((r for r in self.rows if r['source'] == 'matrix'), None)
        else:
            row = self.rows[int(which) - 1] if which.isdigit() and 0 < int(which) <= len(self.rows) else None
        if row is None:
            raise HermesError('no such session; list the sessions first')
        row = dict(row, name=row['title'][:40], at=time.time())
        await self._attach(row)
        self.current = row
        await self.show(t='session', host=NAMES[row['host']], title=row['title'], source=row['source'], asks=row['asks'], local=row['local'], model=row['model'])
        return row

    def _pin(self, host):
        """The model for his own tasks. The offline profile has local models only and chooses itself."""
        if not TASK_MODEL['model'] or host == 'offline':
            return {}
        return {**TASK_MODEL, 'provider': SPARE_PROVIDER} if SPARE_PROVIDER and spare_worker() else TASK_MODEL

    async def _attach(self, row):
        """Subscribe to the session and learn how it behaves right now."""
        if row['source'] == 'matrix':
            await self._matrix_ok(row)
        s = await self.links[row['host']].rpc('session.resume', session_id=row['id'], omit_messages=True)
        info = s['info']
        # A session that never asks gets its questions from us instead.
        row['asks'] = info.get('approval_mode') in ('manual', 'smart') and not info.get('yolo')
        row['model'], row['local'] = info.get('model'), is_local(info.get('provider'))
        pin = self._pin(row['host'])
        if pin and row['title'].startswith(TITLE) and row['id'] not in self.runs and row['local'] and row.get('on', TASK_MODEL['provider']) != pin['provider']:
            await self.links[row['host']].rpc('session.mutate', session_id=row['id'], request_id=uuid.uuid4().hex, operation='model', payload=dict(pin),
                                              expected_revision=s['revision'], expected_generation=s['execution_generation'])  # an earlier task moves along
            row['on'] = pin['provider']
            self.store()
        return s

    async def _task(self, name, where=''):
        """The session for a task: the one the user opened, an earlier task with this name, or a new one."""
        k = key_of(name)
        if k in ('open', 'open session', 'current') and self.current:
            return self.current
        if self.current and k == key_of(self.current['name']):
            return self.current
        name = ' '.join(name.split())[:40] or 'General'
        known = self.tasks.get(k)
        host = self._wanted(where) or (known['host'] if known and known['id'] in self.runs else await self._host())
        if known and known['host'] != host:
            name += f' on {NAMES[host]}'  # the earlier session stays on the other machine with its history
        pin = self._pin(host)
        old = self.tasks.get(key_of(name))
        if old and not (pin and old.get('local') is False and is_local(pin['provider']) and old['id'] not in self.runs):
            return old  # one that was made on a cloud model by mistake is replaced instead
        s = await self.links[host].rpc('session.create', title=f'{TITLE}: {name} {uuid.uuid4().hex[:4]}', **pin)
        self.tasks[key_of(name)] = row = {'name': name, 'host': host, 'id': s['session_id'], 'title': f'{TITLE}: {name}', 'source': 'cli', 'at': time.time(), **({'on': pin['provider']} if pin else {})}
        self.store()
        return row

    def _wanted(self, where):
        """The machine he named. On this Mac his tasks use the profile with local models when there is one."""
        k = key_of(where)
        if not k or 'home' not in self.links:
            return None
        if k == key_of(HOME):
            return 'home'
        if k in (key_of(HERE), 'here', 'this mac'):
            return 'offline' if 'offline' in self.links else 'here'
        raise HermesError(f'tasks can run on {HERE} or {HOME}, and other machines are reached from there')

    async def _host(self):
        """The home machine, or Hermes on this Mac with local models only when the home machine cannot be reached, for example on the road."""
        if time.time() < self.away_until:
            return HOSTS[-1]
        if 'home' not in self.links:
            return 'here'
        try:
            await self.links['home'].rpc('session.list', scope='live', limit=1, picker=True)
            return 'home'
        except Unreachable:
            self.away_until = time.time() + AWAY
            return HOSTS[-1]

    async def _matrix_now(self):
        """(id, clean) of the Matrix chat that is in use. The newest one in the list may be an empty leftover."""
        p = await asyncio.create_subprocess_exec(*SSH, HOME_HOST, MATRIX, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            out, _ = await asyncio.wait_for(p.communicate(), 20)
        except asyncio.TimeoutError:
            p.kill()
            raise HermesError('the Matrix check timed out')
        m = re.search(r'Matrix DM: (\S+) \| (.*)', out.decode(errors='replace'))
        return (m[1], not p.returncode and m[2].startswith('connected, no pending')) if m else (None, False)

    async def _matrix_ok(self, row):
        """The user's rule: never send into a Matrix chat that is busy, uncertain or no longer the current one."""
        if await self._matrix_now() != (row['id'], True):
            raise HermesError('the Matrix chat is busy, uncertain or has moved on')

    # ---- working
    async def request(self, task, instruction, confirm, where=''):
        """Send an instruction, or ask first. Returns what the model may say about it."""
        row = await self._task(task, where)
        if any(p['row'] is row for p in self.queue):
            raise HermesError(f'the task "{row["name"]}" waits for an answer from {USER} first')
        if row['id'] in self.runs:
            if not row['title'].startswith(TITLE):
                raise HermesError('that session is busy; wait until it has finished')
            if confirm:
                await self._question({'kind': 'send', 'text': instruction, 'row': row}, f'Shall I pass this on to the running task: {spoken_command(instruction, 160).rstrip(" .")}?', instruction)
                return f'NOT sent yet. {USER} is being asked to confirm. Say nothing more.'
            await self._steer(row, instruction)
            return f'Passed on to the running task "{row["name"]}" on {NAMES[row["host"]]}. It reads this after its current step.'
        if len(self.runs) >= MAX_RUNS:
            raise HermesError(f'{MAX_RUNS} tasks are already running')
        if row['host'] == 'offline' and sum(r['row']['host'] == 'offline' for r in self.runs.values()) >= MAX_LOCAL:
            raise HermesError(f'{HERE} runs at most {MAX_LOCAL} tasks beside the conversation')
        await self._attach(row)
        if confirm or not row['asks'] or not row['local']:
            why = 'That session runs commands without asking. ' if not row['asks'] else ''
            why += f'It uses a cloud model, {row["model"]}. ' if not row['local'] else ''
            await self._question({'kind': 'send', 'text': instruction, 'row': row}, f'{why}Shall I pass this on: {spoken_command(instruction, 160).rstrip(" .")}?', instruction)
            return f'NOT sent yet. {USER} is being asked to confirm. Say nothing more.'
        await self._submit(row, instruction)
        away = f' {HOME} cannot be reached, so it runs without the history of earlier tasks there. Mention that once.' if self._away(row) else ''
        return f'Started on {NAMES[row["host"]]} as the task "{row["name"]}", {len(self.runs)} running now.{away} The result will be announced. Do not guess it.'

    def _away(self, row):
        return row['host'] == 'offline' and time.time() < self.away_until

    async def _steer(self, row, text):
        """Add something to a task that is running, without interrupting it."""
        run = self.runs[row['id']]
        if not run['generation']:
            raise HermesError(f'"{row["name"]}" has not started yet; try again in a moment')
        r = await self.links[row['host']].rpc('session.steer', session_id=row['id'], execution_generation=run['generation'], text=f'{USER} adds: {text}')
        if r.get('status') == 'rejected':
            raise HermesError('the running task did not take the addition; it may just have finished')
        run['step'] = f'was told: {text}'[:160]
        await self.changed()

    async def _submit(self, row, text):
        if row['id'] in self.runs:
            return await self._steer(row, text)  # he said yes to an addition
        if row['source'] == 'matrix':
            await self._matrix_ok(row)
        link, q = self.links[row['host']], asyncio.Queue()
        link.watchers[row['id']] = q
        voice = row['title'].startswith(TITLE)
        body = text + (f'\n\n(Spoken request from {USER} through Taos voice. Other tasks may be running at the same time: do not touch files or services outside of this one. Do the work, then answer in short plain English.)' if voice else '')
        if voice:
            body += f'\n(You run on {NAMES[row["host"]]} itself. {NOTES}'.rstrip() + ')'
        if self._away(row):
            body += f'\n({HOME} cannot be reached. Other home machines and the internet may be missing too: check, and say so instead of guessing.)'
        one = uuid.uuid4().hex
        row['at'], row['input'] = time.time(), one
        self.store()
        try:
            receipt = await link.rpc('prompt.submit', session_id=row['id'], text=body, submission_id=one, input_id=one)
        except HermesError:
            link.watchers.pop(row['id'], None)
            raise
        self._start(row, q, receipt['admission_id'], text)
        await self.changed()

    def _start(self, row, q, admission, text):
        run = self.runs[row['id']] = {'admission': admission, 'generation': None, 'row': row, 'decided': [], 'text': text, 'at': time.time(), 'steps': 0, 'step': 'starting'}
        run['task'] = asyncio.create_task(self._follow(q, run))
        return run

    async def changed(self):
        await self.show(t='tasks', rows=self.status())

    def status(self):
        asked = {p['row']['id'] for p in self.queue}
        return [{'name': r['row']['name'], 'machine': NAMES[r['row']['host']], 'minutes': round((time.time() - r['at']) / 60, 1), 'steps': r['steps'], 'latest_step': r['step'],
                 'state': f'waiting for the yes or no of {USER}' if r['row']['id'] in asked else 'working', 'model': f"{r['row'].get('model')} ({'local' if r['row'].get('local') else 'cloud'})"} for r in self.runs.values()]

    async def _follow(self, q, run):
        row, result = run['row'], None
        link = self.links[row['host']]
        try:
            while result is None:
                e = await q.get()
                if e is None:
                    result = await self._find_again(run, q)
                    continue
                if e.get('admission_id') != run['admission']:
                    continue  # someone else's turn in the same session, for example from the phone
                run['generation'] = e.get('execution_generation') or run['generation']
                kind, p = e['type'], e.get('payload') or {}
                if kind == 'tool.start':
                    run['steps'], run['step'] = run['steps'] + 1, f"started {p.get('name')}: {' '.join(str(p.get('context') or '').split())}"[:160]
                    await self.changed()
                elif kind in ('approval.request', 'clarify.request'):
                    await self._prompted(run, kind.split('.')[0], p)
                elif kind in ('approval.settled', 'clarify.settled'):
                    for x in [x for x in self.queue if x.get('id') == p.get('prompt_id')]:
                        await self._clear(x, 'answered')
                elif kind == 'message.complete':
                    result = str(p.get('text') or p.get('content') or 'It finished without a written answer.')
                elif kind in ('error', 'turn.error', 'turn.failed'):
                    result = 'The task failed: ' + str(p.get('message') or p.get('text') or kind)[:400]
        finally:
            if link.watchers.get(row['id']) is q:
                link.watchers.pop(row['id'])
            if self.runs.get(row['id']) is run:
                self.runs.pop(row['id'])
            for x in [x for x in self.queue if x.get('run') is run]:
                await self._clear(x, 'ended')
        await self._finished(run, result)

    async def _finished(self, run, result):
        row = run['row']
        result = re.sub(r'^\W*\**Reasoning:\**\s*```.*?```\s*', '', result, flags=re.S).strip() or 'It finished without a written answer.'
        facts = [f'{USER} {"APPROVED" if yes else "DENIED"}: {what}.' + ('' if yes else ' That did NOT happen.') for yes, what in run['decided']]
        row['input'] = None
        self.store()
        await self.changed()
        await self.show(t='work', state='done', title=row['name'], text=result)
        await self.tell(row['name'], ' '.join([*facts, result]))

    async def _find_again(self, run, q):
        """The connection broke. Look, never send again. None means that the task is being followed once more."""
        row = run['row']
        for wait in RECHECK:
            await asyncio.sleep(wait)
            try:
                self.links[row['host']].watchers[row['id']] = q
                return await self._look(run)
            except (HermesError, OSError, KeyError, ValueError):
                continue
        return 'The connection was lost. The outcome is UNKNOWN. Do not send it again; check the session.'

    async def _look(self, run):
        """Is it still running? Returns None if so, otherwise the last answer in the session."""
        row = run['row']
        s = await self._attach(row)
        mine = next((p for p in s['pending'] if p['input_id'] == row.get('input') or p['admission_id'] == run['admission']), None)
        if mine:
            run['admission'], run['generation'] = mine['admission_id'], s['execution_generation']
            for p in s['prompts']:
                if not any(x.get('id') == p['prompt_id'] for x in self.queue):
                    await self._prompted(run, p['kind'], p)
            return None
        s = await self.links[row['host']].rpc('session.resume', session_id=row['id'])
        last = next((m for m in reversed(s['messages']) if m['role'] in ('user', 'assistant') and written(m)), None)
        return written(last) if last and last['role'] == 'assistant' else 'The task ended without an answer. The outcome is UNKNOWN.'

    async def restore(self):
        """After a restart of the app: pick up tasks that were still running, and report those that finished meanwhile."""
        for row in [t for t in self.tasks.values() if t.get('input') and t['id'] not in self.runs]:
            q = self.links[row['host']].watchers[row['id']] = asyncio.Queue()
            run = {'admission': None, 'generation': None, 'row': row, 'decided': [], 'text': '', 'at': row['at'], 'steps': 0, 'step': 'picked up again'}
            self.runs[row['id']] = run
            try:
                result = await self._look(run)
            except (HermesError, OSError, KeyError, ValueError):
                self.runs.pop(row['id'], None)  # not reachable now; tried again at the next start
                continue
            if result is None:
                run['task'] = asyncio.create_task(self._follow(q, run))
                await self.changed()
            else:
                self.runs.pop(row['id'], None)
                await self._finished(run, result)

    async def stop(self, name):
        runs = [r for r in self.runs.values() if key_of(name) in ('all', 'everything', key_of(r['row']['name']))]
        if not runs:
            return 'No such task is running. Running: ' + (', '.join(r['row']['name'] for r in self.runs.values()) or 'nothing')
        for run in runs:
            if not run['generation']:
                raise HermesError(f'"{run["row"]["name"]}" has not started yet')
            await self.links[run['row']['host']].rpc('session.interrupt', session_id=run['row']['id'], execution_generation=run['generation'])
        return 'Asked to stop: ' + ', '.join(r['row']['name'] for r in runs)

    # ---- consent
    async def _prompted(self, run, kind, p):
        row = run['row']
        about = f'For the task {row["name"]}: ' if len(self.runs) > 1 else ''
        base = {'id': p['prompt_id'], 'generation': p['execution_generation'], 'row': row, 'run': run}
        if kind == 'approval' and 'once' in p.get('choices', []):
            command, reason = str(p.get('command') or ''), str(p.get('description') or 'a protected action')
            run['step'] = 'checking whether a command needs a question'
            may, does, found = await self.review(command, reason) if self.review and command else (False, '', [])
            base['does'] = does or 'run a protected command'
            if may:
                self.note('smart', base['does'], command, row)
                await self._respond({'kind': 'approval', **base}, 'once', f"approved automatically, running: {base['does']}")
                return
            note = f" Please note: {', and '.join(found[:2])}." if found else ''
            what = f'I would like to {does}.' if does else f'I need your permission for a command on the screen. It was stopped because of this: {reason}.'
            await self._question({'kind': 'approval', 'command': command, **base}, f'{about}{what}{note} Shall I go ahead?', command)
        elif kind == 'clarify':
            opts = [str(c) for c in p.get('choices') or []]
            await self._question({'kind': 'clarify', **base}, about + str(p.get('question') or 'I need an answer to continue.') + (' The options are: ' + ', '.join(opts) + '.' if opts else ''), None)

    async def _question(self, pending, text, detail):
        """Questions are asked one at a time, so that a yes can only mean the one he just heard."""
        pending = {**pending, 'key': uuid.uuid4().hex, 'heard': False, 'said': text, 'shown': time.time()}
        self.queue.append(pending)
        await self.show(t='ask', key=pending['key'], kind=pending['kind'], text=text, detail=detail, task=pending['row']['name'])
        await self.changed()
        if self.pending is pending:
            await self.ask(pending)

    async def _clear(self, p, why):
        if p not in self.queue:
            return
        first = self.pending is p
        self.queue.remove(p)
        await self.show(t='asked', key=p['key'], state=why)
        await self.changed()
        if first and self.pending:
            await self.ask(self.pending)

    async def answer(self, text):
        """The user said something while a question is open. True when it was dealt with here."""
        p = self.pending
        if not p:
            return False
        v = verdict(text)
        explicit = p['kind'] != 'clarify' and bool(EXPLICIT.search(text.lower()))
        if not p['heard']:
            if v is None and not explicit:
                return False
            # Not heard to the end. "Approved" still counts when it can only mean the one question he sees; a plain yes may belong to the conversation.
            if v is False and p['kind'] != 'clarify' or v and explicit and len(self.queue) == 1 and time.time() - p['shown'] > SHOWN:
                await self.decide(p['key'], v)
            else:
                await self.ask(p)
            return True
        if p['kind'] == 'clarify':
            await self._reply(p, text)
            return True
        if v is None:
            if explicit and not re.search(r"\b(?:not|don't|no|but|inte|men)\b", text.lower().replace('’', "'")):
                await self.ask(p)  # it sounds like a yes with something around it: ask once more instead of guessing
                return True
            return False
        await self.decide(p['key'], v)
        return True

    async def decide(self, key, yes):
        """Spoken for the question being asked, or a button on any card."""
        p = next((p for p in self.queue if p['key'] == key and p['kind'] != 'clarify'), None)
        if not p:
            return
        if p['kind'] == 'send':
            await self._clear(p, 'yes' if yes else 'no')
            if yes:
                await self._submit(p['row'], p['text'])
        else:
            await self._reply(p, 'once' if yes else 'deny')

    async def _reply(self, p, value):
        await self._clear(p, {'once': 'yes', 'deny': 'no'}.get(value, 'answered'))
        if p['kind'] == 'clarify':
            return await self._respond(p, value, 'answered')
        yes = value == 'once'
        p['run']['decided'].append((yes, p['does']))
        self.note('yes' if yes else 'no', p['does'], p.get('command'), p['row'])
        await self._respond(p, value, (f'approved by {USER}, running: ' if yes else f'DENIED by {USER}, was NOT run: ') + p['does'])

    async def _respond(self, p, value, step):
        run = p['run']
        method, field = ('clarify.respond', 'answer') if p['kind'] == 'clarify' else ('approval.respond', 'choice')
        try:
            await self.links[run['row']['host']].rpc(method, session_id=run['row']['id'], execution_generation=p['generation'], prompt_id=p['id'], **{field: value})
        except HermesError as e:
            if not step.startswith('approved automatically'):
                raise
            step = f'an automatic approval did not arrive: {e}'  # answered elsewhere or too late; the task itself goes on
        run['step'] = step
        await self.changed()

    def note(self, by, does, command, row):
        """Every decision can be looked up afterwards."""
        with open(os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a') as f:
            f.write(json.dumps({'at': datetime.datetime.now().isoformat(timespec='seconds'), 'by': by, 'task': row['name'], 'does': does, 'command': command}, ensure_ascii=False) + '\n')

    async def close(self):
        """Leaving never stops the work: it continues in its session and can be opened again."""
        for run in list(self.runs.values()):
            if run.get('task'):
                run['task'].cancel()
        await asyncio.gather(*(l.close() for l in self.links.values()), return_exceptions=True)

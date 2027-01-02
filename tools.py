"""What Taos can use. Lookups are read-only; hands-on work goes through Hermes (work.py). `call` returns (text for the model, card for the screen)."""
import asyncio
import json
import os
import re
import ssl
import time
from pathlib import Path
from xml.etree import ElementTree

import truststore
from aiohttp import ClientTimeout, ThreadedResolver

import config
import gallery
import results
import screen
import search
import sound as speakers
import studio
from config import HERE, HOME, HOME_HOST, MATRIX, USER, WORKER_NAME
from hermes_link import NAMES, HermesError

TLS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # the home CA lives in the macOS keychain
class HomeResolver(ThreadedResolver):
    """Names from the settings go straight to their address, because a VPN may take over DNS. TLS still checks the name."""

    async def resolve(self, host, port=0, family=0):
        return await super().resolve(config.RESOLVE.get(host, host), port, family)


def _tool(name, description, **props):
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {
        'type': 'object', 'properties': {k: {'type': 'string', 'description': v} for k, v in props.items()}, 'required': list(props), 'additionalProperties': False}}}


WHERE = f'The machine that does the work, "{HERE}" or "{HOME}". The one {USER} names. {HERE} for its own files and for ssh names that only work from there. Otherwise empty' if HOME_HOST else 'Leave empty'
SCHEMA = [
    _tool('home_status', 'Live status of the home machines, scheduled jobs and open alerts.'),
    _tool('news', 'Current world news and AI news headlines.'),
    _tool('web_search', 'Search the web. Use for current facts, products, documentation and anything you are not sure about.', query='Search words, in English unless the topic is Swedish or Danish. They leave the house: no private names, addresses, machine names or secrets, unless he asks for exactly that'),
    _tool('recall_memory', f'Search all earlier conversations with {USER} and the long-term memory: plans, projects, decisions, machines, preferences. Use whenever he refers to something from before.', query='Several distinctive words, also synonyms'),
    _tool('save_memory', 'Remember something for good. Use when he asks you to remember or write something down, or when a plan is agreed.', note='The fact, plan or preference in full, self-contained sentences, with every condition he gave'),
    _tool('open_link', 'Open a web page in his browser. Use when he wants to see or read a page you found or recommended.', link='The number of a link from the latest results, or its exact address'),
    _tool('ask_hermes', 'Have Hermes do hands-on work: commands, files, repositories, services, machines. Several tasks run side by side. The result is announced later. Not for volume or loudspeakers: use sound.', task=f'A new name of two to four words for an independent job, or the exact name of an earlier or running task to follow up, add to or correct it, or "open" for the session {USER} opened', instruction=f'What {USER} asked for, complete and self-contained, in English', where=WHERE),
    _tool('sound', f'The loudspeakers of {HERE} and your own voice, at once. Use when {USER} cannot hear you, or wants another volume or loudspeaker.', action='"status", "volume", "output" to change the loudspeaker, or "repair" when other sounds work but your voice is silent', value='For volume a number from 0 to 100, for output the name of the loudspeaker, otherwise empty'),
    _tool('list_sessions', f'List the recent Hermes sessions on {" and ".join([*([HOME] if HOME_HOST else []), HERE])}{", including the Matrix chat" if MATRIX else ""}.'),
    _tool('open_session', 'Open a session to continue it. Following ask_hermes calls go there.', session='The number from list_sessions, or "matrix" for his Matrix chat, or "voice" for your own session'),
    _tool('task_status', 'What is running right now: Hermes tasks, background jobs and drawings, with their latest step. Use for any question about progress.'),
    _tool('stop_hermes', 'Stop a Hermes task.', task='The name of the task, or "all"'),
    _tool('start_background_job', 'Hand a longer analysis, plan, comparison or text to a second AI that thinks carefully. It has no tools and sees only your instructions. The result is announced later.', title='Two to five words', instructions='Complete, self-contained instructions with all needed facts'),
    _tool('save_result', 'Put the complete text of a finished background job in a folder of his as a file. Use when he wants to have, keep or save such a text. Never write the text out yourself. Any other long text that should become a file: start_background_job first.', title='The title of the job, or "last"', place='One of: ' + ', '.join(results.PLACES)),
    _tool('draw', 'Draw on the screen: charts, network diagrams, sketches, web layouts, visualisations, demos, game prototypes. Look up missing facts first. It appears after a moment and is saved.', kind='One of: ' + ', '.join(studio.KINDS), title='Two to five words', request='What it should show, with every fact and number it needs'),
    _tool('make_picture', 'Generate a photo-like or painted picture. Not for diagrams or text.', title='Two to five words', prompt='Detailed description in English'),
    _tool('change_drawing', 'Change the drawing or picture that is on the screen. The old version is kept.', change='What to change'),
    _tool('capture', f'Take a screenshot of a program, a whole screen or a web page, or a camera photo, on {HERE}. It is looked at, shown and saved. Only when {USER} asks for it. Never use ask_hermes for this.', what=f'The name of the program, such as "OpenSCAD", with a word from the window title if several are open; "front window"; "screen", "screen 2"; a web address for a public page (for a page {USER} is logged in to, the name of his browser and a word from the title); "camera" or a part of the camera name', title='Two to five words'),
    _tool('edit_capture', 'Cut out a part of the screenshot or photo on the screen, or cover private things in it with solid boxes. The old version is kept. Anything that will be published must first be covered: customers, names and numbers of people, machines, addresses, paths.', action='"crop" or "cover"', what='For crop the one part to keep, such as "the yellow card". For cover "everything private", or the exact texts or things, separated by commas'),
    _tool('find_drawings', 'Search everything drawn, generated or captured earlier, also archived work, and show the gallery.', words='Search words, or "all"'),
    _tool('show_drawing', 'Show a saved item on the screen.', id='The id from find_drawings'),
    _tool('close_board', 'Remove the drawing or gallery from the screen.'),
]
MISSING = {name for on, names in (
    (config.DASHBOARD, ('home_status',)), (config.DASHBOARD or config.FEEDS, ('news',)), (config.SEARCH, ('web_search',)), (config.IMAGE, ('make_picture',)),
    (config.HERMES, ('ask_hermes', 'list_sessions', 'open_session', 'stop_hermes')), (Path(studio.CHROME).exists(), ('draw', 'change_drawing'))) if not on for name in names}
SCHEMA = [t for t in SCHEMA if t['function']['name'] not in MISSING]  # what is not set up is not offered
FILLERS = {
    'home_status': 'Let me look at the house.', 'news': 'Let me see what the world is up to.', 'web_search': 'One moment, I will look that up.',
    'ask_hermes': 'Right away.', 'sound': 'One moment.', 'list_sessions': 'Let me look at your sessions.', 'open_session': 'Opening it now.', 'stop_hermes': 'Stopping it.', 'open_link': 'Opening it.', 'task_status': 'Let me check.',
    'draw': 'Let me sketch that.', 'make_picture': 'Let me paint that.', 'change_drawing': 'Changing it.', 'capture': 'One moment.', 'edit_capture': 'One moment.', 'find_drawings': 'Let me look through the gallery.', 'show_drawing': 'Here it is.', 'close_board': 'Of course.',
    'recall_memory': 'Let me think back.', 'save_memory': 'Let me write that down.', 'save_result': 'Saving it.', 'start_background_job': 'I will put some proper thought into that.'}


async def home_status(s):
    async with s.app['http'].get(config.DASHBOARD, ssl=TLS, timeout=ClientTimeout(total=12)) as r:
        r.raise_for_status()
        d = await r.json()
    out = {
        'updated': d.get('updated'),
        'machines': [{k: m.get(k) for k in ('name', 'role', 'state')} for m in d.get('machines', [])],
        'disk': d.get('disk'),
        'jobs': {k: (d.get('hermes') or {}).get(k) for k in ('job_count', 'failed_jobs')},
        'attention': [{k: p.get(k) for k in ('level', 'title', 'detail')} for p in d.get('priorities', [])]}
    card = {'title': 'Home', 'rows': [[m['name'], m['state']] for m in out['machines']] + [[p['level'], p['title']] for p in out['attention']]}
    return json.dumps(out, ensure_ascii=False)[:6000], card


async def feeds(s):
    """Headlines from plain RSS, for homes without a dashboard."""
    out = {}
    for name, url in list(config.FEEDS.items())[:4]:
        async with s.app['http'].get(url, ssl=TLS, timeout=ClientTimeout(total=12)) as r:
            r.raise_for_status()
            text = await r.text()
        if '<!DOCTYPE' in text or '<!ENTITY' in text:  # never expand entities from outside
            continue
        out[name] = {'items': [{'title': i.findtext('title'), 'url': i.findtext('link')} for i in ElementTree.fromstring(text.encode()).iter('item')]}
    return out


async def news(s):
    if config.DASHBOARD:
        async with s.app['http'].get(config.DASHBOARD, ssl=TLS, timeout=ClientTimeout(total=12)) as r:
            r.raise_for_status()
            d = (await r.json()).get('news') or {}
    else:
        d = await feeds(s)
    s.links, out, rows = [], {}, []
    for k, v in d.items():
        for i in ((v.get('items') or [])[:6] if isinstance(v, dict) else []):
            i = i if isinstance(i, dict) else {'title': i}
            title, n = str(i.get('title'))[:200], s.add_link(i.get('url') or i.get('link'))
            out.setdefault(k, []).append({'title': title, 'link': n})
            if len(out[k]) <= 4:
                rows.append([k, title, n])
    return json.dumps(out, ensure_ascii=False), {'title': 'News', 'rows': rows}


async def web_search(s, query):
    service, hits = await search.find(s.app['http'], TLS, config.SEARCH, query[:300])
    s.links = []
    out = [{'link': s.add_link(h['url']), 'title': h['title'], 'text': h['text'], 'site': h['url'].split('/')[2], 'date': h['date']} for h in hits]
    return json.dumps(out or 'no results', ensure_ascii=False), {'title': f'{query[:60]}  ({service})', 'rows': [[h['site'], h['title'], h['link']] for h in out]}


async def recall_memory(s, query):
    async def bank(url, most):
        async with s.app['http'].post(url + '/recall', json={'query': query[:500], 'max_tokens': 1500}, timeout=ClientTimeout(total=8)) as r:
            r.raise_for_status()
            return [str(h.get('text'))[:400] for h in (await r.json()).get('results', [])[:most]]

    async def long_term():
        banks = [(config.MEMORY, 8)] * bool(config.MEMORY) + [(u, 5) for u in config.MEMORY_ALSO]
        found = await asyncio.gather(*(bank(*b) for b in banks), return_exceptions=True)
        if banks and all(isinstance(f, Exception) for f in found):
            raise found[0]
        return list(dict.fromkeys(t for f in found if not isinstance(f, Exception) for t in f))
    talks, facts = await asyncio.gather(asyncio.to_thread(s.memory.search, query), long_term(), return_exceptions=True)
    out = {'earlier_conversations': 'unavailable' if isinstance(talks, Exception) else talks or 'nothing found',
           'long_term_memory': 'unavailable' if isinstance(facts, Exception) else facts or 'nothing found'}
    rows = [[t['when'], next((x for x in t['said'] if x.startswith(USER)), t['said'][0])[:140]] for t in talks[:4]] if isinstance(talks, list) else []
    return json.dumps(out, ensure_ascii=False)[:9000], {'title': 'Memory', 'rows': rows + ([['', t[:140]] for t in facts[:3]] if isinstance(facts, list) else [])}


async def save_memory(s, note):
    m, note = s.memory, note.strip()[:1500]
    m.notes[:] = [*m.notes[-19:], f'{time.strftime("%Y-%m-%d")}: {note}']
    m.save()
    if not config.MEMORY:
        return 'Saved in your own notes.', {'title': 'Remembered', 'rows': [['', note[:300]]]}
    try:
        await m.retain(s.app['http'], f'{USER} asked Taos to remember: {note}', f'taos-voice-note-{int(time.time())}', 'said by voice')
    except Exception as e:
        return f'Saved in your own notes. The shared long-term memory could not be reached ({type(e).__name__}).', None
    return 'Saved in your own notes and in the shared long-term memory.', {'title': 'Remembered', 'rows': [['', note[:300]]]}


async def open_link(s, link):
    url = await s.open_link(link)
    return f'Opened in his browser: {url}', None


async def ask_hermes(s, task, instruction, where):
    return await s.work.request(task, instruction.strip()[:8000], s.tainted, where), None


async def sound(s, action, value):
    action = action.strip().lower()
    if action == 'repair':
        await s.send(t='rewire')
        return 'Your sound path is being rebuilt, which takes a few seconds. Ask him whether he hears you now.', None
    devices = await asyncio.to_thread(speakers.status)
    now, done = next((d for d in devices if d['in_use']), None), True
    if action == 'output':
        device = speakers.pick(devices, value)
        if not device:
            return 'Error: unclear which one is meant. There are: ' + ', '.join(d['name'] for d in devices), None
        done = await asyncio.to_thread(speakers.use, device)
    elif action == 'volume':
        number = re.search(r'\d+', value)
        if not number or not now:
            return 'Error: a number from 0 to 100 is needed.', None
        done = await asyncio.to_thread(speakers.volume, now, int(number[0]))
    elif action != 'status':
        return 'Error: action must be status, volume, output or repair.', None
    await asyncio.sleep(0.2)
    after = [{k: v for k, v in d.items() if k != 'id'} for d in await asyncio.to_thread(speakers.status)]
    rows = [[d['name'] + (' (in use)' if d['in_use'] else ''), 'muted' if d['muted'] else 'fixed' if d['volume'] is None else f"{d['volume']} %"] for d in after]
    return ('' if done else 'Error: the loudspeaker refused. ') + 'Measured now: ' + json.dumps(after, ensure_ascii=False), {'title': 'Sound', 'rows': rows}


async def task_status(s):
    tasks = s.work.status()
    own = [{'name': k, 'state': 'working', 'minutes': round((time.time() - t) / 60, 1)} for k, t in s.own.items()]
    return json.dumps({'hermes_tasks': tasks, 'background_and_drawings': own, 'questions_waiting_for_him': [p['said'][:200] for p in s.work.queue]} if tasks or own else 'Nothing is running.', ensure_ascii=False), None


async def list_sessions(s):
    rows, bad = await s.work.sessions()
    now = time.time()
    out = [{'number': i, 'title': r['title'], 'machine': NAMES[r['host']], 'kind': 'Matrix chat' if r['source'] == 'matrix' else 'Hermes', 'busy': r['running'],
            'hours_ago': round((now - r['at']) / 3600, 1)} for i, r in enumerate(rows, 1)]
    card = {'title': 'Sessions', 'rows': [[f"{o['number']}  {o['machine']}", ('Matrix: ' if o['kind'] == 'Matrix chat' else '') + o['title']] for o in out]}
    return json.dumps({'sessions': out, 'unreachable': bad, 'hint': 'Mention at most the three or four newest; the list is on his screen.'}, ensure_ascii=False), card


async def open_session(s, session):
    r = await s.work.open(session)
    note = '' if r['asks'] else f' This session runs commands without asking, so {USER} confirms each task first.'
    return f'Open: "{r["title"]}" on {NAMES[r["host"]]}, model {r.get("model")}.{note} Last reply there (data): {r.get("last_reply") or "none"}', None


async def stop_hermes(s, task):
    return await s.work.stop(task), None


async def start_background_job(s, title, instructions):
    s.start_job(title[:60], lambda: background(s.app, instructions[:20000]))
    return 'Started. You will be told when it is finished. Do not guess the result.', None


async def save_result(s, title, place):
    place = place.strip().lower()
    if place not in results.PLACES:
        return 'Error: place must be one of ' + ', '.join(results.PLACES), None
    try:
        path = await asyncio.to_thread(results.copy, title, place)
    except OSError as e:
        return f'Error: NOT saved: {e.strerror or e}', None
    if not path:
        return 'Error: NOT saved: there is no finished result with that title.', None
    s.unsaved = None
    return f'Saved in full as "{path.name}" in the {place} folder on {HERE}.', None


async def draw(s, kind, title, request):
    kind = kind.strip().lower()
    if kind not in studio.KINDS:
        return 'Error: kind must be one of ' + ', '.join(studio.KINDS), None
    context = s.context()
    s.start_drawing(title[:60], lambda: studio.draw(lambda m: write(s.app, m, 14000, False), s.app['url'], kind, title, request[:8000], context))
    return 'Started. It appears on the screen when it is ready, usually within a minute or two. It is NOT drawn yet: say only that you are working on it.', None


async def make_picture(s, title, prompt):
    s.start_drawing(title[:60], lambda: studio.picture(title, prompt[:2000]))
    return 'Started. It is NOT ready yet; it appears on the screen in about half a minute.', None


async def change_drawing(s, change):
    if not s.shown:
        return 'Error: nothing is on the screen. Find it with find_drawings and show it first.', None
    old = gallery.get(s.shown)
    if old['file'] == 'index.html':
        make = lambda: studio.draw(lambda m: write(s.app, m, 14000, False), s.app['url'], old['kind'], old['title'], change[:4000], source=old)
    else:
        make = lambda: studio.picture(old['title'], change[:2000], source=old)
    s.start_drawing(old['title'], make)
    return 'Started. The change is NOT ready: the screen still shows the old version, and the new one replaces it within a couple of minutes. Say only that you are working on it.', None


async def capture(s, what, title):
    item = await studio.capture(what, title)
    text = await describe(s, item, item['description'])
    s.remember(item)
    await s.board(item)
    return 'Saved and on the screen. ' + text, None


async def describe(s, item, about):
    file = gallery.path_of(item['id'], item['file'])
    seen = await look(s.app, await asyncio.to_thread(screen.data_url, screen.Image.open(file)), 'Describe what is in this picture in at most five factual sentences. Quote important readable text. Name every person, number, address, path or customer that can be read.')
    item['description'], item['about'] = f'{about}. {seen}'[:1500], about
    gallery.save(item)
    return f'File on {HERE}, for ask_hermes when it is to be used somewhere, never to be read out: {file}\nWhat the picture shows (data): {seen}'


async def edit_capture(s, action, what):
    action = action.strip().lower()
    if action not in ('crop', 'cover'):
        return 'Error: action must be crop or cover.', None
    if len(what) > 2000:
        return 'Error: too much at once, nothing was covered. Name fewer things, or say "everything private".', None
    if not s.shown:
        return 'Error: nothing is on the screen. Take a screenshot, or show a saved one first.', None
    old = gallery.get(s.shown)
    see, about = (lambda image, question: look(s.app, image, question, 1500, whole=True)), old.get('about') or old['title']
    if action == 'crop':
        item, _ = await studio.edit(old, action, what, see)
        text = await describe(s, item, about)
        s.remember(item)
        await s.board(item)
        return 'Cut out, saved and on the screen. ' + text, None

    async def make():
        item, missing = await studio.edit(old, action, what, see)
        text = await describe(s, item, about)
        return {**item, 'note': 'Covered and checked by a machine, which can miss things: ask him to look at it before it is published. ' + (f'NOT found, so tell him: {", ".join(missing)}. ' if missing else '') + text}
    s.start_drawing(f'Cover {old["title"]}'[:60], make)
    return 'Started. It takes up to two minutes, and the screen still shows the picture WITHOUT anything covered. Say only that you are working on it.', None


async def find_drawings(s, words):
    found = await asyncio.to_thread(gallery.find, '' if words.strip().lower() in ('all', '') else words)
    await s.send(t='gallery', items=[s.public(m) for m in found])
    return json.dumps([{'id': m['id'], 'title': m['title'], 'kind': m['kind'], 'made': m['created'][:16], 'about': m['description'][:160], 'archived': bool(m.get('archived'))} for m in found[:12]] or 'nothing found', ensure_ascii=False), None


async def show_drawing(s, id):
    item = gallery.get(id.strip())
    await s.board(item)
    return f'On the screen: "{item["title"]}", made {item["created"][:16]}. It shows: {item["description"][:800]}', None


async def close_board(s):
    s.shown = None
    await s.send(t='close_board')
    return 'Closed. It is still saved.', None


async def look(app, image, question, limit=400, whole=False):
    """The model of the conversation can see. `whole`: an answer that was cut off is an error."""
    body = config.body(config.LLM_PLACE, config.LLM_EXTRA, False, limit, model=config.MODEL, messages=[{'role': 'user', 'content': [
        {'type': 'text', 'text': question}, {'type': 'image_url', 'image_url': {'url': image}}]}])
    async with app['http'].post(config.LLM + '/chat/completions', json=body, headers={'Authorization': 'Bearer ' + app['key']}, timeout=ClientTimeout(total=90)) as r:
        r.raise_for_status()
        choice = (await r.json())['choices'][0]
    if whole and choice.get('finish_reason') == 'length':
        raise studio.StudioError('there is too much in this picture to check it completely. Crop it first, or take a smaller part')
    return (choice['message'].get('content') or '').strip()


JOB_TOKENS = 32000  # thinking counts too: with 6000 a long text was cut off, or never begun


async def background(app, prompt):
    return await write(app, [{'role': 'system', 'content': 'Work carefully and answer in clear English. State what is uncertain. Give the conclusion first.'}, {'role': 'user', 'content': prompt}], JOB_TOKENS, True)


async def write(app, messages, limit, think, temperature=None):
    """The second Mac first, so that the conversation keeps this Mac to itself. Otherwise the model of the conversation,
    but not if that is a cloud service and the second Mac is not: what was meant to stay at home does not leave because a machine is off."""
    routes = [(WORKER_NAME, config.WORKER_URL, config.WORKER_MODEL, config.key_from(config.WORKER_KEY), config.WORKER_PLACE, config.WORKER_EXTRA)] if config.WORKER_URL else []
    if not routes or config.LLM_PLACE != 'cloud' or config.WORKER_PLACE == 'cloud':
        routes.append((config.where(config.LLM_PLACE, config.LLM, HERE), config.LLM, config.MODEL, app['key'], config.LLM_PLACE, config.LLM_EXTRA))
    if len(routes) > 1 and config.LLM_PLACE == 'here' and config.spare_worker():
        routes.reverse()
    error = None
    for where, url, model, key, place, extra in routes:
        body = config.body(place, extra, think, limit, model=model, messages=messages, temperature=temperature)
        try:
            async with app['http'].post(url + '/chat/completions', json=body, headers={'Authorization': 'Bearer ' + key}, timeout=ClientTimeout(total=1800, sock_connect=3)) as r:
                r.raise_for_status()
                choice = (await r.json())['choices'][0]
            text, cut = choice['message'].get('content') or '', choice.get('finish_reason') == 'length'
            if text.strip():
                if cut and think:  # first, because only the beginning is read to the model of the conversation
                    text = '(INCOMPLETE: the text reached the length limit and stops before its end.)\n\n' + text
                return text.strip(), where
            error = RuntimeError('the length limit was reached before the answer began' if cut else 'empty answer')
        except asyncio.CancelledError:
            raise
        except Exception as e:
            error = e
    raise error


async def call(session, name, arguments):
    known = {t['function']['name']: t['function']['parameters']['required'] for t in SCHEMA}
    try:
        args = json.loads(arguments or '{}')
        if name not in known or not isinstance(args, dict) or set(args) != set(known[name]) or not all(isinstance(v, str) for v in args.values()):
            return 'Error: unknown tool or wrong arguments.', None
        if name in ('web_search', 'news', 'recall_memory'):
            session.tainted = True  # text from elsewhere is now in play: later work needs his yes
        return await globals()[name](session, **args)
    except HermesError as e:
        return f'Error: {e}. Nothing more is known; do not retry on your own.', {'title': 'Hermes', 'rows': [['', str(e)]]}
    except studio.StudioError as e:
        return f'Error: {e}.', None
    except KeyError:
        return 'Error: no such item.', None
    except asyncio.CancelledError:
        raise
    except Exception as e:
        return f'Error: {name} is unavailable right now ({type(e).__name__}).', {'title': name, 'rows': [['error', type(e).__name__]]}

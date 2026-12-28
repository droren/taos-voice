import asyncio, json
import pytest
import memory, server, tools


def test_name():
    for t in ('Taos.', 'Hey Tows', 'What do you think, Taos?', 'Okay tile, stop.', 'Tell us, how are the servers doing?', 'Good evening Taos. Are you there?'):
        assert server.addressed(t), t
    for t in ('Can you tell us about it?', 'The towels are in the bathroom.', 'How are the servers doing?', 'I painted the towers.'):
        assert not server.addressed(t), t


def test_stop():
    for t in ('Stop.', 'Okay Tows, stop.', 'Taos, be quiet please.', 'Thank you, Taos, that will be all.', 'Never mind.', 'Wait, stop there.'):
        assert server.is_stop(t), t
    for t in ('Stop the music at ten.', 'Why did the server stop?', 'Taos.'):
        assert not server.is_stop(t), t


def test_split():
    assert server.split_ready('Hello there. How are you', True) == (['Hello there.'], 'How are you')
    assert server.split_ready('It is 3.5 percent', True) == ([], 'It is 3.5 percent')
    assert server.split_ready('I had a look at all of the servers, and they', True)[0] == ['I had a look at all of the servers,']
    assert server.split_ready('I had a look at all of the servers, and they', False)[0] == []
    assert server.split_ready('Ask Mr. Smith now', True) == ([], 'Ask Mr. Smith now')


def test_speakable():
    assert server.speakable('**Bold** and [docs](https://x.y) `a`\n- item 🙂') == 'Bold and docs a item'
    assert 'http' not in server.speakable('See https://example.com/a?b=c now')


def bare(tmp_path, turn, said, heard, history):
    s = server.Session.__new__(server.Session)
    s.memory = memory.Memory(tmp_path, '')
    s.history = s.memory.history
    s.history += history
    s.log, s.turn, s.said, s.heard, s.steps = tmp_path / '2026-01-01.jsonl', turn, said, heard, []
    return s


def test_interrupted_answer_keeps_only_what_was_heard(tmp_path):
    s = bare(tmp_path, 5, ['One.', 'Two.', 'Three.'], 0, [{'role': 'user', 'content': 'q'}])
    s.close_turn(1, 4)
    assert s.history[-1]['content'] == 'One. [interrupted by Sam]'
    s = bare(tmp_path / 'none', 5, ['One.'], -1, [{'role': 'user', 'content': 'q'}]) if (tmp_path / 'none').mkdir() is None else None
    s.close_turn(1, 4)
    assert len(s.history) == 1  # nothing heard: nothing was said


def test_unfinished_tool_call_is_dropped(tmp_path):
    s = bare(tmp_path, 2, [], -1, [{'role': 'user', 'content': 'q'}, {'role': 'assistant', 'content': None, 'tool_calls': [{}]}])
    s.close_turn(1, 1)
    assert not any(m.get('tool_calls') for m in s.history)


def test_each_sentence_is_kept_once_around_a_lookup(tmp_path):
    call = {'role': 'assistant', 'content': 'x', 'tool_calls': [{}]}
    for turn, heard, first, last in ((1, 9, 'Let me look.', 'Found it. Good.'), (2, 1, 'Let me look.', 'Found it. [interrupted by Sam]'), (2, 0, 'Let me look.', None)):
        d = tmp_path / f'{turn}{heard}'
        d.mkdir()
        m = dict(call)
        s = bare(d, turn, ['Let me look.', 'Found it.', 'Good.'], heard, [{'role': 'user', 'content': 'q'}, m, {'role': 'tool', 'content': 'r'}])
        s.steps = [(m, 0, 1)]
        s.close_turn(1, 1)
        assert m['content'] == first
        assert (s.history[-1]['content'] if s.history[-1]['role'] == 'assistant' else None) == last
        assert memory.Memory(d, '').history == s.history  # survives a restart


def fill(tmp_path, n):
    m = memory.Memory(tmp_path, 'http://memory')
    for i in range(n):
        m.history += [{'role': 'user', 'content': f'q{i}', '_at': '2026-01-01T10:00'}, {'role': 'assistant', 'content': None, 'tool_calls': [{}]}, {'role': 'tool', 'content': 'r'}, {'role': 'assistant', 'content': f'a{i}'}]
    return m


def test_old_talk_becomes_a_summary_and_a_failure_loses_nothing(tmp_path):
    m = fill(tmp_path, 30)
    before = list(m.history)

    async def fails(*a):
        raise OSError('down')

    async def writes(messages, limit, think):
        seen.append(messages[1]['content'])
        m.history.append({'role': 'user', 'content': 'said meanwhile'})
        return 'Open plans: publish the app.', 'here'
    with pytest.raises(OSError):
        asyncio.run(m.compact(fails, lambda: False))
    assert m.history == before
    seen = []
    assert asyncio.run(m.compact(writes, lambda: False))
    assert m.history[0]['role'] == 'user' and len(m.history) <= 30 and m.history[-1]['content'] == 'said meanwhile'
    assert 'q0' in seen[0] and m.history[0]['content'] not in seen[0].split() and 'publish the app' in m.background()
    assert memory.Memory(tmp_path, '').summary == m.summary


def test_summary_waits_until_the_turn_is_over(tmp_path):
    m, busy = fill(tmp_path, 30), [True]

    async def writes(*a):
        return 'A summary that is long enough.', 'here'

    async def go():
        t = asyncio.create_task(m.compact(writes, lambda: busy[0]))
        await asyncio.sleep(0.05)
        assert len(m.history) == 120
        busy[0] = False
        await t
        assert len(m.history) < 40
    asyncio.run(go())


def talk(tmp_path, day, *rows):
    (tmp_path / f'{day}.jsonl').write_text('\n'.join(json.dumps({'at': f'{day}T11:{i:02d}:00', 'who': w, 'text': t}) for i, (w, t) in enumerate(rows)) + '\n')


def test_earlier_conversations_are_found_by_other_word_forms(tmp_path):
    talk(tmp_path, '2026-01-02', ('user', 'We should publish it on GitHub.'), ('taos', 'Good idea, sir.'), ('user', 'Record only this application.'))
    talk(tmp_path, '2026-01-03', *[('user', f'Weather number {i}') for i in range(9)])
    m = memory.Memory(tmp_path, '')
    hit = m.search('the plan about publishing the app on github')
    assert hit[0]['when'].startswith('2026-01-02') and any('only this application' in x for x in hit[0]['said'])
    assert not any('Weather' in x for x in hit[0]['said'])
    with open(tmp_path / '2026-01-03.jsonl', 'a') as f:
        f.write(json.dumps({'at': '2026-01-03T12:00:00', 'who': 'user', 'text': 'The laser needs a new lens.'}) + '\n')
    assert m.search('laser lenses') and m.search('what was that') == [] and m.search('"; drop') is not None
    assert not memory.Memory(tmp_path, '').search('laser', fresh=10 ** 10)


def test_digest_goes_out_once_and_is_retried(tmp_path):
    talk(tmp_path, '2026-01-02', ('user', 'one'), ('taos', 'two'), ('user', 'three'))
    m, sent, fail = memory.Memory(tmp_path, 'http://memory'), [], [True]
    good = '- On 2026-01-02 Sam decided to publish.'
    answers = iter([good, '<tool_call>\n<function=x>', '{"entries": []}', good])  # junk never reaches the shared memory

    async def writes(*a):
        return next(answers), 'here'

    async def retain(http, text, *a):
        if fail[0]:
            raise OSError
        sent.append(text)
    m.retain = retain
    with pytest.raises(OSError):
        asyncio.run(m.digest(writes, None))
    fail[0] = False
    assert asyncio.run(m.digest(writes, None)) and not asyncio.run(m.digest(writes, None))
    assert sent == [good] and memory.Memory(tmp_path, '').digested == ['2026-01-02', 3]


def test_what_was_said_before_a_crash_is_taken_over(tmp_path):
    talk(tmp_path, '2026-01-02', ('user', 'one'), ('taos', 'two'))
    m = memory.Memory(tmp_path, '')
    assert [x['content'] for x in m.history] == ['one', 'two']
    m.save()
    assert len(memory.Memory(tmp_path, '').history) == 2
    with open(tmp_path / '2026-01-02.jsonl', 'a') as f:
        f.write(json.dumps({'at': '2026-01-02T12:00:00', 'who': 'user', 'text': 'three'}) + '\n')
    assert [x['content'] for x in memory.Memory(tmp_path, '').history] == ['one', 'two', 'three']


def test_digest_format():
    assert memory.facts_in('NOTHING.') == [] and memory.facts_in('Sure! Here:\n- On 2026-01-02 Sam decided to publish.') is None


def test_unreadable_conversation_is_set_aside(tmp_path):
    (tmp_path / 'conversation.json').write_text('{broken')
    assert memory.Memory(tmp_path, '').history == [] and (tmp_path / 'conversation.broken').exists()


def test_tools_reject_bad_calls():
    for name, args in (('call', '{}'), ('background', '{"app":"x","prompt":"y"}'), ('web_search', '{}'), ('web_search', '{"query":1}'), ('news', 'not json'), ('news', '{"x":"y"}')):
        text, _ = asyncio.run(tools.call(None, name, args))
        assert text.startswith('Error'), (name, text)


def test_verdict_is_strict():
    from work import verdict
    for t in ('Yes.', 'Yes, go ahead.', 'Yeah, do it please.', 'Approved.', 'Okay, yes.', 'Go ahead, sir.' if False else 'Go ahead.', 'Sure.'):
        assert verdict(t) is True, t
    for t in ('No.', "No, don't do it.", 'Cancel that.', 'Never mind.', 'Don’t.', 'Stop.'):
        assert verdict(t) is False, t
    for t in ('Yes, but only on the Pi.', 'What does it do?', 'Okay.', 'Yesterday I did it.', 'Yes, delete everything else too.', "Yes. No, wait.", 'He said yes.', 'Shall I go ahead?'):
        assert verdict(t) is None, t


class FakeLink:
    def __init__(self, asks=True, provider='omlx-worker'):
        self.watchers, self.sent, self.info, self.resumed = {}, [], {'approval_mode': 'manual' if asks else 'off', 'provider': provider, 'model': 'm'}, None

    async def rpc(self, method, **p):
        self.sent.append((method, p))
        if method == 'session.create':
            return {'session_id': f's{sum(m == "session.create" for m, _ in self.sent)}'}
        if method == 'session.resume':
            return self.resumed or {'info': self.info}
        return {'admission_id': 'a' + p['session_id'][1:]} if method == 'prompt.submit' else {}

    def count(self, method):
        return sum(m == method for m, _ in self.sent)


def make_work(asks=True, provider='omlx-worker'):
    import tempfile
    from pathlib import Path

    import work
    work.RECHECK = (0, 0)
    link, log = FakeLink(asks, provider), []

    async def note(*a, **k):
        log.append((a, k))
    w = work.Work(None, Path(tempfile.mkdtemp()), note, note, note)
    w.links = {'home': link}
    return w, link, log


def event(kind, admission='a1', **payload):
    return {'type': kind, 'admission_id': admission, 'execution_generation': 3, 'payload': payload}


APPROVAL = dict(prompt_id='p1', execution_generation=3, command='rm -rf /x', description='delete', choices=['once', 'deny', 'always'])


def run_approval(words, heard=True, admission='a1'):
    async def go():
        w, link, log = make_work()
        await w.request('clean', 'clean up', confirm=False)
        q = link.watchers['s1']
        q.put_nowait(event('approval.request', admission, **APPROVAL))
        await asyncio.sleep(0.01)
        if w.pending:
            w.pending['heard'] = heard
            for t in words:
                await w.answer(t)
        q.put_nowait(event('message.complete', text='done'))
        await asyncio.sleep(0.01)
        return [p for m, p in link.sent if m == 'approval.respond'], w, log
    return asyncio.run(go())


def test_approval_needs_his_clear_yes_and_is_for_once_only():
    sent, w, _ = run_approval(['Yes, go ahead.'])
    assert sent == [dict(session_id='s1', execution_generation=3, prompt_id='p1', choice='once')]
    assert not w.runs and w.pending is None
    assert run_approval(['No.'])[0][0]['choice'] == 'deny'
    assert run_approval(['Okay.', 'What does it delete?', 'Yes, but not the logs.'])[0] == []


def test_yes_before_the_question_was_heard_does_not_count():
    assert run_approval(['Yes.'], heard=False)[0] == []


def test_approval_from_someone_elses_turn_is_ignored():
    sent, w, _ = run_approval(['Yes.'], admission='other')
    assert sent == []


def test_session_that_never_asks_needs_a_yes_before_sending():
    async def go(word):
        w, link, _ = make_work(asks=False)
        assert 'NOT sent' in await w.request('logs', 'delete the logs', confirm=False)
        assert link.count('prompt.submit') == 0
        w.pending['heard'] = True
        await w.answer(word)
        for r in w.runs.values():
            r['task'].cancel()
        return link.count('prompt.submit')
    assert asyncio.run(go('Yes.')) == 1
    assert asyncio.run(go('No.')) == 0


def test_lost_connection_is_reported_as_unknown_and_not_resent():
    async def go():
        w, link, log = make_work()
        await w.request('x', 'x', confirm=False)
        link.watchers['s1'].put_nowait(None)
        await asyncio.sleep(0.05)
        return link, log
    link, log = asyncio.run(go())
    assert link.count('prompt.submit') == 1
    assert any('UNKNOWN' in str(a) for a, _ in log)


def test_open_question_is_answered_before_the_model_sees_it():
    async def go(words, pending):
        s, seen = server.Session.__new__(server.Session), []

        class W:
            async def answer(self, text):
                seen.append(('answer', text))
                return text == 'yes'
        s.work = W()
        s.work.pending = pending
        s.task, s.turn, s.awake_until = None, 0, 0

        async def guard(text, turn, previous):
            seen.append(('model', text, turn))

        async def send(**k):
            pass
        s.guard, s.send = guard, send
        await s.take(words)
        await asyncio.sleep(0)
        return seen
    assert asyncio.run(go('Taos yes', {'x': 1})) == [('answer', 'yes')]
    assert asyncio.run(go('hello', {'x': 1})) == [('answer', 'hello'), ('model', 'hello', 1)]
    assert asyncio.run(go('yes', None)) == [('model', 'yes', 1)]


def test_question_is_spoken_and_counts_as_heard_only_after_playback():
    async def go():
        s = server.Session.__new__(server.Session)
        s.by_name, s.awake_until, s.jobs, s.task, s.turn, s.playing = True, 0, set(), None, 1, False
        s.reset_ear()
        out = []

        class WS:
            closed = False
        s.ws = WS()

        async def say(text, turn):
            out.append((text, turn))

        async def send(**k):
            out.append(k['t'])
        s.say, s.send = say, send

        class W:
            pending = {'said': 'Shall I?', 'heard': False}
        s.work = W()
        await s.ask_aloud(W.pending)
        await asyncio.sleep(0.05)
        assert out == [('Shall I?', 2), 'end'] and not W.pending['heard']
        await s.command({'t': 'silent', 'turn': 1})
        assert not W.pending['heard']
        await s.command({'t': 'silent', 'turn': 2})
        assert W.pending['heard']
    asyncio.run(go())


def test_denied_command_is_reported_as_not_run():
    _, _, log = run_approval(['No.'])
    told = [a[1] for a, k in log if len(a) == 2 and isinstance(a[1], str)]
    assert told and told[-1].startswith('Sam DENIED: rm -rf /x. That command did NOT run.')


def approval(n):
    return event('approval.request', f'a{n}', **{**APPROVAL, 'prompt_id': f'p{n}', 'command': f'rm {n}'})


def test_tasks_run_side_by_side_and_each_yes_belongs_to_the_question_just_heard():
    async def go():
        w, link, log = make_work()
        await w.request('one', 'first', confirm=False)
        await w.request('two', 'second', confirm=False)
        assert len(w.runs) == 2 and link.count('session.create') == 2
        for n in (1, 2):
            link.watchers[f's{n}'].put_nowait(approval(n))
        await asyncio.sleep(0.01)
        assert [p['id'] for p in w.queue] == ['p1', 'p2'] and 'For the task one' in w.pending['said']
        w.pending['heard'] = True
        await w.answer('Yes.')
        assert w.pending['id'] == 'p2' and not w.pending['heard']
        await w.answer('Yes.')  # said before the second question was heard
        answers = [(p['session_id'], p['prompt_id'], p['choice']) for m, p in link.sent if m == 'approval.respond']
        assert answers == [('s1', 'p1', 'once')]
        w.pending['heard'] = True
        await w.answer('No.')
        answers = [(p['session_id'], p['prompt_id'], p['choice']) for m, p in link.sent if m == 'approval.respond']
        assert answers[1:] == [('s2', 'p2', 'deny')]
        link.watchers['s2'].put_nowait(event('message.complete', 'a2', text='two done'))
        await asyncio.sleep(0.01)
        assert [r['row']['name'] for r in w.runs.values()] == ['one']
        [r['task'].cancel() for r in w.runs.values()]
    asyncio.run(go())


def test_follow_up_uses_the_same_session_and_a_busy_task_is_refused():
    async def go():
        import pytest
        from hermes_link import HermesError
        w, link, _ = make_work()
        await w.request('Backup check', 'a', confirm=False)
        with pytest.raises(HermesError):
            await w.request('backup check', 'b', confirm=False)
        link.watchers['s1'].put_nowait(event('message.complete', text='done'))
        await asyncio.sleep(0.01)
        await w.request('backup check!', 'b', confirm=False)
        assert link.count('session.create') == 1 and link.count('prompt.submit') == 2
        [r['task'].cancel() for r in w.runs.values()]
    asyncio.run(go())


def test_cloud_session_needs_a_yes_first():
    async def go():
        w, link, _ = make_work(provider='openai-codex')
        await w.request('x', 'x', confirm=False)
        assert 'cloud model' in w.pending['said'] and link.count('prompt.submit') == 0
    asyncio.run(go())


def test_task_is_found_again_after_a_restart_and_never_sent_twice():
    async def go(running):
        w, link, log = make_work()
        await w.request('long', 'x', confirm=False)
        [r['task'].cancel() for r in w.runs.values()]
        import work

        async def note(*a, **k):
            log.append((a, k))
        w2 = work.Work(None, w.file.parent, note, note, note)
        w2.links = {'home': link}
        one = next(iter(w.tasks.values()))['input']
        link.resumed = {'info': link.info, 'execution_generation': 3, 'prompts': [], 'pending': [{'input_id': one, 'admission_id': 'a1'}] if running else [],
                        'messages': [{'role': 'user', 'text': 'x'}, {'role': 'assistant', 'text': 'all good'}]}
        await w2.restore()
        assert len(w2.runs) == (1 if running else 0)
        if running:
            link.watchers['s1'].put_nowait(event('message.complete', text='all good'))
            await asyncio.sleep(0.01)
        assert ('long', 'all good') in [a for a, _ in log]
        assert link.count('prompt.submit') == 1 and not next(iter(w2.tasks.values()))['input']
    asyncio.run(go(True))
    asyncio.run(go(False))


def test_tool_call_written_as_text_is_understood():
    t = 'Let me see.\n<tool_call>\n<function=web_search>\n<parameter=query>\ncats & dogs\n</parameter>\n</function>\n</tool_call>'
    assert server.RAW_CALL.search(t).start() == 12
    assert list(server.raw_calls(t)) == [('web_search', '{"query": "cats & dogs"}')]


def test_only_known_links_can_be_opened(monkeypatch):
    async def go():
        import pytest
        import studio
        opened = []

        class P:
            async def wait(self):
                return 0

        async def fake(*a, **k):
            opened.append(a)
            return P()
        monkeypatch.setattr(asyncio, 'create_subprocess_exec', fake)
        s = server.Session.__new__(server.Session)
        s.links = []
        assert s.add_link('https://example.com/a') == 1 and s.add_link('file:///etc/passwd') is None and s.add_link('javascript:x') is None
        for bad in ('https://evil.example/?q=secret', '2', '0', 'file:///etc/passwd'):
            with pytest.raises(studio.StudioError):
                await s.open_link(bad)
        assert await s.open_link('1') == 'https://example.com/a'
        assert opened == [('/usr/bin/open', 'https://example.com/a')]
    asyncio.run(go())


def test_gallery_archives_only_old_items_and_keeps_them_findable(tmp_path, monkeypatch):
    import datetime
    import os

    import gallery
    import pytest
    monkeypatch.setattr(gallery, 'ROOT', tmp_path / 'local')
    monkeypatch.setattr(gallery, 'MOUNT', tmp_path / 'nas')
    monkeypatch.setattr(gallery, 'OFFLOAD', tmp_path / 'nas/off')
    monkeypatch.setattr(gallery, 'ARCHIVE', tmp_path / 'nas/off/taos-gallery')
    (tmp_path / 'nas/off').mkdir(parents=True)
    m = gallery.new('diagram', 'Home network', 'All computers', file='index.html')
    f = gallery.folder(m['id'])
    (f / 'lib').mkdir()
    (f / 'lib/x.js').write_text('x')
    (f / 'index.html').write_text('<html>')
    (f / 'preview.png').write_text('png')
    gallery.save(m)
    later = datetime.datetime.now() + datetime.timedelta(days=15)
    assert gallery.archive(now=later) == ([], []) and (f / 'index.html').exists()  # NAS not mounted: nothing is touched
    monkeypatch.setattr(os.path, 'ismount', lambda p: True)
    assert gallery.archive()[0] == []  # too young
    copy = gallery.shutil.copyfile
    monkeypatch.setattr(gallery.shutil, 'copyfile', lambda a, b, **k: open(b, 'w').write('broken'))
    moved, errors = gallery.archive(now=later)
    assert errors and not moved and (f / 'index.html').exists()  # a bad copy never removes the original
    monkeypatch.setattr(gallery.shutil, 'copyfile', copy)
    moved, errors = gallery.archive(now=later)
    assert len(moved) == 1 and not errors
    assert sorted(p.name for p in f.iterdir()) == ['meta.json', 'preview.png']
    assert gallery.find('network')[0]['archived'] and gallery.path_of(m['id'], 'lib/x.js').read_text() == 'x'
    assert 'taos-gallery' in (tmp_path / 'nas/off/index.jsonl').read_text()
    assert gallery.archive(now=later) == ([], [])
    for bad in ('../meta.json', '/etc/passwd', '../../../local'):
        with pytest.raises(FileNotFoundError):
            gallery.path_of(m['id'], bad)
    with pytest.raises(KeyError):
        gallery.get('../../x')


def test_drawings_cannot_reach_the_internet():
    import studio
    for bad in ('<script src="https://cdn.x/y.js">', "<img src=//x.y/z>", '<style>@import "x"</style>', 'background:url(http://a.b/c)'):
        assert studio.OUTSIDE.search(bad), bad
    assert not studio.OUTSIDE.search('<svg xmlns="http://www.w3.org/2000/svg"><script src="lib/chart.js"></script>')
    assert "connect-src 'none'" in server.PAGE_CSP and server.PAGE_CSP.startswith('sandbox allow-scripts') and 'same-origin' not in server.PAGE_CSP


def test_tasks_move_here_when_the_home_machine_is_gone():
    async def go():
        import pytest
        from hermes_link import HermesError, Unreachable
        w, home, _ = make_work()
        await w.request('Backup check', 'a', confirm=False)
        home.watchers['s1'].put_nowait(event('message.complete', text='done'))
        await asyncio.sleep(0.01)
        away = w.links['offline'] = FakeLink(provider='omlx-local')
        rpc = home.rpc

        async def gone(method, **p):
            raise Unreachable('Studio cannot be reached')
        home.rpc = gone
        said = await w.request('Backup check', 'b', confirm=False)
        assert 'Studio cannot be reached' in said and away.count('prompt.submit') == 1 and home.count('prompt.submit') == 1
        row = next(iter(w.runs.values()))['row']
        assert row['name'] == 'Backup check on Laptop' and row['host'] == 'offline'
        await w.request('two', 'x', confirm=False)
        with pytest.raises(HermesError):
            await w.request('three', 'x', confirm=False)
        import json
        assert {t['host'] for t in json.loads(w.file.read_text())['tasks']} == {'home', 'offline'}
        [r['task'].cancel() for r in w.runs.values()]
        w.runs.clear()
        home.rpc, w.away_until = rpc, 0
        await w.request('Backup check', 'c', confirm=False)
        assert home.count('prompt.submit') == 2  # home again: the old session with its history
        [r['task'].cancel() for r in w.runs.values()]
    asyncio.run(go())


def test_a_refusal_from_the_home_machine_is_not_mistaken_for_being_away():
    async def go():
        import pytest
        from hermes_link import HermesError
        w, home, _ = make_work()
        w.links['offline'] = away = FakeLink()

        async def refuse(method, **p):
            raise HermesError('permission_denied')
        home.rpc = refuse
        with pytest.raises(HermesError):
            await w.request('x', 'x', confirm=False)
        assert away.sent == []
    asyncio.run(go())


def test_a_long_job_has_room_and_says_when_it_was_cut_off(monkeypatch):
    monkeypatch.setattr(tools.config, 'WORKER_URL', None)
    limits = []

    class Reply:
        def __init__(self, choice):
            self.choice = choice

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        async def json(self):
            return {'choices': [self.choice]}

    def run(why, text, work=lambda app: tools.background(app, 'x')):
        class Http:
            def post(self, url, json, **k):
                limits.append(json['max_tokens'])
                return Reply({'finish_reason': why, 'message': {'content': text}})
        return asyncio.run(work({'http': Http(), 'key': ''}))[0]
    assert run('stop', 'all') == 'all' and limits[0] >= 32000
    assert run('length', 'half').startswith('(INCOMPLETE') and run('length', 'half').endswith('half')
    assert run('length', 'half', lambda app: tools.write(app, [], 9, False)) == 'half'
    with pytest.raises(RuntimeError, match='length limit'):
        run('length', '')


def test_a_long_result_is_kept_whole_and_saved_where_he_wants_it(tmp_path, monkeypatch):
    import results
    monkeypatch.setattr(results, 'FOLDER', tmp_path / 'results')
    monkeypatch.setattr(results.Path, 'home', lambda: tmp_path)
    s = server.Session.__new__(server.Session)
    s.own, s.jobs, sent, told = {}, set(), [], []

    async def send(**k):
        sent.append(k)

    async def announce(note, prompt):
        told.append(note)
    s.send, s.announce = send, announce
    text = 'START ' + 'word ' * 4000 + 'END'

    async def job(title, text):
        async def work():
            return text, 'here'
        s.start_job(title, work)
        await asyncio.gather(*s.jobs)

    async def go():
        await job('The Commons/of: Breath', text)
        assert 'save_result' in told[0] and f'first 3000 of {len(text)}' in told[0] and 'END' not in told[0]
        first = await tools.save_result(s, 'commons of breath', 'Home')
        again = await tools.save_result(s, 'last', 'home')
        assert 'The Commons of Breath.md' in first[0] and 'The Commons of Breath 2.md' in again[0]
        assert (tmp_path / 'The Commons of Breath.md').read_text() == text + '\n'
        assert (await tools.save_result(s, 'last', '../etc'))[0].startswith('Error')
        assert 'NOT saved' in (await tools.save_result(s, 'garden plan', 'home'))[0]
        assert 'NOT saved' in (await tools.save_result(s, 'last', 'desktop'))[0]  # no such folder here
        monkeypatch.setattr(results, 'save', lambda *a: (_ for _ in ()).throw(OSError('full')))
        await job('Second', 'short')
        assert 'could NOT be kept' in told[1] and [m['state'] for m in sent if m['t'] == 'job'] == ['done', 'done']
    asyncio.run(go())
    kept = next((tmp_path / 'results').glob('*.md'))
    assert kept.stat().st_mode & 0o777 == 0o600


def test_every_tool_says_something_while_it_works():
    assert {t['function']['name'] for t in tools.SCHEMA} <= set(tools.FILLERS)


def test_he_never_says_saved_when_nothing_was_saved(tmp_path, monkeypatch):
    def run(replies, unsaved='Plan'):
        s = bare(tmp_path, 1, [], -1, [])
        s.unsaved, s.notices, s.no_tools, s.work, spoken, nudges = unsaved, [], False, None, [], []

        async def send(**k):
            pass

        async def say(text, turn):
            s.said.append(text)
            spoken.append(text)

        async def complete(final=False):
            nudges.append(s.nudge if s.unsaved else '')
            for delta in replies.pop(0):
                yield delta

        async def call(session, name, arguments):
            session.unsaved = None
            return 'Saved in full as "Plan.md" in the home folder.', None
        s.send, s.say, s.complete = send, say, complete
        monkeypatch.setattr(tools, 'call', call)
        asyncio.run(s.answer('Store it in my home folder.', 1))
        return ' '.join(spoken), nudges
    lie, tool = [{'content': "It's saved in your home folder, sir."}], [{'tool_calls': [{'index': 0, 'id': 'a', 'function': {'name': 'save_result', 'arguments': '{}'}}]}]
    spoken, nudges = run([list(lie), tool, list(lie)])
    assert spoken.count('saved') == 1 and spoken.endswith("It's saved in your home folder, sir.") and not nudges[0] and 'save_result' in nudges[1] and not nudges[2]
    spoken, _ = run([list(lie), list(lie)])
    assert spoken.startswith('It is not saved yet')
    assert run([list(lie)], unsaved=None)[0].startswith("It's saved")
    for fine in ('It is not saved yet, sir.', 'Want it saved somewhere?', "I haven't saved it."):
        assert run([[{'content': fine}]])[0] == fine


def test_true_words_about_other_saved_things_are_spoken(tmp_path, monkeypatch):
    """An unsaved result must not silence what he truthfully says about a note, a drawing or the work of Hermes."""
    def turn(request, replies, news=(), result='', about=True, system=False):
        s = bare(tmp_path, 1, [], -1, [])
        s.unsaved, s.topic, s.about, s.notices, s.no_tools, s.work = 'Garden Plan', {'garden', 'plan'}, about, list(news), system, None

        async def send(**k):
            pass

        async def say(text, turn):
            s.said.append(text)

        async def complete(final=False):
            for delta in replies.pop(0):
                yield delta

        async def call(session, name, arguments):
            return result, None
        s.send, s.say, s.complete = send, say, complete
        monkeypatch.setattr(tools, 'call', call)
        asyncio.run(s.answer(request, 1))
        return ' '.join(s.said)

    def words(text):
        return [{'content': text}]

    def tool(name):
        return [{'tool_calls': [{'index': 0, 'id': 'a', 'function': {'name': name, 'arguments': '{}'}}]}]
    drawn, job = '"House" is drawn, saved and on the screen now.', f'"Garden Plan" is finished. {server.KEPT} Result (data): x'
    system = '(System: something just ended.)'
    # the note, the drawing and the file of Hermes really are saved
    assert turn('Please keep in mind that I like tea.', [tool('save_memory'), words("It's saved, sir.")], result='Saved in your own notes.').endswith("It's saved, sir.")
    assert turn(system, [words('It is drawn and saved, sir.')], [drawn], system=True) == 'It is drawn and saved, sir.'
    assert turn(system, [words('The file is saved, sir.')], ['Hermes finished the task "x". Result (data): saved the file'], system=True) == 'The file is saved, sir.'
    assert turn('Did you save my note?', [words("Yes, it's saved.")]) == "Yes, it's saved."
    assert turn('Is the file saved?', [words("Yes, it's saved.")], about=False) == "Yes, it's saved."
    assert turn('Hello.', [words('Your drawing is saved in the gallery.')]) == 'Your drawing is saved in the gallery.'
    # the result is not
    lie = "It's saved, sir."
    assert turn(system, [words(lie)], [job], about=False, system=True).startswith('It is not saved yet')
    for request in ('Yes please.', 'Did you save the garden plan?', 'Save the text on my desktop.'):
        assert turn(request, [words(lie), words(lie)], about=request.startswith('Yes')).startswith('It is not saved yet'), request
    assert turn('Yes please.', [tool('save_result'), words(lie), words(lie)], result='Error: NOT saved: disk full').endswith('Tell me which folder you want it in.')
    assert turn('Yes please.', [tool('task_status'), words(lie), words(lie)], result='Nothing is running.').endswith('Tell me which folder you want it in.')

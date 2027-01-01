"""The speaker gate: who is heard, who is not, and what enrolment stores. All on this machine, all offline."""
import asyncio
import json

import numpy as np
import pytest

import server
import speaker


def test_enrol_words():
    for t in ('Taos, enrol my voice', 'enrol my voice', 'Please record my voiceprint',
              'Taos, learn my voice now.', 'Record my sound', 'Enroll my voice please'):
        assert server.ENROL.fullmatch(t.strip()), t
    for t in ('Enrol me for the race', 'What is your voice?', 'Record the meeting',
              'Tell me about voice recognition', ' enrol my voice today and tomorrow'):
        assert not server.ENROL.fullmatch(t.strip()), t


def test_check_without_voiceprint(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'none.json')
    monkeypatch.setattr(speaker, '_print', None)
    ok, note = speaker.check(np.zeros(16000 * 3, np.float32))
    assert ok and note is None  # nobody enrolled yet: everyone is heard, as before


def test_check_short_audio_always_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'v.json')
    speaker.PRINT_FILE.write_text(json.dumps({'embedding': [1.0] + [0.0] * 255}))
    monkeypatch.setattr(speaker, '_print', None)
    monkeypatch.setattr(speaker, 'embed', lambda a: (_ for _ in ()).throw(AssertionError('must not embed')))
    ok, note = speaker.check(np.zeros(16000, np.float32))  # one second: the small commands must always work
    assert ok and note is None


def test_check_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'v.json')
    speaker.PRINT_FILE.write_text(json.dumps({'embedding': [1.0] + [0.0] * 255}))
    monkeypatch.setattr(speaker, '_print', None)
    audio = np.zeros(16000 * 3, np.float32)
    monkeypatch.setattr(speaker, 'embed', lambda a: np.array([1.0] + [0.0] * 255))
    assert speaker.check(audio)[0]  # the same voice
    monkeypatch.setattr(speaker, 'embed', lambda a: np.array([0.0, 1.0] + [0.0] * 254))
    assert not speaker.check(audio)[0]  # someone else, or the television


def test_check_fails_open(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'v.json')
    speaker.PRINT_FILE.write_text(json.dumps({'embedding': [1.0]}))
    monkeypatch.setattr(speaker, '_print', None)

    def boom(a):
        raise RuntimeError('no model')

    monkeypatch.setattr(speaker, 'embed', boom)
    ok, note = speaker.check(np.zeros(16000 * 3, np.float32))
    assert ok and 'failed' in note  # a broken model must never silence him


def test_enrol_stores_and_clears(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'v.json')
    monkeypatch.setattr(speaker, '_print', None)
    unit = np.full(256, 1 / 16, np.float32)  # norm 1
    monkeypatch.setattr(speaker, 'embed', lambda a: unit)
    info = speaker.enrol(np.full(16000 * 10, 0.1, np.float32), 10.0)
    assert info['dim'] == 256 and info['seconds'] == 10.0
    monkeypatch.setattr(speaker, '_print', None)  # read it back from the disk, as the server would
    stored = speaker.load_print()
    assert stored is not None and stored.shape == (256,)
    assert abs(float(stored @ unit) - 1.0) < 1e-3
    speaker.clear_print()
    assert not speaker.PRINT_FILE.exists()
    assert speaker.load_print() is None


def test_fbank_matches_the_model():
    audio = np.random.default_rng(0).standard_normal(16000 * 2, np.float32) * 0.1
    mat = speaker.fbank(audio)
    assert mat.shape[0] == 1 and mat.shape[2] == 80  # one utterance, 80 mel bins
    assert 150 < mat.shape[1] < 250  # about two seconds in 10 ms frames
    assert np.allclose(mat.mean(axis=1), 0, atol=1e-4)  # CMN was applied


def test_enrol_refuses_silence_and_several_voices(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, 'PRINT_FILE', tmp_path / 'v.json')
    monkeypatch.setattr(speaker, '_print', None)
    voices = np.eye(256, dtype=np.float32)
    monkeypatch.setattr(speaker, 'embed', lambda a: voices[int(a[len(a) // 2] * 10)])
    for audio in (np.zeros(16000 * 30, np.float32), np.repeat(np.array([0.1, 0.2, 0.3], np.float32), 16000 * 10)):
        with pytest.raises(ValueError):
            speaker.enrol(audio, 30.0)
    assert not speaker.PRINT_FILE.exists()


def test_follower():
    f = speaker.Follower()
    assert not f.add(0.1, 48) and not f.add(0.36, 56) and not f.add(0.1, 64)  # one close window is not enough
    assert not f.add(0.36, 72) and f.add(0.36, 80) and f.first == 80  # two in a row are
    assert not f.over(110) and f.over(118)
    assert speaker.Follower().add(0.6, 48)  # one sure window is


def ear(monkeypatch, sims, speech=600):
    """A session that hears endless sound; `sims` is how much each window resembles him."""
    s = server.Session.__new__(server.Session)
    s.speech = type('S', (), dict(vad_pool=None, spk_pool=None, pool=None, probability=lambda self, f, st: (0.95 if (st or 0) < speech else 0.0, (st or 0) + 1),
                                  transcribe=lambda self, a: 'Taos, what time is it'))()
    s.enrol = s.task = s.work = None
    s.playing, s.by_name, s.awake_until, s.cut, s.took = True, True, 0.0, 0, []
    s.reset_ear()

    async def send(**k): pass
    async def interrupt(): s.cut += 1
    async def take(text): s.took.append(text)
    s.send, s.interrupt, s.take = send, interrupt, take
    sims = iter(sims)
    monkeypatch.setattr(speaker, 'active', lambda: True)
    monkeypatch.setattr(speaker, 'similarity', lambda a: next(sims, 0.0))

    async def go():
        for _ in range(600):
            await s.hear((np.full(512, 3000)).astype('<i2').tobytes())
    asyncio.run(go())
    return s


def test_television_does_not_interrupt(monkeypatch):
    s = ear(monkeypatch, [])
    assert not s.cut and not s.took and len(s.utterance) <= 256  # and endless sound is not collected


def test_he_interrupts_over_the_television(monkeypatch):
    s = ear(monkeypatch, [0.0] * 6 + [0.6] * 8)
    assert s.cut == 1 and s.took == ['Taos, what time is it']  # although the sound never paused


def test_a_short_request_interrupts_too(monkeypatch):
    s = ear(monkeypatch, [], speech=25)  # 0.8 s: no window of the voice filter fits
    assert s.cut == 1 and s.took == ['Taos, what time is it']

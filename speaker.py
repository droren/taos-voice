"""Whose voice is this? WeSpeaker ResNet34-LM speaker embeddings, all on this Mac.

The user enrols once (about 30 seconds of speech). Afterwards his voice is followed while
sound comes in: four times a second the last 1.5 seconds are compared with his voiceprint.
Only his part reaches Parakeet, and only he can interrupt. Other people, and the
television, are ignored, also when they never stop talking. The model is a 26 MB ONNX file run by
onnxruntime on the CPU; nothing about a voice leaves the machine.
"""
import json
import os
import time
from pathlib import Path

import numpy as np

import config
from config import STATE

MODEL_FILE = Path(os.environ.get('TAOS_VOICE_SPEAKER') or config.get('speaker.model') or STATE / 'models' / 'speaker-embedding.onnx')
MODEL_URL = 'https://huggingface.co/hbredin/wespeaker-voxceleb-resnet34-LM/resolve/main/speaker-embedding.onnx'
PRINT_FILE = STATE / 'voiceprint.json'
THRESHOLD = float(config.get('speaker.threshold', 0.35))
ENABLED = bool(config.get('speaker.enabled', True))
SURE = THRESHOLD + 0.1  # one window this close is enough; otherwise two in a row are needed
WINDOW, STEP = 47, 8  # frames of 32 ms: 1.5 s, looked at every quarter of a second
MIN_SECONDS = 8.0  # shorter samples are too noisy to trust, in either direction

_session = None
_print = None  # the stored embedding, or False when there is none


def _load():
    global _session
    if _session is None:
        import onnxruntime as ort
        if not MODEL_FILE.exists():
            raise FileNotFoundError(f'the speaker model is missing: {MODEL_FILE}. Download it from {MODEL_URL}')
        _session = ort.InferenceSession(str(MODEL_FILE), providers=['CPUExecutionProvider'])
    return _session


def warm():
    """Build the session, and load torch for the filterbank, before the first utterance needs it."""
    try:
        if ENABLED and load_print() is not None:
            _load()
            import torchaudio.compliance.kaldi  # noqa: F401
    except Exception as e:
        print('speaker model not warmed:', repr(e), flush=True)


def fbank(audio):
    """80-dim log-mel filterbank with CMN, exactly as the WeSpeaker ONNX export expects."""
    import torch
    import torchaudio.compliance.kaldi as kaldi
    wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32) * 32768).unsqueeze(0)
    mat = kaldi.fbank(wav, num_mel_bins=80, frame_length=25, frame_shift=10, dither=0.0,
                      sample_frequency=16000, window_type='hamming', use_energy=False)
    mat = mat - mat.mean(dim=0)  # CMN
    return mat.unsqueeze(0).numpy()


def embed(audio):
    """A 256-dim embedding of 16 kHz mono float audio in [-1, 1], L2-normalised."""
    emb = _load().run(['embs'], {'feats': fbank(audio)})[0][0]
    return emb / (np.linalg.norm(emb) + 1e-9)


def load_print():
    """The stored voiceprint embedding, or None when he has not enrolled (yet)."""
    global _print
    if _print is None:
        try:
            _print = np.asarray(json.loads(PRINT_FILE.read_text())['embedding'], dtype=np.float32)
        except (OSError, ValueError, KeyError, TypeError):
            _print = False
    return None if _print is False else _print


def enrol(audio, seconds):
    """Store the mean embedding of the spoken parts as the voiceprint. Returns what was stored."""
    n = 3 * 16000
    parts = [audio[i:i + n] for i in range(0, max(1, len(audio) - n + 1), n // 2)]
    loud = [float(np.sqrt((p ** 2).mean())) for p in parts]
    parts = [p for p, l in zip(parts, loud) if l > max(0.001, 0.25 * max(loud))]  # pauses say nothing about a voice
    if len(parts) * 1.5 < MIN_SECONDS - 3:
        raise ValueError('I heard too little speech. Please try again, a little closer to the microphone.')
    embs = np.stack([embed(p) for p in parts])
    emb = embs.mean(axis=0)
    emb = emb / (np.linalg.norm(emb) + 1e-9)
    pairs = (embs @ embs.T)[np.triu_indices(len(embs), 1)]
    if float(np.percentile(pairs, 10)) < 0.3:  # measured: one person 0.42 to 0.6, two people below 0.26
        raise ValueError('I heard more than one voice, or too much noise. Please try again with the television off.')
    info = {'created': time.strftime('%Y-%m-%dT%H:%M:%S'), 'seconds': round(seconds, 1),
            'dim': int(emb.size), 'model': MODEL_FILE.name, 'threshold': THRESHOLD,
            'embedding': [round(float(x), 5) for x in emb]}
    PRINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PRINT_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(info))
    tmp.chmod(0o600)  # a voice is as personal as a fingerprint
    tmp.replace(PRINT_FILE)
    global _print
    _print = emb
    return {k: v for k, v in info.items() if k != 'embedding'}


def clear_print():
    global _print
    _print = False
    try:
        PRINT_FILE.unlink()
    except OSError:
        pass


def active():
    return ENABLED and load_print() is not None


def similarity(audio):
    return float(embed(audio) @ load_print())


class Follower:
    """Finds his voice inside sound that may never pause. Positions are frames since the start of the utterance."""

    def __init__(self):
        self.first = self.last = None
        self.near = False  # the previous window was close, but not enough on its own
        self.sims = []

    def add(self, sim, end):
        """One window that ends at frame `end`. True when it is his."""
        near = sim >= THRESHOLD
        his = sim >= SURE or (near and (self.near or self.first is not None))
        self.sims.append(sim)
        self.near = near
        if his:
            self.first, self.last = end if self.first is None else self.first, end
        return his

    def over(self, end):
        """He has stopped, although the sound goes on."""
        return self.last is not None and end - self.last >= 38  # 1.2 s

    def part(self, frames):
        """His part of the sound. Too much of the others in front of it, and the recogniser writes their words instead."""
        short = WINDOW * 2 // 3  # one second: coarser about who it is, finer about where
        his = lambda a: similarity(np.concatenate(frames[a:a + short])) >= 0.25
        a = max(0, self.first - WINDOW)
        while a > 0 and his(max(0, a - 8)):
            a = max(0, a - 8)
        if a and a <= 16:
            a = 0  # the sound began with him
        b = min(len(frames), self.last + 4)
        while b - 8 - short > a and not his(b - short):
            b -= 8
        return a, min(len(frames), b + 4)


def stranger(audio):
    """A short sound that is clearly not him. Short samples are uncertain, so the limit is low."""
    try:
        return active() and len(audio) < 1.5 * 16000 and similarity(audio) < 0.2
    except Exception:
        return False


def check(audio):
    """(transcribe this?, a note when something is wrong).

    Without a voiceprint everyone passes, as before. Samples under 1.5 s pass too:
    they are too short for a reliable embedding, and they are the small commands
    ("Stop", "Yes") that must always work.
    """
    if not ENABLED:
        return True, None
    stored = load_print()
    if stored is None:
        return True, None
    if len(audio) < 1.5 * 16000:
        return True, None
    try:
        sim = float(embed(audio) @ stored)
    except Exception as e:
        return True, f'The speaker model failed ({e}), so everyone is being transcribed.'
    if sim < THRESHOLD:
        print(f'speaker: not heard, similarity {sim:.2f} below {THRESHOLD}', flush=True)
        return False, None
    return True, None

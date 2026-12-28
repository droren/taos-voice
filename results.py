"""Texts from background jobs, kept as files: the model of the conversation sees only the beginning of a long one and could not write it out again."""
import datetime
import os
import re
from pathlib import Path

from config import STATE

FOLDER = STATE / 'results'
PLACES = {'home': '', 'desktop': 'Desktop', 'documents': 'Documents', 'downloads': 'Downloads'}


def write_new(folder, stem, text, mode):
    """Never replaces a file: a taken name gets a number."""
    for n in range(1, 1000):
        path = folder / (stem + (f' {n}' if n > 1 else '') + '.md')
        try:
            f = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), 'w', encoding='utf-8')
        except FileExistsError:
            continue
        with f:
            f.write(text.rstrip() + '\n')
        return path
    raise OSError('too many files with that name')


def save(title, text):
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = ' '.join(re.sub(r'[^\w -]', ' ', title).split())[:60] or 'result'
    return write_new(FOLDER, f'{datetime.datetime.now():%Y-%m-%d %H%M} {name}', text, 0o600)


def find(title):
    """The newest result whose name has most of these words; the newest of all for "last"."""
    files = sorted(FOLDER.glob('*.md'), key=lambda p: p.stat().st_mtime, reverse=True)
    words = set(re.findall(r'\w+', title.lower()))
    if words <= {'last', 'latest', 'the', 'result'}:
        return files[0] if files else None
    score = lambda p: len(words & set(re.findall(r'\w+', p.stem.lower())))
    best = max(files, key=score, default=None)  # of equals, the first is the newest
    return best if best and score(best) * 2 >= len(words) else None


def copy(title, place):
    """Returns the new file, or None when there is no such result."""
    source = find(title)
    if not source:
        return None
    return write_new(Path.home() / PLACES[place], source.stem.split(' ', 2)[-1], source.read_text(encoding='utf-8'), 0o644)

#!/usr/bin/env python3
"""Everything Taos draws, renders or captures. Standard library only, so that any agent can use it as a command.

  taos-gallery list [N]            newest first
  taos-gallery find WORDS          search titles and descriptions, also archived ones
  taos-gallery show ID             all facts and the current location
  taos-gallery archive [--dry-run] move content older than 14 days to the archive

One folder per item: ~/Pictures/Taos/<date>/<time>-<name>/ with index.html or image.*, preview.*, meta.json.
Archiving leaves meta.json and the preview behind, so an item is always found and shows where it went.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

import config
from config import ARCHIVE_FOLDER, ARCHIVE_MOUNT, ARCHIVE_NAME, HERE, USER

ROOT = Path(os.environ.get('TAOS_GALLERY') or Path.home() / 'Pictures/Taos')
MOUNT = ARCHIVE_MOUNT or Path('/nonexistent')
OFFLOAD = MOUNT / ARCHIVE_FOLDER  # index.jsonl in this folder lists everything that was moved
ARCHIVE = OFFLOAD / 'taos-gallery'
MEMORY = os.environ.get('TAOS_GALLERY_MEMORY') or config.MEMORY
KEEP_DAYS = 14
ID = re.compile(r'(\d{8})-(\d{6}-[a-z0-9-]{1,48})')
KEPT = ('meta.json', 'preview.png', 'preview.jpg')


def folder(item_id):
    m = ID.fullmatch(item_id or '')
    if not m:
        raise KeyError(item_id)
    d = m[1]
    return ROOT / f'{d[:4]}-{d[4:6]}-{d[6:]}' / m[2]


def new(kind, title, description, **extra):
    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')[:40].strip('-') or 'untitled'
    now = datetime.datetime.now()
    while True:
        item_id = f'{now:%Y%m%d-%H%M%S}-{slug}'
        try:
            folder(item_id).mkdir(mode=0o700, parents=True)
            break
        except FileExistsError:
            now += datetime.timedelta(seconds=1)
    return {'id': item_id, 'kind': kind, 'title': title[:80], 'description': description[:1500], 'created': now.isoformat(timespec='seconds'), **extra}


def save(meta):
    f = folder(meta['id']) / 'meta.json'
    tmp = f.with_suffix('.tmp')
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    tmp.replace(f)


def get(item_id):
    try:
        return json.loads((folder(item_id) / 'meta.json').read_text())
    except (OSError, ValueError):
        raise KeyError(item_id)


def location(meta):
    return Path(meta['archived']['path']) if meta.get('archived') else folder(meta['id'])


def path_of(item_id, name):
    """A file in an item, wherever the item lives now. Never outside of it."""
    meta, here = get(item_id), folder(item_id)
    for base in (here, location(meta)):
        p = (base / name).resolve()
        if p.is_relative_to(base.resolve()) and p.is_file():
            return p
    raise FileNotFoundError(name)


def items():
    out = []
    for f in ROOT.glob('*/*/meta.json'):
        try:
            out.append(json.loads(f.read_text()))
        except (OSError, ValueError):
            pass
    return sorted(out, key=lambda m: m['id'], reverse=True)


def find(words='', limit=60):
    """All words first; otherwise the items that match most of them."""
    want = [w for w in re.findall(r'\w+', words.lower()) if len(w) > 1]
    found = items()
    if want:
        scored = [(sum((w in m['title'].lower()) * 2 + (w in f"{m['kind']} {m['description']} {m['created']}".lower()) for w in want), m) for m in found]
        full = [m for s, m in scored if all(w in f"{m['title']} {m['kind']} {m['description']} {m['created']}".lower() for w in want)]
        found = full or [m for s, m in sorted(scored, key=lambda x: -x[0]) if s]
    return found[:limit]


def remember(meta):
    """Store or replace what the long-term memory knows about this item. The same document id replaces the old location."""
    if not MEMORY:
        return False
    where = f'on {ARCHIVE_NAME} at {location(meta)} (archived)' if meta.get('archived') else f'on {HERE} at {location(meta)}'
    text = (f'Taos made a {meta["kind"]} called "{meta["title"]}" for {USER} on {meta["created"][:10]}. It shows: {meta["description"][:600]}. '
            f'The files are {where}. Gallery id: {meta["id"]}. It can be found with the command: taos-gallery find <words>.')
    body = {'async': True, 'items': [{'content': text, 'context': 'Taos gallery', 'timestamp': meta['created'], 'document_id': 'taos-gallery-' + meta['id'], 'tags': ['taos-gallery']}]}
    r = urllib.request.Request(MEMORY, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=15) as a:
            ok = a.status == 200
    except OSError:
        ok = False
    meta['memory'] = 'stored' if ok else 'pending'
    save(meta)
    return ok


def _sums(base):
    return {str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(base.rglob('*')) if p.is_file() and p.name != 'meta.json'}


def archive(dry=False, now=None):
    """Copy, read back, compare, and only then remove the local content."""
    now, moved, errors = now or datetime.datetime.now(), [], []
    if not ARCHIVE_MOUNT and not MOUNT.exists():
        return moved, errors
    due = [m for m in items() if not m.get('archived') and (now - datetime.datetime.fromisoformat(m['created'])).days >= KEEP_DAYS]
    if due and not os.path.ismount(MOUNT):
        late = [m for m in due if (now - datetime.datetime.fromisoformat(m['created'])).days >= 2 * KEEP_DAYS]
        return moved, [f'{ARCHIVE_NAME} is not mounted; {len(late)} items are more than two weeks late'] if late else []
    for m in due:
        src, dst = folder(m['id']), ARCHIVE / folder(m['id']).relative_to(ROOT)
        if dry:
            moved.append(m)
            continue
        try:
            before = _sums(src)
            part = dst.with_name(dst.name + '.partial')
            shutil.rmtree(part, ignore_errors=True)
            shutil.copytree(src, part, copy_function=shutil.copyfile)
            if _sums(part) != before:
                raise OSError('the copy differs from the original')
            if dst.exists():
                if _sums(dst) != before:
                    raise OSError('another version is already archived')
                shutil.rmtree(part)
            else:
                part.rename(dst)
            m['archived'] = {'at': now.isoformat(timespec='seconds'), 'path': str(dst), 'sha256': before}
            m['memory'] = 'pending'
            (dst / 'meta.json').write_text(json.dumps(m, ensure_ascii=False, indent=1))
            with open(OFFLOAD / 'index.jsonl', 'a') as f:
                f.write(json.dumps({'ts': time.strftime('%Y-%m-%dT%H:%M:%S'), 'category': 'taos-gallery', 'origin': str(src), 'dest': str(dst),
                                    'bytes': sum(p.stat().st_size for p in dst.rglob('*') if p.is_file()), 'sha256': None,
                                    'note': f"{m['kind']}: {m['title']}", 'restore': f"rsync -a '{dst}/' '{src}/'"}, ensure_ascii=False) + '\n')
            save(m)  # from here on the archive is the truth
            for p in sorted(src.rglob('*'), reverse=True):
                if p.is_dir():
                    p.rmdir()
                elif p.relative_to(src).as_posix() not in KEPT:
                    p.unlink()
            moved.append(m)
        except OSError as e:
            errors.append(f"{m['id']}: {e}")
    return moved, errors


def main(a):
    cmd = a[0] if a else 'list'
    line = lambda m: print(m['id'], f"[{m['kind']}]", m['title'], '->', location(m))
    if cmd == 'list':
        for m in items()[:int(a[1]) if len(a) > 1 else 20]:
            line(m)
    elif cmd == 'find':
        for m in find(' '.join(a[1:])):
            line(m)
    elif cmd == 'show':
        print(json.dumps({**get(a[1]), 'location': str(location(get(a[1])))}, ensure_ascii=False, indent=1))
    elif cmd == 'archive':
        moved, errors = archive('--dry-run' in a)
        waiting = [m for m in items() if m.get('memory') == 'pending'] if '--dry-run' not in a else []
        failed = [m for m in waiting if not remember(m)]
        if moved:
            print(('Would archive' if '--dry-run' in a else 'Archived'), len(moved), 'items:', ', '.join(m['title'] for m in moved[:10]))
        if failed:
            errors.append(f'{len(failed)} items could not be stored in memory yet')
        for e in errors:
            print('ERROR', e)
        return 1 if errors else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

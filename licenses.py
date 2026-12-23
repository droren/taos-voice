"""Writes THIRD_PARTY.md from what is really installed. Run after every change of requirements.lock: python licenses.py"""
import importlib.metadata as M
from collections import defaultdict
from pathlib import Path

HEAD = Path(__file__).with_name('THIRD_PARTY.head.md').read_text()
rows = defaultdict(list)
for line in Path(__file__).with_name('requirements.lock').read_text().splitlines():
    name = line.split('==')[0].split(' @')[0].strip()
    if not name or name.startswith('#'):
        continue
    m = M.metadata(name)
    classes = [c.split('::')[-1].strip() for c in m.get_all('Classifier') or [] if c.startswith('License')]
    text = m.get('License-Expression') or '; '.join(classes) or (m.get('License') or '').strip().split('\n')[0][:60]
    rows[{'espeakng-loader': 'MIT for the loader; it contains espeak-ng, GPL-3.0'}.get(name) or text or 'UNKNOWN'].append(f'{name} {m["Version"]}')
assert 'UNKNOWN' not in rows, rows['UNKNOWN']
Path(__file__).with_name('THIRD_PARTY.md').write_text(HEAD + '\n| Licence | Packages |\n|---|---|\n' + '\n'.join(f'| {k} | {", ".join(v)} |' for k, v in sorted(rows.items())) + '\n')

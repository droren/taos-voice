"""Everything that differs between installations. Copy config.example.json to
~/Library/Application Support/Taos Voice/config.json (or point TAOS_VOICE_CONFIG at a file). Every key is optional:
a feature without its setting is not offered to the model at all.
"""
import json
import os
from pathlib import Path

STATE = Path(os.environ.get('TAOS_VOICE_STATE') or Path.home() / 'Library/Application Support/Taos Voice')
FILE = Path(os.environ.get('TAOS_VOICE_CONFIG') or Path.home() / 'Library/Application Support/Taos Voice/config.json')
C = json.loads(FILE.read_text()) if FILE.exists() else {}


def get(path, default=None):
    d = C
    for k in path.split('.'):
        d = d.get(k) if isinstance(d, dict) else None
    return default if d is None else d


def path(value):
    return Path(os.path.expanduser(value)) if value else None


def key_from(file):
    """An API key from a file: plain text, or the settings file of oMLX."""
    if not file or not file.exists():
        return ''
    text = file.read_text().strip()
    try:
        return json.loads(text)['auth']['api_key'] or ''
    except (ValueError, KeyError, TypeError):
        return '' if text.startswith('{') else text


USER = get('user.name', 'the user')
ADDRESS = get('user.address', '')  # "sir", "boss", or nothing
ABOUT = get('user.about', '')  # extra facts for the system message
HERE = get('machine', 'this Mac')

LLM = os.environ.get('TAOS_VOICE_LLM') or get('llm.url', 'http://127.0.0.1:8000/v1')
MODEL = os.environ.get('TAOS_VOICE_MODEL') or get('llm.model', 'Qwen4-35B-A3B-oQ4e-mtp')
LLM_KEY = path(get('llm.key_file', '~/.omlx/settings.json'))

WORKER_NAME = get('worker.name', 'the second Mac')  # optional second machine for background jobs and drawings
WORKER_URL = os.environ.get('TAOS_VOICE_PRO') or get('worker.url')
WORKER_MODEL = get('worker.model', MODEL)
WORKER_KEY = path(get('worker.key_file'))

HERMES = bool(get('hermes.enabled', False))
HOME = get('hermes.remote_name', 'the home machine')  # optional: Hermes on another Mac, reached through SSH
HOME_HOST = os.environ.get('TAOS_VOICE_HOME') or get('hermes.remote_ssh')
OFFLINE_PROFILE = get('hermes.offline_profile')  # used here when the other Mac cannot be reached
MATRIX = get('hermes.matrix_status')  # command on the other Mac that tells whether the Matrix chat is free

DASHBOARD = get('dashboard')  # JSON status of the home; see README
SEARCH = get('search')  # a SearXNG address that ends in /search
FEEDS = get('feeds', {'World': 'https://feeds.bbci.co.uk/news/world/rss.xml', 'Technology': 'https://feeds.bbci.co.uk/news/technology/rss.xml'})
RESOLVE = get('resolve', {})  # host name -> address, for names that DNS does not always know
MEMORY = os.environ.get('TAOS_VOICE_MEMORY') or get('memory')  # Hindsight: .../banks/<name>/memories

IMAGE = path(get('image_script'))  # called as: script generate PROMPT --size WxH --out FILE, or: script edit IMAGE PROMPT --out FILE
EYES = path(get('eyes'))  # folder of a camera helper
ARCHIVE_NAME = get('archive.name', 'the archive')
ARCHIVE_MOUNT = path(os.environ.get('TAOS_GALLERY_MOUNT') or get('archive.mount'))
ARCHIVE_FOLDER = get('archive.folder', 'taos')

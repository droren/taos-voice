"""Everything that differs between installations. Copy config.example.json to
~/Library/Application Support/Taos Voice/config.json (or point TAOS_VOICE_CONFIG at a file). Every key is optional:
a feature without its setting is not offered to the model at all.
"""
import ipaddress
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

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


TAILSCALE = ipaddress.ip_network((0x64400000, 10))  # the shared address range that Tailscale uses


def place_of(url, said=None):
    """'here' (this Mac), 'network' (another machine at home) or 'cloud'. A name that could be anything counts as cloud: better one warning too many."""
    host = (urlsplit(url).hostname or '').lower()
    try:
        ip = ipaddress.ip_address(host)
        loopback, private = ip.is_loopback, ip.is_private or ip in TAILSCALE
    except ValueError:
        loopback, private = host == 'localhost', host.endswith(('.local', '.lan', '.home.arpa', '.internal')) or '.' not in host
    if said not in (None, 'here', 'network', 'cloud'):
        raise SystemExit(f'Settings: "where" must be here, network or cloud, not {said}')
    place = said or ('here' if loopback else 'network' if private else 'cloud')
    if place == 'cloud' and not loopback and urlsplit(url).scheme != 'https':
        raise SystemExit(f'Settings: {host} counts as a cloud service, and without https everything you say would be readable on the way. '
                         'Use https, or set "where": "network" if it is a machine of your own.')
    return place


USER = get('user.name', 'the user')
ADDRESS = get('user.address', '')  # "sir", "boss", or nothing
ABOUT = get('user.about', '')  # extra facts for the system message
HERE = get('machine', 'this Mac')

LLM = os.environ.get('TAOS_VOICE_LLM') or get('llm.url', 'http://127.0.0.1:8000/v1')
MODEL = os.environ.get('TAOS_VOICE_MODEL') or get('llm.model', 'Qwen4-35B-A3B-oQ4e-mtp')
LLM_PLACE = place_of(LLM, get('llm.where'))
LLM_KEY = path(get('llm.key_file', '~/.omlx/settings.json' if LLM_PLACE == 'here' else None))  # the key of the local server never goes elsewhere by default
LLM_EXTRA = get('llm.extra', {})  # fields added to every request; null removes one

WORKER_NAME = get('worker.name', 'the second Mac')  # optional second machine for background jobs and drawings
WORKER_URL = os.environ.get('TAOS_VOICE_PRO') or get('worker.url')
WORKER_MODEL = get('worker.model', MODEL)
WORKER_KEY = path(get('worker.key_file'))
WORKER_PLACE = place_of(WORKER_URL, get('worker.where')) if WORKER_URL else None
WORKER_EXTRA = get('worker.extra', {})


def spare_worker():
    """True while the second Mac is busy with something else: the file `worker-busy` in the state folder, forgotten after 12 hours."""
    try:
        return time.time() - (STATE / 'worker-busy').stat().st_mtime < 12 * 3600
    except OSError:
        return False


def body(place, extra, think, limit, **fields):
    """A chat request. The switch for long thinking exists only on local servers; strict cloud services refuse unknown fields."""
    d = {'max_tokens': limit, **({} if place == 'cloud' else {'chat_template_kwargs': {'enable_thinking': think}}), **fields, **extra}
    if d.get('max_completion_tokens') is True:  # the name newer cloud models want
        d['max_completion_tokens'] = d.pop('max_tokens')
    return {k: v for k, v in d.items() if v is not None}


def where(place, url, here, name=None):
    """In words, for the model, the screen and the user."""
    host = urlsplit(url).hostname
    return {'here': here, 'network': name or f'another machine in the home network ({host})', 'cloud': f'a CLOUD service on the internet ({host})'}[place]

HERMES = bool(get('hermes.enabled', False))
HOME = get('hermes.remote_name', 'the home machine')  # optional: Hermes on another Mac, reached through SSH
HOME_HOST = os.environ.get('TAOS_VOICE_HOME') or get('hermes.remote_ssh')
TASK_MODEL = {k: get(f'hermes.task_{k}') for k in ('model', 'provider')}  # for his own tasks, whatever the default model of Hermes is at the moment
if len({bool(v) for v in TASK_MODEL.values()}) > 1:
    raise SystemExit('Settings: hermes.task_model and hermes.task_provider belong together')
SPARE_PROVIDER = get('hermes.task_provider_spare')  # the same model on this Mac, as named in Hermes there; used while the second Mac is busy
OFFLINE_PROFILE = get('hermes.offline_profile')  # used here when the other Mac cannot be reached
MATRIX = get('hermes.matrix_status')  # command on the other Mac that tells whether the Matrix chat is free
NOTES = str(get('hermes.notes', ''))  # added to every task: what an agent in this home has to know


def ssh_names(file=Path.home() / '.ssh/config'):
    """The names ssh knows on this Mac. Spoken names arrive misspelled, and these are the right ones."""
    try:
        lines = file.read_text(errors='replace').splitlines()
    except OSError:
        return []
    names = [w for l in lines if l.strip().lower().startswith('host ') for w in l.split()[1:] if not set(w) & set('*?!')]
    return list(dict.fromkeys(names))[:80]

APPROVALS = get('approvals.mode', 'manual')  # smart: commands that only read or are clearly harmless run without a question
ALWAYS_ASK = tuple(get('approvals.always_ask', []))  # words; a command that contains one is never approved automatically
POLICY = str(get('approvals.policy', ''))  # extra rules for the reviewer, in plain words

DASHBOARD = get('dashboard')  # JSON status of the home; see README
SEARCH = [get('search', [])] if isinstance(get('search'), str) else list(get('search', []))  # tried in order; see search.py
for s in SEARCH:
    if s not in ('parallel', 'exa', 'firecrawl') and not str(s).startswith(('https://', 'http://')):
        raise SystemExit(f'Settings: "search" knows parallel, exa, firecrawl and the address of a SearXNG server, not {s}')
FEEDS = get('feeds', {'World': 'https://feeds.bbci.co.uk/news/world/rss.xml', 'Technology': 'https://feeds.bbci.co.uk/news/technology/rss.xml'})
RESOLVE = get('resolve', {})  # host name -> address, for names that DNS does not always know
MEMORY = os.environ.get('TAOS_VOICE_MEMORY') or get('memory')  # Hindsight: .../banks/<name>/memories
MEMORY_ALSO = list(get('memory_also', []))  # more banks to search, never written to
HOME_MEMORY = get('hermes.remote_memory')  # a bank as seen from the other Mac; what he learns is copied there, so that Hermes there knows it too

IMAGE = path(get('image_script'))  # called as: script generate PROMPT --size WxH --out FILE, or: script edit IMAGE PROMPT --out FILE
EYES = path(get('eyes'))  # folder of a camera helper
ARCHIVE_NAME = get('archive.name', 'the archive')
ARCHIVE_MOUNT = path(os.environ.get('TAOS_GALLERY_MOUNT') or get('archive.mount'))
ARCHIVE_FOLDER = get('archive.folder', 'taos')

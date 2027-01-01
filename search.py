"""Web search. The services in the setting `search` are tried in order until one gives usable results.

parallel, exa and firecrawl need no account and no key, within a limit per address. Only the search words are sent.
Anything that starts with http is a SearXNG server of your own.
"""
import json
import re
from urllib.parse import urlsplit

from aiohttp import ClientTimeout

NAMES = {'parallel': 'Parallel', 'exa': 'Exa', 'firecrawl': 'Firecrawl'}
LIMIT = ClientTimeout(total=10, sock_connect=4)


async def mcp(http, tls, url, tool, arguments):
    """One tool call to a public MCP server. Returns its text."""
    head = {'Accept': 'application/json, text/event-stream'}

    async def post(body):
        async with http.post(url, json={'jsonrpc': '2.0', **body}, headers=head, ssl=tls, timeout=LIMIT) as r:
            r.raise_for_status()
            if r.headers.get('Mcp-Session-Id'):
                head['Mcp-Session-Id'] = r.headers['Mcp-Session-Id']
            text = await r.text()
        return json.loads(next((line[5:] for line in text.splitlines() if line.startswith('data:')), text))

    await post({'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'taos-voice', 'version': '1'}}})
    d = await post({'id': 2, 'method': 'tools/call', 'params': {'name': tool, 'arguments': arguments}})
    return '\n'.join(c.get('text', '') for c in d['result']['content'])


async def parallel(http, tls, query):
    d = json.loads(await mcp(http, tls, 'https://search.parallel.ai/mcp', 'web_search', {'objective': query, 'search_queries': [query]}))
    return [(h.get('url'), h.get('title'), ' '.join(h.get('excerpts') or []), h.get('publish_date')) for h in d['results']]


def exa_hits(text):
    out = []
    for block in re.split(r'\n---\n', text):
        f = dict(re.findall(r'^(Title|URL|Published): (.+)$', block, re.M))
        if f.get('URL'):  # a message about the limit has none
            out.append((f['URL'], f.get('Title'), block.partition('Highlights:')[2], f.get('Published', 'N/A').replace('N/A', '')[:10] or None))
    return out


async def exa(http, tls, query):
    return exa_hits(await mcp(http, tls, 'https://mcp.exa.ai/mcp', 'web_search_exa', {'query': query, 'objective': query, 'numResults': 6}))


async def firecrawl(http, tls, query):
    async with http.post('https://api.firecrawl.dev/v2/search', json={'query': query, 'limit': 6}, ssl=tls, timeout=LIMIT) as r:
        r.raise_for_status()
        d = await r.json()
    return [(h.get('url'), h.get('title'), h.get('description'), None) for h in d['data'].get('web') or []]


async def searxng(http, tls, query, url):
    async with http.get(url, params={'q': query, 'format': 'json'}, ssl=tls, timeout=LIMIT) as r:
        r.raise_for_status()
        d = await r.json()
    return [(h.get('url'), h.get('title'), h.get('content'), h.get('publishedDate')) for h in d.get('results', [])]


def name_of(service):
    return NAMES.get(service) or urlsplit(service).hostname


async def find(http, tls, services, query):
    """(name of the service, [{url, title, text, date}]). Raises when every service failed; an empty list means that nothing was found."""
    error, answered = None, None
    for s in services:
        try:
            hits = await (globals()[s](http, tls, query) if s in NAMES else searxng(http, tls, query, s))
        except Exception as e:  # also a changed format: the next one may work
            error = e
            continue
        hits = [{'url': u, 'title': str(t or u)[:160], 'text': re.sub(r'\s+', ' ', str(x or '')).strip()[:900], 'date': d}
                for u, t, x, d in hits if re.match(r'https?://', str(u))][:6]
        if hits:
            return name_of(s), hits
        answered = s
    if answered:
        return name_of(answered), []
    raise error

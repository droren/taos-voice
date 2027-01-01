# Setups

Four ways to run Taos. All settings go in `~/Library/Application Support/Taos Voice/config.json`; restart Taos afterwards.

| Setup | Conversation | Tasks | Works without internet |
|---|---|---|---|
| [1. One Mac, offline](#1-one-mac-offline) | This Mac | None, or Hermes on this Mac | Yes |
| [2. Home network](#2-home-network) | This Mac | Another Mac | Yes, except news and web |
| [3. On the road](#3-on-the-road) | This Mac | This Mac | Yes, except news and web |
| [4. With cloud AI](#4-with-cloud-ai) | This Mac, or a cloud model | Local, or a cloud model through Hermes | No |

## What has been tested

"Live" means against real models and services. Everything ran on Apple Silicon with oMLX.

| Case | Result | How |
|---|---|---|
| One Mac, no network | Works: conversation, voice, "remember that". News fails, and he says so | Live 2026-12-24. The server could reach only this Mac; questions were typed |
| Spoken tasks on another Mac through SSH | Works: orders, yes, no, session list | Live, `e2e_work.py` |
| Several tasks at once, links, drawings | Works | Live, `e2e_tasks.py` |
| Smart and spoken approvals | Works, 7 of 7 checks | Live 2026-12-24, `e2e_approve.py` |
| Other machines unreachable | Works, 5 of 5: tasks and drawings run here | Live 2026-12-23, `e2e_away.py`, with dead addresses instead of a real journey |
| Long-term memory in Hindsight | Works: storing and finding | Live, `e2e_memory.py` |
| Conversation model on another machine | Works, first sound after 2.5 to 3.2 s. He says where he thinks | Live 2026-12-24, oMLX over the local network, `e2e_place.py` |
| Hermes session with a cloud model | He names the model and asks before sending | Unit test only |
| Cloud as emergency reserve behind Hermes | Works | Live 2026-12-23 and 2026-12-24, see [the full home setup](home-lab.md#when-something-fails) |
| Conversation model in the cloud | Works against a strict stand-in, with tools and memory. **Not tested with a real service** | Live 2026-12-24, `e2e_place.py`. The stand-in refuses unknown fields and lets a local model answer |
| Model servers other than oMLX | Not tested | |

## 1. One Mac, offline

No configuration is needed. Install, download the models once, and he works without any network.

```json
{
  "user": {"name": "Alex"},
  "feeds": {}
}
```

Empty `feeds` removes the news, so he does not offer what cannot work.

To give him tasks on the same Mac as well, install Hermes with a local model:

```json
{
  "user": {"name": "Alex"},
  "feeds": {},
  "hermes": {"enabled": true},
  "approvals": {"mode": "smart"}
}
```

Tasks use the default Hermes profile. For a setup that stays local, that profile needs a local provider **and** no cloud fallback, see [Hermes with a local model](home-lab.md#hermes-with-a-local-model).

Memory use: the default language model takes about 23 GB with its table on the SSD, otherwise about 35 GB. The speech models come on top. On a smaller Mac choose a smaller model that can call tools.

## 2. Home network

The laptop does the talking, and stronger or always-on machines do the work.

```json
{
  "worker": {"name": "the model Mac", "url": "http://model-mac.local:8000/v1", "model": "Qwen4-35B-A3B-oQ4e-mtp", "key_file": "~/.config/taos/worker.key"},
  "hermes": {"enabled": true, "remote_name": "the home server", "remote_ssh": "homeserver", "offline_profile": "offline"},
  "search": ["parallel", "exa", "firecrawl", "https://search.home.example/search"],
  "memory": "http://127.0.0.1:9177/v1/default/banks/home/memories",
  "approvals": {"mode": "smart"}
}
```

- `search` is a list, tried in order until one gives results. `parallel`, `exa` and `firecrawl` are free without an account, within limits per address. They receive the search words and nothing else; the local model reads the results. Leave them out if search words must not go to these companies. A SearXNG server hides who is asking, but the search engines behind it often block it.
- `worker` takes drawings, summaries, approval reviews and thinking jobs. If it does not answer, this Mac does them.
- `remote_ssh` is a name from `~/.ssh/config`. Login must work with a key, without a password, and the host key must already be known.
- Traffic to `worker` is plain HTTP. Keep it on a network you trust, and give Taos a key of his own.

The complete guide is [the full home setup](home-lab.md).

## 3. On the road

Nothing to switch. If the other machine cannot be reached, new tasks run on this Mac in the profile named by `offline_profile`, at most two at a time. He mentions it once, and tries the other machine again after a minute.

A follow-up to a task from home starts fresh as "<name> on this Mac", without the earlier history. The original continues when you are back.

## 4. With cloud AI

There are three places where a cloud model can be used. The first keeps your conversation at home, so start there.

### Cloud for the tasks (supported)

The conversation stays local, and Hermes uses the cloud model you give it. This suits hard work, such as larger code changes.

- **What goes to the cloud:** the task, and everything Hermes reads while doing it. Not your conversation with Taos.
- Open a session that uses the model: "List my sessions", "open number two". Or make it the default model in Hermes.
- He says which model it is and waits for your yes every time before sending.

He recognises local models by the provider name in Hermes: names that begin with `omlx`, `custom` or `local` count as local. **If you reach a cloud service through a provider called `custom`, he does not warn you.** Give it another name.

### Cloud as a reserve (supported)

Hermes can switch to another provider when the local model does not answer. A plain fallback sends the whole conversation of that task to the cloud, so decide on purpose. See [when something fails](home-lab.md#when-something-fails).

### Cloud for the conversation itself

For a Mac that is too small for a good local model. Any service with an OpenAI-compatible API, streaming and tool calls should work:

```json
"llm": {
  "url": "https://api.example.com/v1",
  "model": "NAME-OF-THE-MODEL",
  "key_file": "~/.config/taos/cloud.key",
  "extra": {"reasoning_effort": "low"}
}
```

- **What leaves the Mac, as text:** what you say to him, his memory summary and notes, results he looks up, and the screenshots he describes. Hearing and speaking stay local, and sound is never sent.
- He knows it. Ask "does this leave my home?" and he says yes. The screen shows CLOUD next to the model.
- **Without a `worker`**, drawings, summaries and the commands under review go there too. With a `worker` at home they stay at home: if that machine is off, they wait or fail instead of going to the cloud. Approvals then become questions to you.
- The key must be in a file of its own. The key of your local server is only used for a server on this Mac.
- `https` is required.

`extra` adds fields to every request, and `null` removes one. Some newer models want this:

```json
"extra": {"max_completion_tokens": true, "temperature": null}
```

### How he knows where a model runs

| Address | Counts as |
|---|---|
| `127.0.0.1`, `localhost` | This Mac |
| Private addresses, `.local`, `.lan`, `.internal`, `.home.arpa`, names without a dot, Tailscale addresses | Your network |
| Everything else | Cloud |

If a machine of your own has a public-looking name, add `"where": "network"`. If a local address leads to a cloud service, for example through a proxy, add `"where": "cloud"`; he cannot see that himself. `worker` has the same settings.

## Which one should I choose?

| You want | Setup |
|---|---|
| Privacy above everything | 1, without `memory`, `search` and `feeds` |
| To run your machines by voice | 2, with 3 as its fallback |
| Best results on hard tasks | 2, and open a session with a cloud model for those tasks |
| A Mac with little memory | A smaller local model, `llm.url` on another Mac at home, or a cloud model for the conversation |

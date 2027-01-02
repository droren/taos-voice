<img src="docs/icon.png" width="128" alt="Taos icon: a green dragon above a microphone">

# Taos voice

A voice assistant for the Mac that lives entirely on the Mac. You talk, he answers, and nothing you say leaves the machine: hearing, thinking and speaking all run locally on Apple Silicon.

[![Taos reading the news and drawing a chart](docs/demo.gif)](docs/demo.mp4)

**[Watch the demo with sound](docs/demo.mp4)** (1 min 19 s): the news, an interruption, a web page, something to remember and a drawing. One continuous take on one Mac; only the end is trimmed and the microphone level raised.

## What he does

- **Talks like a person.** Interrupt him and he stops. Say "Taos" to start; after that he keeps listening for 40 seconds after each answer.
- **Remembers.** The conversation survives restarts, older parts are summarised, and he can search everything you ever said to each other.
- **Draws.** Charts, diagrams, layouts, small demos and games appear on a board and are saved in a gallery.
- **Reads the news**, searches the web and opens links, if you want him to.
- **Works.** With [Hermes Agent](https://hermes-agent.nousresearch.com) he can carry out tasks on your machines. He says in plain words what a protected command would do, shows the command on the screen, and you answer "yes" or "no" by voice or with a button.

He speaks English.

| Do | Result |
|---|---|
| Talk while he speaks | He stops and listens |
| "Stop" | He goes quiet but keeps listening |
| "Taos, that will be all" | He sleeps until he hears his name |
| "Remember that ..." | It is written down for good |
| Space / Esc | Microphone on or off / stop |

## Documentation

| Page | Content |
|---|---|
| [What he can do](docs/capabilities.md) | Every ability, what to say, what it needs |
| [Setups](docs/setups.md) | Offline, home network or cloud, and what has been tested |
| [The full home setup](docs/home-lab.md) | Several Macs, Hermes and long-term memory with Hindsight |
| [How it is built](docs/architecture.md) | Parts, memory and safety |
| [Approvals](docs/approvals.md) | What he may do without asking |
| [Comparison](docs/comparison.md) | Differences from other voice assistants |

## What you need

- A Mac with Apple Silicon and macOS 14 or later. The default language model needs about 35 GB of memory (23 GB with its table on the SSD), so choose a smaller one on a smaller Mac.
- [oMLX](https://github.com/jundot/omlx), or any other server with an OpenAI-compatible API and tool calling, on `127.0.0.1:8000`.
- [uv](https://docs.astral.sh/uv/) and the Xcode command line tools.
- Google Chrome, only for drawings.

## Install

```sh
git clone <this repository> taos-voice && cd taos-voice
uv venv --python 3.12 .venv && uv pip install -r requirements.lock

# Download the speech models once (about 3 GB). The app itself works offline.
.venv/bin/hf download mlx-community/parakeet-tdt-0.6b-v3
.venv/bin/hf download mlx-community/silero-vad
.venv/bin/hf download mlx-community/Kokoro-82M-bf16

app/install.sh      # builds ~/Applications/Taos.app
```

Open Taos and allow the microphone. The first start takes a little longer.

## Settings

Everything is optional. Copy `config.example.json` to `~/Library/Application Support/Taos Voice/config.json`. A feature that is not set up is not offered to the model, so he will not promise what he cannot do.

| Key | Meaning |
|---|---|
| `user.name`, `user.address`, `user.about` | Your name, how he addresses you ("sir", or nothing), extra facts |
| `machine` | What he calls this Mac |
| `llm.url`, `llm.model`, `llm.key_file` | The language model. The key file is plain text or the settings file of oMLX |
| `llm.where`, `llm.extra` | Where the model runs if the address does not show it (`here`, `network`, `cloud`), and extra request fields. Also for `worker` |
| `worker.name`, `.url`, `.model`, `.key_file` | A second Mac for drawings and longer jobs |
| `approvals.mode` | `manual` (default): every protected command is asked about. `smart`: commands that only read or are clearly harmless run without a question |
| `approvals.policy`, `.always_ask` | Extra rules for the reviewer in plain words; words that always lead to a question |
| `feeds` | RSS feeds for the news |
| `search` | Where to search the web, tried in order: `"parallel"`, `"exa"`, `"firecrawl"` (free, no account, limited per address) and/or the address of a SearXNG server ending in `/search`, with JSON output enabled |
| `memory` | A Hindsight bank: `http://127.0.0.1:9177/v1/default/banks/<name>/memories` |
| `hermes.enabled` | Tasks through Hermes Agent on this Mac |
| `memory_also` | More Hindsight banks to search. He never writes to them |
| `hermes.remote_memory` | A Hindsight bank as seen from the other Mac. What he learns is copied there through SSH, so that Hermes there knows it too |
| `hermes.task_model`, `.task_provider` | The model for his own tasks, as named in Hermes. Set both. Without them he takes the default model of Hermes, and signing in to a cloud service can change that |
| `hermes.task_provider_spare` | The same model on this Mac, as named in Hermes. Used for his tasks while the file `worker-busy` exists in his state folder (at most 12 hours). His background jobs and drawings then run on this Mac first as well |
| `hermes.remote_name`, `.remote_ssh`, `.offline_profile` | Hermes on another Mac through SSH, and the local profile to use when it cannot be reached |
| `image_script` | Called as `script generate PROMPT --size WxH --out FILE` and `script edit IMAGE PROMPT --out FILE` |
| `archive.name`, `.mount`, `.folder` | Where `gallery.py archive` moves drawings older than 14 days |
| `dashboard`, `resolve`, `eyes`, `hermes.matrix_status` | Hooks for a home lab; see `tools.py`, `studio.py` and `work.py` |

## How it works

Microphone → Silero VAD → Parakeet → Qwen on oMLX → Kokoro → sound, captions and animation.

| File | Job |
|---|---|
| `server.py` | Conversation, turn taking, interruption. Listens on `127.0.0.1` and accepts only its own page |
| `search.py` | Web search services |
| `memory.py` | The running conversation, summaries, search in earlier talks |
| `tools.py` | What he can look up |
| `work.py`, `hermes_link.py` | Work in Hermes sessions, and your consent |
| `approve.py` | Which commands need no question, and how the others are explained |
| `results.py` | Complete texts from background jobs, and saving them where you want them |
| `studio.py`, `gallery.py` | Drawings, pictures, screenshots, and where they are kept |
| `screen.py` | Finds the window that is meant; reads, crops and covers parts of a picture |
| `ui/index.html` | The face. It is driven by the sound being played, so face and voice cannot drift apart |
| `app/main.swift` | The Mac app: starts the server and stops it on quit |

## Approvals

Hermes stops protected commands and asks. With `approvals.mode` set to `smart`, two locks decide whether you hear about it:

1. **Rules in code** (`RISKS` in `approve.py`). Deleting outside temporary folders, restarting things, changing databases, sending data, reading keys and the like always lead to a question. No model can overrule this.
2. **The local model** judges the rest. Anything but a clear "approve" becomes a question, also when it does not answer.

This is a convenience, not a security boundary: a model can misjudge a command. Every decision, automatic or yours, is saved with the full command in `approvals.jsonl` next to the conversations.

Your answer is read by code. "Yes", "go ahead" and "I've approved it" count; "yes, but ..." does not. A yes is valid for one command.

All options, phrases and examples: [docs/approvals.md](docs/approvals.md).

## Privacy

- Sound is never stored. Speech that is not meant for him is transcribed, checked for his name and thrown away.
- Conversations are saved as text in `~/Library/Application Support/Taos Voice`, readable only by you. Delete the folder and he has forgotten everything.
- What leaves the Mac: news and web requests when you ask for them, and whatever you connect in the settings. With a cloud model for the conversation that is everything you say, as text; he tells you so when asked. If you give Hermes a cloud model, tasks go there; he tells you and asks first.
- If you set `memory`, short notes about plans and decisions go to that service. Other programs that use it can read them.
- Drawn pages run in a sandbox without network access.

## Tests

```sh
.venv/bin/python -m pytest -q     # no models or network needed
.venv/bin/python e2e_sound.py     # the sound path, in a muted Chrome
.venv/bin/python e2e_screen.py "Finder" "the list of files"   # screenshots; see the file for what it needs
```

The other `e2e_*.py` files need a running server and are described at the top of each file.

## Known limits

- macOS only, English only.
- A cloud model for the conversation has only been tested against a stand-in, not with a real provider. See [Setups](docs/setups.md#4-with-cloud-ai).
- He does not recognise who is speaking. Anyone in the room can talk to him.
- The app is signed ad hoc, so macOS may ask for the microphone again after a rebuild.

## Licence

MIT, see `LICENSE`. Models and packages have their own licences, among them **GPL-3.0** for the pronunciation library and **CC-BY-4.0** for Parakeet. The complete list is in [`THIRD_PARTY.md`](THIRD_PARTY.md); read it before you redistribute a bundled app.

**The icon** (`app/Taos.icns`, `docs/icon.png`) is the logo of [velvetguy.se](https://velvetguy.se), © 2026 droren. You are welcome to use it; please credit velvetguy.se.

Speech recognition: *parakeet-tdt-0.6b-v3 by NVIDIA, CC-BY-4.0, converted to MLX by mlx-community.*

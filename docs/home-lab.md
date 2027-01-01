# The full home setup

This is how far it can go: you talk to the laptop, and work is done on machines all over the house. The guide follows a setup that is in daily use, with names and addresses replaced.

```mermaid
flowchart TB
  you((You)) <--> taos
  subgraph laptop[Laptop]
    taos[Taos voice] --> om1[oMLX<br>conversation]
    taos --> hs1[Hindsight<br>long-term memory]
    off[Hermes, profile offline<br>local model only]
  end
  subgraph server[Always-on Mac]
    hermes[Hermes<br>tasks, schedules, chat]
    hs2[Hindsight]
    hermes --> hs2
  end
  subgraph model[Model Mac]
    om2[oMLX<br>heavy work]
  end
  taos -- SSH --> hermes
  taos -. if the server is away .-> off
  taos -- drawings, reviews --> om2
  hermes --> om2
  hermes -. reserve through SSH .-> om1
  hermes -. last resort .-> cloud[(Cloud model,<br>repairs only)]
  hs1 <-- sync --> hs2
  hermes -- SSH, APIs --> lab[Servers, NAS,<br>firewall, containers]
  phone[Phone] -- chat --> hermes
```

| Machine | Job | Example hardware |
|---|---|---|
| Laptop | Conversation, hearing, voice. Can do everything alone | M5 Pro, 48 GB |
| Always-on Mac | Hermes with access to the other machines, schedules, chat from the phone | M4, 16 GB |
| Model Mac | The language model for tasks, drawings and reviews | M4 Pro, 48 GB |

The always-on Mac needs no model of its own, so a small one is enough.

## What this makes possible

You say what you want, and Hermes does it with its tools. Taos asks when it matters and reports back.

| You say | What happens |
|---|---|
| "Ask Hermes to check the firewall for blocked traffic last night" | Hermes reads the firewall database and logs. In smart mode the reading runs without questions |
| "Why is the disk on the laptop full?" | Hermes measures, lists the largest folders and suggests what can go |
| "Restart the DNS server" | He says what would be restarted and waits for your yes |
| "Fix the bug we talked about in the shop code and open a pull request" | Hermes works in the repository. Pushing always needs your yes |
| "Meanwhile, draw how my network is connected" | Drawn on the model Mac while the tasks go on |
| "What did we decide about the backups?" | Searches your conversations and the long-term memory |
| "Continue my chat from the phone" | Opens the session you had in Matrix. Needs a small script, see [below](#continue-a-chat-from-the-phone) |

What he can reach equals what Hermes can reach. Start with one machine and reading only, and add access when you trust it.

## Build it step by step

Test each step before the next one.

### 1. The model servers

Install [oMLX](https://github.com/jundot/omlx) on the laptop and the model Mac, and load a model that can call tools. The laptop's server listens on `127.0.0.1` only. The model Mac's server listens on the local network and requires a key.

- Create **one key per program** on the oMLX admin page. A leaked key can then be replaced without touching the others.
- Never forward the port to the internet. The traffic is not encrypted.
- Test with a real question. A health address can be green while every model call fails.

### Hermes with a local model

On the always-on Mac, in `~/.hermes/config.yaml`:

```yaml
model:
  provider: omlx-main
  default: Qwen4-35B-A3B-oQ4e-mtp
providers:
  omlx-main:
    name: Model Mac
    api: http://model-mac.local:8000/v1
    api_key: YOUR-KEY            # keep this file readable only by you
    default_model: Qwen4-35B-A3B-oQ4e-mtp
    models: [Qwen4-35B-A3B-oQ4e-mtp]
    extra_body: {enable_thinking: false}
fallback_providers: []           # nothing goes to the cloud
approvals:
  mode: manual                   # Hermes stops protected commands and Taos decides or asks
  timeout: 300
```

Hermes also uses models for side jobs: compressing long conversations, titles, pictures, web pages. They are set under `auxiliary`, and subagents under `delegation`. **Point those at the local server too**, otherwise parts of a local conversation can still go to a cloud service.

`approvals.mode` matters:

| Hermes setting | What Taos does |
|---|---|
| `manual` | Every protected command comes to Taos. With his smart mode he approves the harmless ones |
| `smart` | Hermes' own reviewer decides first, and Taos gets the rest |
| `off` | Hermes never asks. Taos asks once before he sends the task, and then has no further say |

Use `manual` for tasks by voice.

### 2. Connect Taos to the other machine

1. Give the laptop key-based SSH access and a name in `~/.ssh/config`.
2. Log in once by hand, so that the host key is known.
3. Check that Hermes answers: `ssh homeserver '~/.local/bin/hermes gateway attach --json'` should print a line with `"state": "ready"`. The line contains a single-use ticket, so do not share it.
4. Set `hermes.enabled`, `remote_name` and `remote_ssh`, and restart Taos.
5. Say: "Ask Hermes how long the server has been running."

If a machine changes address between cable and Wi-Fi, use its `.local` name instead of a fixed address.

### 3. The offline profile

A second Hermes profile on the laptop, used only when the other machine cannot be reached:

```yaml
model: {provider: omlx-local, default: Qwen4-35B-A3B-oQ4e-mtp}
providers:
  omlx-local: {api: "http://127.0.0.1:8000/v1", api_key: YOUR-KEY, default_model: Qwen4-35B-A3B-oQ4e-mtp}
fallback_providers: []
approvals: {mode: manual}
```

Name it in `hermes.offline_profile`. The laptop's normal profile may well use a cloud model; this one must not.

### 4. Long-term memory with Hindsight

[Hindsight](https://github.com/hindsightai/hindsight) turns conversations into facts and finds them again by meaning, words, connections and time. Storage and search run at home. Extracting facts needs a language model, and the local one will do.

**Install it for Hermes:**

```sh
hermes plugins install hindsight
hermes memory setup              # choose hindsight
```

**Let the server run by itself.** With `local_embedded` the memory server stops after some idle minutes, and Taos needs it all the time. In this setup it runs as a service of its own on `127.0.0.1:9177`, and Hermes connects to it. `~/.hermes/hindsight/config.json`:

```json
{
  "mode": "local_external",
  "api_url": "http://127.0.0.1:9177",
  "bank_id": "home",
  "memory_mode": "hybrid",
  "auto_retain": true,
  "auto_recall": true,
  "recall_budget": "mid",
  "recall_types": "observation,world,experience",
  "retain_tags": "host:laptop"
}
```

The server itself is told which model to use, in its own profile (`~/.hindsight/profiles/<name>.env`): an OpenAI-compatible provider with the address of the local model server.

| Setting | Meaning |
|---|---|
| `bank_id` | The memory it uses. Programs with the same bank share what they know |
| `auto_retain` | Hermes conversations are stored without being asked |
| `auto_recall` | Fitting memories are added before Hermes answers |
| `memory_mode: hybrid` | Automatic, and also available to the agent as tools |
| `recall_types` | `observation` alone gives merged facts only. All three also give the raw ones, which helps while merging lags behind |
| `retain_tags` | Shows later which machine a memory came from |

**Connect Taos** to the same bank:

```json
"memory": "http://127.0.0.1:9177/v1/default/banks/home/memories"
```

**If Hermes runs on another Mac with its own Hindsight**, that Hermes does not know what you tell Taos. Give him a second address, as seen from the other Mac:

```json
"hermes": {"remote_memory": "http://127.0.0.1:9177/v1/default/banks/hermes/memories"},
"memory_also": ["http://127.0.0.1:9177/v1/default/banks/hermes/memories"]
```

- `remote_memory`: every memory he stores is also sent there, through the SSH connection he already uses. Hindsight stays closed to the network. On the road the copies wait in `outbox.json`, at most the latest 200, and are sent when the Mac can be reached.
- `memory_also`: other banks on this Mac that he searches too. He never writes to them.

What you tell Taos is then known to Hermes on the same bank, and the other way round. He sends only short facts there, never the transcript. Remember that a Hermes session with a cloud model passes on the memories it finds.

**How the memories work together:**

| Memory | Belongs to | Used for |
|---|---|---|
| Hindsight | Everyone on the bank | Decisions, plans, projects, over months |
| Taos' transcripts and notes | Taos | What was said, word for word |
| `MEMORY.md`, `USER.md` | Hermes | A few facts that every session must have |
| Hermes sessions | Hermes | The full history of each task |

**Learned the hard way:**

- **Let it work at night.** Extracting and merging facts takes a lot of model time. If it runs while you talk, he stutters. Here the queue is worked off at night, so a new fact may take until the next day to be merged. Taos' own notes and transcripts are available at once.
- **Set the rule about secrets in the bank itself**, as `retain_mission`, in the Hindsight interface or with the call below. The older keys `bank_mission` and `bank_retain_mission` in the Hermes file [no longer do anything](https://hindsight.ai/oss/sdks/integrations/hermes). In a test with five invented passwords and keys, all five were stored without the rule and none with it, while the useful facts were kept. It is an instruction to a model, not a guarantee, and it covers the extracted facts only: Hindsight also keeps the original text.

  ```sh
  curl -X PATCH http://127.0.0.1:9177/v1/default/banks/home/config -H 'Content-Type: application/json' \
    -d '{"updates": {"retain_mission": "Keep decisions, plans, preferences and verified results. Never store secrets, not even partly: passwords, keys, tokens, codes. Keep only the fact around them."}}'
  ```
- **Turn off long thinking for the extraction.** In the server's profile: `HINDSIGHT_API_RETAIN_LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}`. It took half the time in ten real examples, with comparable facts. `HINDSIGHT_API_CONSOLIDATION_LLM_MAX_CONCURRENT=1` keeps the merging of old facts from blocking new ones.
- **Watch the queue** at `/v1/default/banks/<bank>/stats`: `pending_operations` and `failed_operations`. When a model server is moved or retired, Hindsight must follow. Here it kept calling a retired server for weeks, and 2,079 saves failed without anyone noticing. A failed save keeps its content and can be sent again with `POST /v1/default/banks/<bank>/operations/<id>/retry`.
- **Several machines:** each has its own server and database here. Banks are synchronised with Hindsight's export and import, never by copying database files. The sync script is specific to this home and not included.

### 5. The second Mac for heavy work

Set `worker` in Taos' settings, with a key of its own. Drawings, summaries, approval reviews and thinking jobs move there, and the conversation has the laptop to itself.

### 6. Approvals

Set `"approvals": {"mode": "smart"}`. Add words to `always_ask` for everything that must never run on its own: customer systems, the work VPN, the machine everything depends on. See [approvals](approvals.md).

## When something fails

| What fails | What happens |
|---|---|
| Internet | News and web search stop. Everything else goes on |
| Model Mac | Taos does drawings and reviews on the laptop. Hermes uses its next provider |
| Always-on Mac, or you are travelling | Tasks run on the laptop in the offline profile |
| Hindsight | He says it is unavailable. His own memory goes on, and facts are sent later |
| Cloud account or quota | Nothing, if the setup above is followed |
| Taos restarts during a task | The task goes on. He finds it again and reports |

**A reserve for Hermes.** `fallback_providers` is a list that is tried in order. This home uses the laptop's model first, through an SSH tunnel whose key can open only that one port. The cloud comes last:

```yaml
fallback_providers:
  - {provider: omlx-laptop, model: Qwen4-35B-A3B-oQ4e-mtp, base_url: "http://127.0.0.1:18645/v1"}
  - {provider: nous, model: SOME-MODEL}
```

A cloud entry like this receives the whole task. In this home a private Hermes plugin limits it to repairing the local AI: no history, no memory, and only reading files and running commands in the terminal. That plugin is not included here. **Without something like it, leave the cloud out of the list if privacy matters.**

Test the reserve regularly with real requests, and check which model answered. A reserve that nobody tests is often dead: here a free cloud model had disappeared, and later the laptop had changed address. Neither was noticed until someone looked.

## Optional extras

### Home status

`dashboard` is an address that returns JSON. All parts are optional:

```json
{
  "updated": "2026-01-01T12:00:00",
  "machines": [{"name": "nas", "role": "storage", "state": "up"}],
  "disk": {"pct": 41},
  "hermes": {"job_count": 12, "failed_jobs": []},
  "priorities": [{"level": "attention", "title": "Backup is late", "detail": "26 hours"}],
  "news": {"World": {"items": [{"title": "Headline", "url": "https://example.com"}]}}
}
```

With a dashboard, the news comes from it and `feeds` is not used.

### Continue a chat from the phone

If Hermes is connected to Matrix, Taos can continue that chat. He must never write into it while it is busy, so he first runs the command in `hermes.matrix_status` on the other machine. It must print this when the chat is free:

```
Matrix DM: <session id> | connected, no pending
```

Anything else means that nothing is sent. The script is up to you.

### Names that a VPN breaks

A work VPN may take over DNS, so that names at home stop working. `resolve` sends chosen names straight to an address; the certificate is still checked:

```json
"resolve": {"search.home.example": "192.0.2.10"}
```

### Pictures, camera and archive

- `image_script` is called as `script generate PROMPT --size WxH --out FILE` and `script edit IMAGE PROMPT --out FILE`.
- `eyes` is the folder of a camera helper. Taos puts `req/<id>.json` with `{"camera": "name"}` there and waits for `out/<id>.jpg` or `out/<id>.err`.
- `archive` moves drawings older than 14 days to another disk when `gallery.py archive` runs. Checksums are compared first, and the preview stays, so they can still be found.

## Before you give him the keys

- Hermes can do what its user and SSH keys can do. Give it separate keys that you can withdraw.
- Anyone in the room can speak to him. Turn off the microphone when you have visitors.
- Read `approvals.jsonl` during the first weeks. It shows every command that ran without a question.
- Keep one way into your systems that does not depend on any of this.

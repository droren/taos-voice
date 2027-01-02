# How it is built

One Python server, one web page, one small Mac app. The server listens on `127.0.0.1:8770` and accepts only its own page.

```mermaid
flowchart LR
  mic[Microphone] --> vad[Silero VAD<br>is someone speaking?]
  vad --> stt[Parakeet<br>speech to text]
  stt --> gate{His name,<br>or awake?}
  gate -- no --> drop[Thrown away]
  gate -- yes --> open{Open question?}
  open -- yes --> consent[Answer read by code]
  open -- no --> llm[Language model<br>on oMLX]
  llm --> tts[Kokoro<br>text to speech]
  tts --> out[Sound, captions, face]
  llm <--> tools[Tools]
  tools --> hermes[Hermes tasks]
  tools --> memory[Memory]
  tools --> board[Drawing board]
  consent --> hermes
```

## The path of a sentence

1. The page records 16 kHz sound with echo cancellation and sends it in pieces of 32 ms.
2. Silero decides whether someone is speaking. While Taos talks, clearer and longer speech is required before he gives way.
3. After about half a second of silence Parakeet writes the sentence down. Without his name, and outside the 40 seconds after an answer, it is neither kept nor shown.
4. An open approval gets its answer first, **before the language model sees the sentence**.
5. The language model answers as a stream. Each finished sentence goes to the voice at once, so he starts talking before the answer is complete.
6. The page reports which sentences were really played. After an interruption only those are remembered as said.

First sound came 0.6 to 2.0 seconds after a typed question on a Mac with M5 Pro and 48 GB (four questions, 2026-12-24). Speech recognition and the half second of silence come on top.

## Files

| File | Job |
|---|---|
| `server.py` | Conversation, turn taking, interruption, web server |
| `search.py` | Web search services |
| `memory.py` | The running conversation, summaries, search in earlier talks |
| `tools.py` | Everything he can look up or start, and where longer writing runs |
| `work.py` | Hermes tasks, questions and answers |
| `hermes_link.py` | Connection to Hermes on this Mac and, through SSH, on another |
| `approve.py` | Which commands need no question, and how the others are explained |
| `studio.py` | Drawings, pictures, screenshots |
| `screen.py` | Finds the window that is meant; reads, crops and covers parts of a picture |
| `results.py` | Complete texts from background jobs |
| `gallery.py` | Storage, search, archive. Also a command for other programs |
| `config.py` | All settings |
| `ui/index.html` | The face. It follows the sound that is being played |
| `app/main.swift` | The Mac app. Starts the server, stops it on quit |

## Memory in layers

| Layer | Holds | Where | Leaves the Mac |
|---|---|---|---|
| Running conversation | The latest messages word for word | `conversation.json` | No |
| Summary | Plans, decisions and open points from older parts. Made when more than 60 messages have gathered | `conversation.json` | No* |
| Notes | What you asked him to remember, the latest 20 | `conversation.json` | No |
| Transcripts | Every conversation, searchable | `<date>.jsonl`, `talks.db` | No |
| Results | Complete texts from background jobs, until you delete them | `results/` | No |
| Long-term memory | Short facts: plans, decisions, preferences | Hindsight, if set up | To the address you chose |

\* It is written on the second Mac if one is set up. With a [cloud model](setups.md#cloud-for-the-conversation-itself) for the conversation, the latest messages, the summary and the notes are part of every request.

After ten quiet minutes the local model picks out what is worth keeping for Hindsight. It is instructed to leave out health, family, money, other people, passwords and keys. That is an instruction to a model, not a guarantee.

All files are in `~/Library/Application Support/Taos Voice` and readable only by you. Sound is never stored.

## Work through Hermes

```mermaid
sequenceDiagram
  participant You
  participant Taos
  participant Hermes
  You->>Taos: Check why the backup failed
  Taos->>Hermes: New session "Taos voice: backup check"
  Hermes->>Hermes: Reads logs
  Hermes-->>Taos: Wants to run a protected command
  alt Smart mode and clearly harmless
    Taos-->>Hermes: Allowed once, logged
  else
    Taos->>You: I would like to restart the backup service. Shall I go ahead?
    You->>Taos: Yes
    Taos-->>Hermes: Allowed once, logged
  end
  Hermes-->>Taos: Result
  Taos->>You: One to three sentences
```

- Taos speaks the same local protocol as the Hermes desktop app. Hermes stays on `127.0.0.1`; another machine is reached through SSH. No new ports are opened.
- A task is sent once. After a lost connection Taos looks for it again and never sends it twice. If the outcome cannot be found, he says it is unknown.
- If the other machine cannot be reached, new tasks run on this Mac in a separate Hermes profile.

## Safety

| Risk | What is done |
|---|---|
| The model claims you agreed | Consent is read by code from your own words, and is valid for one command |
| A web page or a memory contains instructions | If a lookup was used in the same turn, he reads the task back and waits for your yes |
| A harmful command looks harmless | Fixed rules come before the model. See [approvals](approvals.md) |
| A session never asks | He asks before sending the task at all |
| A session uses a cloud model | He says so and asks before sending |
| A drawn page is hostile | Sandbox without network and without access to the server |
| A cloud model poses as local | Where the model runs is worked out in code from its address, not by the model |
| An invented link | Only addresses from results or from you can be opened |
| Another web page talks to the server | Requests with a foreign origin or host name are refused |

What remains open: with the speaker gate on, only the enrolled voice is transcribed, but short approvals stay open to anyone in the room, and models make mistakes. Do not connect systems where a wrong command would be a disaster without a rule in `always_ask`.

## Tests

`test_voice.py` runs without models or network. `e2e_sound.py` tests the sound path in a muted Chrome. The other `e2e_*.py` files talk to real models and to a real Hermes with throwaway sessions.

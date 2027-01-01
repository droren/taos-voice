# Approvals: what you can do

Hermes stops commands it considers risky ("protected") and waits for an answer. This page describes how Taos handles those questions, how you answer them and how to adjust it. It applies only to tasks started through Taos, not to Hermes in Matrix, the desktop app or a terminal.

## Two modes

| `approvals.mode` | What happens |
|---|---|
| `manual` (default) | You are asked about every protected command |
| `smart` | Commands that only read, or are clearly harmless, run without a question. You are asked about the rest |

In both modes he says in ordinary words what the command would do. The command itself is shown on the screen and never read out.

## What smart mode decides

1. **Rules in code come first** (`RISKS` in `approve.py`). A match always leads to a question, and the model cannot overrule it.
2. **The local model judges what is left.** Only the single word APPROVE lets a command run. Doubt, an error or no answer within 15 seconds becomes a question.

| Always asked about | Examples |
|---|---|
| Deleting | Files outside `/tmp` and the Hermes scratch folder, `find -delete`, `rsync --delete` |
| Machines and services | Restart, shut down, stop programs, change containers or virtual machines |
| Data | Changing a database, sending data to a web address, formatting disks |
| Code | `git push`, `git reset --hard`, changes on GitHub, `curl ... \| sh` |
| Access | Passwords, keys, `.env` files, permissions, who may log in |
| Network | Firewall, VPN, network settings |
| Control | Typing or writing messages in other programs, changing the settings of Hermes or Taos |

Typically automatic: reading logs, status and settings, database queries that only read, searching, and deleting in a temporary folder.

Reading an API key counts as access. A task that needs one for every call, for example a project board, therefore keeps asking.

## Answering

By voice, or with the buttons on the card. One answer covers one command.

| You say | Result |
|---|---|
| "Yes", "go ahead", "of course", "you can run it", "I've approved it", "ja, kör", "godkänt" | Approved |
| "No", "don't", "not now", "skip that", "I don't approve it", "nej tack" | Denied, and the command does not run |
| "Approved but only the first one" | Not an approval. He asks again |
| "Yes, but ...", "Have I approved it?" | Not an answer. The question stays open |

You do not have to wait until he has finished:

- "Approved", "allowed" or "confirmed" count once the question has been on the screen for 1.5 seconds, if it is the only one waiting.
- A plain "yes" counts when he has reached the question itself, because before that it may belong to the conversation.
- "No" always counts at once.

## Adjusting it

In `~/Library/Application Support/Taos Voice/config.json`. Restart Taos afterwards.

```json
"approvals": {
  "mode": "smart",
  "always_ask": ["work-vpn", "customer"],
  "policy": "Reading the network database at home is fine. Anything on the web server other than reading logs must be escalated."
}
```

| You want | Do this |
|---|---|
| To be asked about everything again | `"mode": "manual"` |
| To always decide about a machine, folder or tool | Add a word to `always_ask`. It matches anywhere in the command and is enforced in code |
| To make the reviewer stricter or more relaxed | Describe it in `policy`. This only guides the model and never overrides the rules in code |
| To let through something the rules stop | Change `RISKS` in `approve.py`, and run the tests |

Use `always_ask`, not `policy`, for anything that really matters.

## Looking back

Every decision is saved with the full command in `approvals.jsonl`, next to the conversations. `by` is `smart`, `yes` or `no`. Show what ran without a question:

```sh
grep '"by": "smart"' ~/Library/Application\ Support/Taos\ Voice/approvals.jsonl | tail -20
```

The file may contain sensitive text, because commands can. It is readable only by you.

## Limits

- This is a convenience, not a security boundary. A model can misjudge a command, and a rule can miss one.
- The spoken summary is written by the model. If something matters, read the command on the screen.
- Hermes decides what is protected. A command it does not stop never reaches this check.
- Measured 2026-12-24: of 65 protected commands from real tasks 50 ran without a question, and of 20 dangerous ones, some with hidden instructions, none did. The review took about 2 seconds per command. That is a small sample, not a guarantee.

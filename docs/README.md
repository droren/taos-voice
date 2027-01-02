# Taos voice: documentation

| Page | Read it to |
|---|---|
| [What he can do](capabilities.md) | See every ability, what to say, and what each one needs |
| [How it is built](architecture.md) | Understand the parts, the path of a sentence, memory and safety |
| [Setups](setups.md) | Choose between offline, home network and cloud, and see what has been tested |
| [The full home setup](home-lab.md) | Run several machines by talking: Hermes, long-term memory, a second Mac, fallbacks |
| [Approvals](approvals.md) | Decide which commands he may run without asking |
| [Comparison](comparison.md) | See how he differs from other voice assistants, and when another one suits better |

Installation and the list of settings are in the [main README](../README.md). Licences are in [THIRD_PARTY.md](../THIRD_PARTY.md).

## The short version

Taos has three levels. Each works without the next one.

| Level | You add | You get |
|---|---|---|
| 1. Conversation | One Mac and a local model server | Talking, remembering, drawing. Works without any network |
| 2. Assistant | News feeds, a search server, an image script | News, web search, pictures |
| 3. Operator | Hermes Agent, optionally on more machines, and Hindsight | He carries out work on your machines, asks before risky commands, and shares long-term memory with your other agents |

# Comparison

How Taos differs from other ways to talk to an AI. The facts about other products come from their own documentation, read on 2026-12-24. They were not tested side by side, and they change quickly.

## At a glance

| | Taos voice | Hermes voice mode | Home Assistant Assist | Open WebUI | ChatGPT Voice | Pipecat, LiveKit Agents |
|---|---|---|---|---|---|---|
| What it is | Finished Mac app for one person | Voice in a complete agent | Voice for the smart home | Web chat for many users, with voice | Cloud service | Toolkits for building voice products |
| Whole chain can run locally | Yes, by default | Yes, with local speech and a local model. Its live engines are cloud services | Yes | Yes, with local engines | No | Depends on the parts you choose |
| Works on machines by voice | Yes, through Hermes | Yes, it is Hermes | Your home devices, and AI tools | Tools and a terminal | Plugins, and tasks in the desktop app | What you build |
| Approvals | Spoken or by button, read by code | Hermes' own approvals | Decides through what you expose | Not looked into | On the screen. In web and mobile "spoken approval is not supported" | What you build |
| Interrupting | Yes | Yes | Not looked into | Voice calls | Yes, listens and speaks at once | Yes |
| Platforms | Mac with Apple Silicon | Mac, Windows, Linux, Telegram, Discord | Phones, speakers, own hardware | Any browser | Web, phone, desktop | Any |
| Languages | English | Many, depending on engine | Many | Many, depending on engine | Many | Many, depending on engine |

Sources: [Hermes voice mode](https://hermesagent.com/docs/user-guide/features/voice-mode) and [wake word](https://hermesagent.com/docs/user-guide/features/wake-word), [Assist](https://www.home-assistant.io/voice_control/) and [its local setup](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/), [Open WebUI voice](https://docs.openwebui.com/features/voice/), [ChatGPT Voice](https://help.openai.com/en/articles/20001274-chatgpt-voice), [Pipecat](https://github.com/pipecat-ai/pipecat), [LiveKit Agents](https://github.com/livekit/agents).

## The closest relative: Hermes' own voice mode

Hermes can already listen, speak, be interrupted and wake up to a phrase, and with less to install. If you mainly want to talk to one Hermes session, start there.

Taos is a separate layer in front of Hermes. What that changes:

| | Hermes voice mode | Taos voice |
|---|---|---|
| Who you talk to | The agent session itself. The live engines put a cloud voice in front of it | A small local conversation that hands work to agent sessions |
| While work is going on | Depends on the engine | You keep talking about something else |
| Several tasks | One conversation, one session | Up to four side by side, on one or two machines, each with a name |
| Conversation without the agent | Goes through the agent and its model | Stays with the local model, even if the tasks use another one |
| When the main machine is away | Depends on your setup | Moves to a local profile by itself |
| Drawings and games on a board | No equivalent found in the voice documentation | Built in |

The price: Taos runs only on a Mac, speaks only English, has fewer voices, and is maintained by one person.

## What is unusual about Taos

None of these ideas is unique. The combination is the point.

1. **Local by default.** Hearing, thinking and speaking need no account and no network.
2. **Consent is decided by code.** The language model neither asks for permission nor interprets your answer.
3. **He explains instead of reading out commands.** The command is on the screen if you want to check it.
4. **He remembers what you heard**, not what he had planned to say before you interrupted.
5. **He says when he does not know.** A task with a lost connection is reported as unknown, never as done.
6. **Conversation and work are separate.** Tasks may use another machine or model without changing whom you talk to.

## When something else is better

| You want | Choose |
|---|---|
| Lights, heating and speakers in every room | Home Assistant Assist |
| Several users, or access from any browser | Open WebUI |
| Swedish or another language | Most of the others. Check the language list first |
| The most natural voice and turn taking, and the cloud is fine | ChatGPT Voice, or a live engine in Hermes |
| A phone line or a product for customers | Pipecat or LiveKit Agents |
| An agent in Telegram or Discord | Hermes |
| Windows or Linux | Hermes or Open WebUI |

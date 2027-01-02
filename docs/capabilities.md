# What he can do

A feature that is not set up is not offered to the language model, so he does not promise it. "Needs" lists what goes beyond the basic installation.

## Conversation

| Ability | Say or do | Needs |
|---|---|---|
| Start talking | "Taos, ..." After that he listens for 40 seconds after each answer, without his name | |
| Interrupt | Just talk. He stops, and remembers only what you actually heard | |
| Pause him | "Stop", or Esc | |
| End the conversation | "Taos, that will be all" | |
| Answer everything he hears | Turn off the button "By name" | |
| Microphone on or off | Space, or the button. It says "Microphone off" while it is off | |
| Type instead | The text field | |
| Change the voice | The voice menu: four Kokoro voices, three ZONOS3 voices | ZONOS3 is a separate download |
| Only your voice is heard | The "Enrol voice" button, or "Taos, enrol my voice": speak for thirty seconds once | The speaker model, a 26 MB download. The threshold is `speaker.threshold` in the config |

While a drawing or a game is on the screen, the keys belong to it and Space leaves the microphone alone.

## Memory

| Ability | Say | Needs |
|---|---|---|
| Continue after a restart | Nothing, it happens by itself | |
| Write something down for good | "Remember that ..." | |
| Find an earlier conversation | "What did we decide about ...?" | |
| Share memory with other agents | Nothing, it happens after ten quiet minutes | Hindsight |

## Looking things up

| Ability | Say | Needs |
|---|---|---|
| News | "What is in the news?" | Internet. RSS feeds, two are preset |
| Web search | "Search for ..." | Internet. Free services without an account, or a SearXNG server of your own |
| Open a page | "Open the second one" | Only links from results or from you can be opened |
| Status of your home | "How are the servers doing?" | A JSON status address, see [the full home setup](home-lab.md#home-status) |

## Drawing and pictures

Everything is saved in `~/Pictures/Taos`, opens with a double-click and can be found again by voice.

| Ability | Say | Needs |
|---|---|---|
| Charts, diagrams, sketches, web layouts, visualisations, demos, small games | "Draw ...", "Make a small game where ..." | Google Chrome |
| Change it | "Make the bars blue". The old version is kept | Google Chrome |
| Photo-like pictures | "Make a picture of ..." | An image script |
| Screenshot of a program | "Take a screenshot of OpenSCAD", also behind other windows or on another screen. "Chrome, the members page" picks the window by its title. He also describes what he sees | Screen Recording permission |
| Screenshot of a whole screen | "Take a screenshot", "take screen 2" | The same |
| Cut out a part | "Keep only the yellow card" | A model that can see |
| Cover private things | "Cover everything private", "cover the name and the number". Solid boxes, never blur, checked afterwards. Look at the result yourself before you publish it | The same |
| Picture of a web page | "Capture example.com". For a page you are logged in to, ask for the browser window instead | Google Chrome |
| Camera photo | "Take a photo" | A camera helper, not included |
| Find old work | "Find the drawing of ..." | |

Drawings take from half a minute to a few minutes. You can keep talking meanwhile. Up to three drawings and thinking jobs run at once.

## Thinking jobs

"Think this through properly and tell me later: ..." starts a longer analysis or text. It has no tools and sees only what he passes on. With a second Mac it runs there, so the conversation stays fast.

The complete text appears on the screen and is kept. "Save it in my home folder" puts it there as a file; desktop, documents and downloads work too. Nothing is ever replaced. If a text reached the length limit he tells you that it is incomplete.

## Doing things

Needs [Hermes Agent](https://hermes-agent.nousresearch.com).

With a second Mac you can say where a task should run, and he names the machine that really does it. A correction reaches a running task without stopping it. `hermes.notes` in the settings is added to every task: put there what an agent in your home has to know. Volume, loudspeaker and a silent voice are handled at once, without Hermes.

| Ability | Say |
|---|---|
| Give a task | "Ask Hermes to check why the backup failed" |
| Run several at once | Give the next one. Up to four run side by side, each in its own Hermes session |
| Ask how it goes | "What is running?" |
| Follow up | "In the backup task, also check the disk" |
| Stop | "Stop the backup task" |
| Approve or refuse | "Yes", "go ahead", "no", or the buttons. See [approvals](approvals.md) |
| Continue a session from elsewhere | "List my sessions", "open number three" |
| Continue in Hermes later | Open the session `Taos voice: <name>` |

What a task can do is decided by Hermes: its tools, skills, access and rules. Taos adds the voice, the questions and the follow-up.

## What he cannot do

- Speak or understand languages other than English in a dependable way. A few Swedish words are understood as answers to approvals.
- Recognise who is speaking **until you enrol your voice**. After enrolling, your voice is followed through the sound: other people and the television are ignored, and they no longer interrupt him. Loud talk next to you still costs words, and a voice very like yours can pass. Your name for him, "stop" and answers to a question stay open to everyone, so **anyone can still approve a task**. The voice gate is a filter, not a lock: it runs on this Mac and nothing about a voice leaves it.
- Run on iPhone, Windows or Linux, or act as a speaker in another room.
- Control lights and appliances by himself. That goes through a Hermes task with access to your home system.
- Work while the app is closed. Hermes tasks that are already running go on, and he finds them again at the next start.

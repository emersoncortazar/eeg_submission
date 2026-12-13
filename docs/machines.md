# Putting your machine on the board

## The short line (runs on the machine, outside the browser)

Windows, in PowerShell: `irm https://vitals-eeg.netlify.app/w | iex`
Mac or Linux, in Terminal: `curl -sL https://vitals-eeg.netlify.app/m | sh`

It says what it does and asks for a name; typing one is the agreement. It then downloads a small Python, llama.cpp's `llama-server` and
Qwen2.5 0.5B (4-bit), about 550 MB, into one folder, checks each against its published fingerprint, and joins. No account, no Ollama,
no administrator. It runs in that window only; closing the window, or Ctrl-C, leaves. It asks for a join code only if the server needs one.
The scripts are `tools/join.ps1` and `tools/join.sh`. The site build puts them at `/w` and `/m` with the server's address filled in.
Run from an empty folder on one Windows machine: joined in under a minute and answered correctly. Not yet run on a real Mac.

## The quick way: a few seconds, nothing installed

Open the join link, or scan its QR code. Both are on the Desk under Machines. Type whose machine it is and press Join.

The machine is on the board straight away, with the graphics chip its browser reports. It stays while the tab is open and in front, and leaves within 20 seconds of closing it. **From a browser it can run the small training task the desk sends, in its tab. It cannot serve a model**, and it is never offered to a partner. 
**One more click makes it a machine that runs real jobs, still with nothing installed.** On the join page, press
"Let this machine run real jobs". The browser downloads a small model (about 400 MB, once) into its own storage,
tests the machine's speed on its graphics chip, and tells the server it can serve. It can then be offered to a
partner, load for a deal and answer "Try it", all inside the tab. It needs a browser that can use the graphics
chip this way (WebGPU): Chrome and Edge do. The tab must stay open and in front.

The same page also shows the one line below, for running outside the browser with the full model.

## The full way: a machine that runs real jobs

With Ollama and the model already installed (steps 1 below), it is one line. It fetches the agent and runs it.

macOS and Linux:

```
curl -fsSL https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py | python3 - --server <the server's address> --code <the join code> --name "Tin's machine"
```

Windows, in PowerShell:

```
irm https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py | python - --server <the server's address> --code <the join code> --name "Tin's machine"
```

The join page and the Desk show this line with the address and code already filled in. The steps below are the same thing, one at a time.

About ten minutes, most of it one download. You need Python 3.9 or later. Nothing else gets installed by the agent.

## 1. Install Ollama and one model

Ollama is the software that serves a small model on your machine.

| System | How |
|---|---|
| macOS | Download the app from https://ollama.com/download and open it once. |
| Windows | `winget install Ollama.Ollama` |
| Linux | `curl -fsSL https://ollama.com/install.sh | sh` |

Then download the model everyone starts with (1.3 GB):

```
ollama pull llama3.2:1b
```

## 2. Get the agent

It is one file. Either clone the repo, or download just that file:

```
curl -O https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py
```

## 3. Run it

Emerson will send the server's address and the join code in the team chat. Use your own name for the machine.

```
python3 agent.py --server <the server's address> --code <the join code> --name "Tin's machine"
```

You can be on any network, including a phone hotspot. The agent only needs to reach the internet.

On Windows use `python` in place of `python3`. If you cloned the repo, the file is `tools/agent.py`.

**What you should see,** within a minute:

```
This machine: <your chip>, <your memory> GB memory, <your system>
Models ready to serve: llama3.2:1b
Registered as machine 2.
Sending a heartbeat every 5 seconds. Ctrl-C to leave.
llama3.2:1b, short: <a number> tokens a second.
llama3.2:1b, long: <a number> tokens a second.
Speed test done. 2 results sent.
```

Your machine is now on the Board and under Desk, Machines. Leave the window open.

## Keeping it on the board

- **Do not let the machine sleep.** No heartbeat for 20 seconds and it is off the board. Plug it in and turn off sleep for the day. Closing the lid on purpose is part of the demo.
- **Ctrl-C** takes it off cleanly and unloads the model.
- Running the command again with the same name brings the same machine back. It keeps its speed tests and its deals.

## If something is wrong

| You see | Do this |
|---|---|
| `Models ready to serve: none found` | Ollama is not running, or the model is not downloaded. Open Ollama, run `ollama pull llama3.2:1b`, start the agent again. |
| `The server did not accept the join code` | Check `--code` against the one in the team chat, and start again. |
| `Cannot reach the server` | Check the address, including `http://` or `https://`. Check you are online. |
| The chip or memory says `unknown` | That is fine. It reports only what it can find and never guesses. Tell Emerson which system you are on. |
| The speed test seems stuck | The first load of a model can take a minute. The heartbeat carries on meanwhile. |

## What the agent can and cannot do on your machine

- It only calls out to the server. It opens no ports, and the server cannot connect to your machine.
- It serves only models from a short list written inside the file. A job naming anything else is refused.
- It never runs a command, a script or a download that the server sends. The only things a job can do are load, question and unload one of those models.
- It reads your chip name, memory size and operating system, and nothing else.

More models, if your machine has room (optional): `llama3.2:3b`, `qwen2.5:1.5b`, `gemma2:2b`. The agent tests whichever of its listed models you have downloaded.

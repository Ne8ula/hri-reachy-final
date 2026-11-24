# Mission ASTROBOT

ASTROBOT is a cooperative space-science game for teams of three or four. In **Crack the Cosmic Code**, the team classifies pulsar rhythms. In **Find My Home Planet**, it investigates three fictional planets and supports its choice with two matching properties. Both missions now have guided/direct feedback, an unaided transfer question, a helpfulness rating, and trial logging.

## Play both missions on Windows

The installed project environment is `.venv`. Start the child-facing browser game without robot hardware:

```powershell
.venv/Scripts/python.exe astrobot_play.py --text-only --seed 11 --condition guided --team-id TEAM01
```

Open **http://127.0.0.1:8765/** and click **Let's begin** to enable browser audio. The page has large answer buttons, investigation cards, evidence checkboxes, follow-up questions, and ratings. `/facilitator` retains the keyboard/camera console. Do not operate both pages simultaneously during a trial. Browser reload does not replay missed audio; use the replay button during training. A follow-up interrupted by a reload should be abandoned and recorded as incomplete.

For Reachy Mini simulation, start the daemon described below, then omit `--text-only`. The simulator supplies sound and motion; the browser displays the same study state. Logs are saved automatically under `trials/` and are never overwritten. Set a new anonymous `--team-id` and the assigned `--seed` and `--condition` for each team. Restarting creates a new log and marks any unfinished trial as aborted.

See [TESTING.md](TESTING.md) for setup, test commands, pilot design, output definitions, and verified results. The older Mission 1 instructions below also apply to the first part of the two-mission flow.

## Run Mission 1

Try the game in the terminal with Python 3.9 or newer. `--demo` plays three signals. Omit it to play six.

```sh
python3 astrobot.py --demo
```

Use `next` for the next signal, `replay` for the current signal, `replay 2` for a specific signal you have heard, and `help` for a clue. After the last signal, enter `I'm ready to answer`, then type one A, B, or C at each prompt. You can also enter the whole code at once, for example `submit ABC`. Use `quit` to end the session. `--fast` displays pulse intervals immediately for development checks.

### Reachy Mini simulator with physical cards

Install the dependencies in a Python 3.12 virtual environment. Activate the same environment in both terminals below.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install 'reachy-mini[mujoco]==1.10.0' 'opencv-python>=4.7'
```

If `python3.12` is missing from your path, check whether Reachy Mini Control installed it at `~/.local/bin/python3.12` and use that path in the first command.

Start the simulator in one terminal. Keep it open while you play.

```sh
# macOS, with the interactive simulator viewer
mjpython -m reachy_mini.daemon.app.main --sim --no-media --fastapi-host 127.0.0.1 --fastapi-port 8010 --no-preload-datasets

# Headless simulator for development checks
reachy-mini-daemon --sim --headless --no-media --fastapi-host 127.0.0.1 --fastapi-port 8010 --no-preload-datasets
```

In the second terminal, run the game. The simulator uses the computer's speakers and webcam. Camera access must be enabled for the app running Python. Add `--terminal-speech` to read dialogue in the terminal while keeping the beeps and antenna cues.

```sh
python astrobot.py --sim --camera webcam --demo --log trial-01.jsonl
```

1. Print [the QR card deck](mission-1-cards.html) at actual size. The sheet includes six rhythm and command cards and four planet clue cards.
2. Reachy plays three practice rhythms, then the first mystery signal. Hold up **NEXT SIGNAL** to keep going, **REPLAY** to hear it again, or **HELP** for a hint. Remove the card after Reachy responds.
3. After hearing every signal, say **“I’m ready to answer”**. Reachy asks for the answers in order. Hold up one **A**, **B**, or **C** card at each prompt and take it away after Reachy reads back the letter. Reuse the same card for repeated letters.
4. Each accepted scan makes a short chime. Reachy reads back the full code after the last card, then checks it. If you need to revise, replay the signals and say the readiness phrase again. A correct code restores navigation.

For a browser preview, run `python astrobot_play.py` with the simulator running, open `http://127.0.0.1:8765`, then use **Scan cards** and grant the browser camera access. In the three-signal preview, Reachy plays all three mystery signals in order and **REPLAY** repeats the sequence. When Reachy asks whether the team is ready, select **Enable voice input** and allow microphone access. The browser handles speech recognition. You can type the same phrase in the command field. Reachy’s speech and gestures run locally.

The real robot adapter is available for later integration with `--robot --host reachy-mini.local --camera robot`. A local USB daemon uses `--robot --local`. The simulator workflow uses a separate loopback port and verifies the daemon is a simulator before sending motion. [Reachy Mini simulator setup](https://huggingface.co/docs/reachy_mini/en/SDK/quickstart)

### Try an ElevenLabs voice

In ElevenLabs, preview your selected voice with the line “Listen to the gap between beeps.” In **My Voices**, open the voice’s three-dot menu and choose **Copy voice ID**. Create a Text to Speech API key, then enter it in the terminal that runs the game. In macOS zsh, the prompt below hides the key as you paste it.

```zsh
export ELEVENLABS_VOICE_ID='replace-with-your-voice-id'
read -rs 'ELEVENLABS_API_KEY?ElevenLabs API key: '
printf '\n'
export ELEVENLABS_API_KEY
```

With the simulator running, start a new game process using the selected voice.

```sh
python astrobot_play.py --elevenlabs
```

Use `python astrobot.py --sim --demo --elevenlabs` for terminal play, or add `--elevenlabs` to your existing robot command. Include `--sim-port` for the browser console or `--port` for `astrobot.py` if the simulator uses a custom port. The Python process sends Reachy’s dialogue to ElevenLabs and plays the result through the existing audio output. Hints use a slower speech rate. If the service fails, the game switches to local speech for the rest of that session. [ElevenLabs Text to Speech API](https://elevenlabs.io/docs/api-reference/text-to-speech/convert/)

## Game structure

| Step | Player interaction | Implementation |
| --- | --- | --- |
| Welcome | Learn the rescue objective and hear the three practice rhythms. | Implemented in Mission 1. |
| Mission 1 · Crack the Cosmic Code | Classify each signal, show one answer card per prompt, and revise the code with Reachy's feedback. | Implemented with a three- or six-signal session. |
| Mission 2 · Find My Home Planet | Investigate three candidates and choose a planet with two matching evidence properties. | Implemented in `study.py` and `planets.py`; physical props and projection remain untested. |
| Follow-up and results | Answer a new question unaided after each mission; give an optional helpfulness rating. | One-shot assessments, completion screen, JSONL logs, CSV rows, and descriptive JSON summaries implemented. |

The terminal, browser, and camera supply commands to `StudySession` in `study.py`, which wraps the existing `game.py` rhythm engine. `reachy_output.py` handles audio and animation. `kids.html` shows mission status and revealed evidence without serializing hidden answers. The screen can be projected; physical projection has not been checked.

For the planned tabletop setup, place the stationary Reachy at one end of the table with a clear area for showing one card to the camera. Keep projected visuals off the card-reading area. Leave room for three planet props and the four investigation cards for atmosphere, temperature, density, and orbit. The laptop runs both missions, shows the facilitator controls, and powers the projector. The proposal budgets 25–30 minutes for the full game and 5–6 minutes for the condensed testing version. Final scoring is planned around accuracy (60 points), hint use (20), and completion time (20).

## Pilot the feedback comparison

`--condition guided` gives a clue after an incorrect code. `--condition direct` reveals the correct letters for the missed slots. Both conditions allow revision, replay, and optional hints. Seed a shared signal set with `--seed` and write each run to its own `--log` path. Logs mark attempts, replay and help requests, answer disclosure, and how each team completed the mission. Recovery times include time spent hearing feedback and should be interpreted with that in mind.

The primary pilot measure is team accuracy on a new unaided question immediately after each mission. Record which teams received feedback and distinguish revisions without answer disclosure from completions after disclosure. First-attempt accuracy precedes that mission's error feedback. Helpfulness is optional. Both missions use the same assigned condition, so Mission 2 can include carryover from Mission 1; the pilot is descriptive, not a causal learning study.

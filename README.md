# Mission ASTROBOT

ASTROBOT is a cooperative space-science game for teams of three or four. In **Crack the Cosmic Code**, the team classifies pulsar rhythms. In **Find My Home Planet**, it investigates three fictional planets and supports its choice with two matching properties. Both missions now have guided/direct feedback, an unaided transfer question, a helpfulness rating, and trial logging.

## Play both missions on a physical Reachy Mini

Use Reachy Mini Control to connect to the robot, test its speaker, and confirm the head and antennas can move freely. For a **Lite (USB)**, plug in both power and USB and start the hardware daemon in Reachy Mini Control. For a **Wireless** model, power it on, put it on the same network as the laptop, and wake it in Reachy Mini Control. Stop any other app driving the robot. The daemon should be running with media enabled. [Reachy Mini quickstart](https://huggingface.co/docs/reachy_mini/en/SDK/quickstart)

On macOS, set up the project from this directory once. On a Mac with Reachy Mini Control, use `~/.local/bin/python3.12` if `python3.12` is unavailable on your PATH. For a Python SDK install on another platform, see the [Reachy Mini installation guide](https://huggingface.co/docs/reachy_mini/en/SDK/installation).

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Choose the launch command for your robot. For Wireless, replace `ROBOT_IP` with the IP address shown for your unit in Reachy Mini Control. Verify that the selected unit matches the physical robot before starting. `--robot-port` changes the daemon port if needed. On Windows, use `.venv/Scripts/python.exe` in place of `.venv/bin/python`.

```sh
# Reachy Mini Lite via USB
.venv/bin/python astrobot_play.py --robot --local --seed 11 --condition guided --team-id REHEARSAL

# Reachy Mini Wireless over the local network
.venv/bin/python astrobot_play.py --robot --host ROBOT_IP --seed 11 --condition guided --team-id REHEARSAL
```

Open **http://127.0.0.1:8765/** on the laptop and click **Start**. Reachy plays the speech, beeps, and gestures. The laptop shows the controls and clues. Use **Enter code** when the team has agreed on the rhythm code. After each mission, answer the follow-up once and rate or skip to continue. The default plays three signals in sequence. Add `--full` for six signals with a **Next signal** button. For each team, use its assigned `--seed`, `--condition guided` or `--condition direct`, and a new anonymous `--team-id`. Completed and interrupted trial logs are saved in `trials/`.

On launch, Reachy lifts its head to face forward. While the physical game is open, its onboard camera detects a face in view and the robot turns its head toward it while gesturing. The game does not save camera frames. Seat the players in front of Reachy and keep the camera clear.

Use **Game 1** or **Game 2** in the player page header to start a fresh round at the chosen game. **Game 1** continues to Game 2 after the first follow-up and rating. Shortcut runs are saved in the `shortcuts` subdirectory of the log folder.

Add `--skip-mission-1-followup` to go from a correct code to the Mission 1 rating, then directly into Mission 2.

Select **Pause** in the player header or facilitator controls to hold the game. Reachy finishes its current cue, then waits for **Resume**.

In Mission 1, say “I’m ready to answer” when the player page prompts you or select **Enter code**. The physical browser game recognizes the phrase locally using Reachy’s microphone. Audio and transcripts are never saved by the game.

Print the [ten-card QR deck](mission-1-cards.html) at actual size and cut out the cards. The physical browser game automatically scans with Reachy's onboard camera. Hold one card in front of Reachy after the prompt, then lower it after the chime. For the laptop webcam instead, launch the browser game with `--card-camera webcam`, open `/facilitator`, and click **Scan cards**. To use the terminal game with the onboard camera, run the command below. For Wireless, replace `--local` with `--host ROBOT_IP` using the verified address.

```sh
.venv/bin/python astrobot.py --robot --local --camera robot --demo --seed 11 --condition guided --team-id REHEARSAL
```

In the terminal, use `next` or scan **Next Signal** to advance, then type `ready` after the last signal and show A/B/C cards one at a time. In Mission 2, scan investigation cards, scan a planet letter, then type `evidence` and two investigated properties. Type `rate 1` through `rate 5` or `skip` at each rating. For a speech-free hardware check, add `--terminal-speech` to either launcher. The game displays dialogue and Reachy still plays the beeps. Normal dialogue uses macOS `say` or eSpeak and supports optional ElevenLabs speech.

## Play both missions on Windows

The installed project environment is `.venv`. Start the child-facing browser game without robot hardware:

```powershell
.venv/Scripts/python.exe astrobot_play.py --text-only --seed 11 --condition guided --team-id TEAM01
```

Open **http://127.0.0.1:8765/** and click **Start** to enable browser audio. The page has large answer buttons, investigation cards, evidence checkboxes, follow-up questions, and ratings. `/facilitator` retains the keyboard/camera console. Do not operate both pages simultaneously during a trial. Browser reload does not replay missed audio; use the replay button during training. A follow-up interrupted by a reload should be abandoned and recorded as incomplete.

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
3. After hearing every signal, type **`ready`** in the terminal. Reachy asks for the answers in order. Hold up one **A**, **B**, or **C** card at each prompt and take it away after Reachy reads back the letter. Reuse the same card for repeated letters.
4. Each accepted scan makes a short chime. Reachy reads back the full code after the last card, then checks it. If you need to revise, replay the signals and type `ready` again. A correct code restores navigation.

For a browser preview, run `python astrobot_play.py` with the simulator running. Open `http://127.0.0.1:8765/facilitator`, then use **Scan cards** and grant the browser camera access. In the three-signal preview, Reachy plays all three mystery signals in order and **REPLAY** repeats the sequence. To say “I’m ready to answer,” select **Use microphone** and allow microphone access. You can also type `ready` in the command field. Reachy’s speech and gestures run locally.

The simulator workflow uses a separate loopback port and verifies the daemon is a simulator before sending motion. [Reachy Mini simulator setup](https://huggingface.co/docs/reachy_mini/en/SDK/quickstart)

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

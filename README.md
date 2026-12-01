# Mission ASTROBOT

ASTROBOT is a cooperative space-science game for teams of three or four. In round one, find the planet Astrobot is visiting. In round two, identify Astrobot’s home planet. Each flight deals six distinct worlds from a catalog of twelve.

The [projector screenshots](ASTROBOT%20Child%20Screens.zip), [PC controller preview](artifacts/screenshots/facilitator.png), and [printable five-card deck](card-jpegs/ASTROBOT%20Five%20Cards.pdf) accompany this release.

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

Open the [PC controller](http://127.0.0.1:8765/controller) and choose **Open projector**. Move the new window to the extended projector display and press F11 for full screen. On the PC, enter a crew name and select **Start flight**. Reachy tells each story while the laptop displays three named planet cards. For each team, use its assigned seed and feedback condition. Completed and interrupted trial logs are saved in the log directory.

On launch, Reachy lifts its head to face forward. While the physical game is open, its onboard camera detects a face in view and the robot turns its head toward it while gesturing. The game does not save camera frames. Seat the players in front of Reachy and keep the camera clear.

Before each round, the player shows a three-step guide. A bar fills over seven seconds on each slide. The guide advances automatically, then Astrobot begins the story. **Back** and **Next** open a slide with a fresh timer. **Start round** begins the story early. Refreshing follows the same timer, and tutorial time is free.

Compare each world’s atmosphere, temperature, density, and orbit with what happens in the story. Students show the corresponding QR card. The operator can also select A, B, or C on the PC controller. The selected planet pops up in green for a match or dark blue with a clue for another try. **Hint** reveals one property at a time. **Listen Again** replays the current round’s opening. A correct choice earns points and advances the flight. Each round has its own four hints.

The game reads the [SQLite catalog](assets/planets/catalog.sqlite3) and serves twelve original GLB models and matching stills locally. The [model builder](scripts/build_planet_models.py) generates the meshes, painted surfaces, and rings. Each card frames its world individually, so apparent sizes and spin speeds are illustrative. [Model gallery](artifacts/screenshots/planet-models.jpg) · [Viewer license](assets/viewer/LICENSE)

The [catalog source](assets/planets/catalog.sql) contains the stories, hints, and facts. Giant-planet temperatures refer to the one-bar pressure level. Dwarf-planet cards distinguish measured values, estimates, and limits. For Haumea and Makemake the temperature clue describes which ices survive there. [JPL physical parameters](https://ssd.jpl.nasa.gov/planets/phys_par.html) · [NASA temperatures](https://science.nasa.gov/resource/solar-system-temperatures/) · [Ceres surface temperature](https://www.aanda.org/articles/aa/pdf/2020/01/aa36607-19.pdf) · [Eris](https://science.nasa.gov/dwarf-planets/eris/) · [Haumea occultation measurements](https://www.nature.com/articles/nature24051) · [Webb observations of Makemake](https://arxiv.org/abs/2509.06772)

The welcome screen shows Saturn and its rings. The planets turn automatically. Each opening story describes an experience on the planet. Exact measurements appear on the cards and in hints. The player respects the device’s reduced-motion setting.

### Teams, points, and the session leaderboard

Enter a team nickname before starting, or leave it blank for a numbered crew. Each mission starts with **60 completion points**, plus up to **20 discovery points** and **20 pace points**. Each wrong planet choice reduces that round’s award by one point, down to zero. Students see the points they earned when they identify the planet. The discovery bonus is rounded from `20 / (1 + hints / 2)`. The pace bonus is rounded from `20 / (1 + decision seconds / 90)`. Only time while players can act counts. Replays are free, and the decision timer pauses while Astrobot speaks or the facilitator pauses the game. The robot and keyboard launchers use the same scoring rules.

At the finish, select **Next team**. The session board retains each flight, including points already earned on interrupted runs. Completed flights rank first, ties share their place, and the planet-only shortcut has its own standings. A full flight can earn **200 points**. A planet-only flight can earn **100**.

The launcher prints its session ID, which also appears on the facilitator screen. Standings are saved in `scoreboard.sqlite3` beside the trial logs. Pass the same `--session-id` and log directory to continue a session after closing the app. A fresh launch without a session ID starts a new board. For example, add `--session-id astronomy-club` to the usual launch command.

Select **Pause** on the PC controller to hold the game. Reachy finishes its current cue, then waits for **Resume**.

The letter cards work as soon as Astrobot finishes speaking.

Print the [one-page Letter PDF](card-jpegs/ASTROBOT%20Five%20Cards.pdf) at actual size. For A4, print the [card sheet](mission-1-cards.html) in portrait. You can also use the [five individual JPEGs](card-jpegs/ASTROBOT%20Five%20QR%20Cards.zip). The physical browser game automatically scans with Reachy's onboard camera. Hold the card in front of Reachy and lower it after the chime. Wait for Astrobot to finish before showing the next card. For the laptop webcam, launch the browser game with `--card-camera webcam`, open `/controller`, and click **Scan cards**. To use the terminal game with the onboard camera, run the command below. For Wireless, replace `--local` with `--host ROBOT_IP` using the verified address.

```sh
.venv/bin/python astrobot.py --robot --local --camera robot --seed 11 --condition guided --team-id REHEARSAL
```

In the terminal, enter a letter, `help`, or `replay`. Normal robot dialogue supports local speech and optional ElevenLabs speech.

## Play both missions on Windows

The installed project environment is `.venv`. Start the child-facing browser game without robot hardware:

```powershell
.venv/Scripts/python.exe astrobot_play.py --text-only --seed 11 --condition guided --team-id TEAM01
```

Open the [PC controller](http://127.0.0.1:8765/controller), select **Open projector**, then **Start flight**. The [student display](http://127.0.0.1:8765/projector) follows the same game automatically. The controller handles the five cards, pause, restart, and optional webcam.

For Reachy Mini simulation, start the daemon described below, then omit `--text-only`. The simulator supplies sound and motion; the browser displays the same study state. Logs are saved automatically under `trials/` and are never overwritten. Set a new anonymous `--team-id` and the assigned `--seed` and `--condition` for each team. Restarting creates a new log and marks any unfinished trial as aborted.

See [TESTING.md](TESTING.md) for setup, test commands, pilot design, and log analysis. For a terminal flight, run `python astrobot.py`.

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

In the second terminal, run the game. The simulator uses the computer's speakers and webcam. Camera access must be enabled for the app running Python. Add `--terminal-speech` to read dialogue in the terminal while keeping the feedback gestures.

```sh
python astrobot.py --sim --camera webcam --log trial-01.jsonl
```

1. Print [the five game cards](mission-1-cards.html) at actual size.
2. Listen to the story and compare the three cards. Show A, B, or C to identify the world. Lower each card after the chime.
3. Repeat with the three new worlds to identify Astrobot’s home.

For webcam input in the browser, open `/controller`, select **Scan cards**, and grant camera access.

The simulator workflow uses a separate loopback port and verifies the daemon is a simulator before sending motion. [Reachy Mini simulator setup](https://huggingface.co/docs/reachy_mini/en/SDK/quickstart)

### Try an ElevenLabs voice

In ElevenLabs, preview your selected voice with the line “Can you find the planet I’m on?” In **My Voices**, open the voice’s three-dot menu and choose **Copy voice ID**. Create a Text to Speech API key, then enter it in the terminal that runs the game. In macOS zsh, the prompt below hides the key as you paste it.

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

Use `python astrobot.py --sim --elevenlabs` for terminal play, or add `--elevenlabs` to your existing robot command. Include `--sim-port` for the browser console or `--port` for `astrobot.py` if the simulator uses a custom port. The Python process sends Reachy’s dialogue to ElevenLabs and plays the result through the existing audio output. Hints use a slower speech rate. If the service fails, the game switches to local speech for the rest of that session. [ElevenLabs Text to Speech API](https://elevenlabs.io/docs/api-reference/text-to-speech/convert/)

## Game structure

The terminal, browser, and camera send commands to `StudySession`. The session deals both rounds up front and records each answer, hint, replay, and award separately. The player only receives the current round’s cards and story.

## Pilot the feedback comparison

`--condition guided` asks the crew to compare clues after a miss. `--condition direct` reveals the correct world. Match flights with `--seed` and save each run to its own log.

The original pilot design and simulation evidence are documented in [TESTING.md](TESTING.md). The current game logs first-choice accuracy and retries for each planet round.

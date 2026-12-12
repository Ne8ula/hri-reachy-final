# Mission ASTROBOT · Final prototype

**Approved classroom version · December 2, 2026.** Both rounds share one five-minute extraction timer. The [release checksum](release/ASTROBOT-Mac.zip.sha256) identifies the approved Mac download.

ASTROBOT is a cooperative space-science game for teams of three or four. In round one, find the planet Astrobot is visiting. In round two, identify Astrobot’s home planet. Each flight deals six distinct worlds from a catalog of twelve.

## Run the final build on a Mac

Extract [ASTROBOT for Mac](release/ASTROBOT-Mac.zip) on an Apple silicon Mac with macOS 15 or later. Leave the extracted folder together. Wake the physical robot in Reachy Mini Control with media enabled, then double-click **Start ASTROBOT.command**. Press Return for Lite over USB or enter the Wireless robot’s address. The controller opens after the robot connects.

The ZIP includes Python 3.12, the Reachy SDK, all 62 recorded lines, the planet models, and the printable cards. First launch installs the bundled dependencies offline in the user’s Library. The game opens a guided two-round flight. Select **Next team** on the controller to deal another set. The packaging script is [scripts/build_mac_release.py](scripts/build_mac_release.py).

The [projector screenshots](ASTROBOT%20Child%20Screens.zip), [PC controller preview](artifacts/screenshots/facilitator.png), and [printable five-card deck](card-jpegs/ASTROBOT%20Five%20Cards.pdf) accompany this release.

## Offline voice

The robot, simulator, and spoken terminal game play the Eleven v4 WAV files in [assets/voice](assets/voice/). Each line is a complete take from Astrobot’s greeting voice, using the same “warm, calm, conversational” direction. A checkout that includes this folder can speak immediately without an API key or an internet connection. The Wireless robot still needs its local connection to the game computer.

The [dialogue index](assets/voice/manifest.json) pairs each line with its recording. Each round has an opening, four ordered hints, and a celebration for its target world. The library covers guided and direct feedback for all four sets. Replays use the same story recording.

To verify every game line and audio checksum offline, run `python generate_voice.py --check`. To change the voice or update dialogue, put `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` in the Git-ignored `astrobot-voice.toml` beside `astrobot.py` as quoted strings. Run `python generate_voice.py --plan` for a count, then `python generate_voice.py` to build the library. The builder reuses completed recordings in `.cache/voice/` if interrupted. Include the generated WAVs and manifest when sharing the game.

## Game audio

Connect or mirror the projector before starting the flight. On the Mac, open **System Settings → Sound → Output** and select the projector if it has speakers, or **MacBook Speakers** to play classroom audio from the laptop. [Apple’s sound output guide](https://support.apple.com/guide/mac-help/mchlp2256/mac)

- **MacBook or projector speakers** play “Arcade Adventure,” the radio sweep that opens each round, the hint ping, the correct and retry tones, and the final homecoming chime. The music dips during speech and fades out on pause or at the end of a flight.
- **Reachy’s speaker** plays the QR scan tick and all spoken lines, including instructions, stories, hints, and replays. To check both speakers, show the **Hint** card during a round. Listen for the tick at Reachy, the ping from the room speakers, then the spoken clue at Reachy.

With no physical robot, the game computer plays all enabled audio. The controller’s **Music** and **Sound effects** buttons mute the soundtrack and effects independently of dialogue. Either launcher accepts `--no-music` and `--no-sfx`. Run `python generate_sfx.py` to generate missing effects using the same local ElevenLabs configuration. [Correct pop](assets/sfx/correct.wav) · [Retry cue](assets/sfx/retry.wav) · [Homecoming chime](assets/sfx/complete.wav)

The design pairs short, distinct sounds with visible game events. Frequent actions get the quietest cues, and each clue waits for its cue to finish before the voice begins. [Apple's Designing Sound session](https://developer.apple.com/videos/play/wwdc2017/803/) · [Xbox audio accessibility guidelines](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/105)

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

To open the controller on a phone, add `--lan` to the launch command and connect the phone to the same local network as the game computer. On a Mac, `ipconfig getifaddr en0` usually shows its Wi-Fi address. Open `http://MAC_WIFI_IP:8765/controller` on the phone, replacing `MAC_WIFI_IP` with that address. Use `/projector` for the student display. The Mac keeps running the game and robot connection. LAN mode makes the controller available to other devices on that network; without `--lan`, access is limited to the game computer.

On launch, Reachy lifts its head to face forward. While the physical game is open, its onboard camera detects a face in view and the robot turns its head toward it while gesturing. The game does not save camera frames. Seat the players in front of Reachy and keep the camera clear.

**Start flight** opens the student projector or brings its existing window forward. The first guide appears while Astrobot says hello. Round two opens directly after Reachy celebrates the first answer. Astrobot reads each of the three instructions aloud. The slide advances when its recording ends. Pausing finishes the current line, and resuming repeats that slide. Text-only mode leaves each caption on screen until the operator selects **Next** or **Start round**. Guide time is excluded from scoring.

Compare each world’s atmosphere, temperature, density, and orbit with what happens in the story. Students show the corresponding QR card. The operator can also select A, B, or C on the PC controller. The selected planet pops up in green for a match or dark blue with a clue for another try. **Hint** plays the next clue. **Listen Again** replays the current round’s opening. A correct choice earns points and advances the flight. Each round has its own four hints.

The game reads the [SQLite catalog](assets/planets/catalog.sqlite3) and serves twelve original GLB models and matching stills locally. The [model builder](scripts/build_planet_models.py) generates the meshes, painted surfaces, and rings. Each card frames its world individually, so apparent sizes and spin speeds are illustrative. [Model gallery](artifacts/screenshots/planet-models.jpg) · [Viewer license](assets/viewer/LICENSE)

The [student card and clue text](planet_readings.py) supplies the stories, hints, and card facts. Students compare descriptions such as “Hot days, icy nights” on Mercury and “Hot day and night” on Venus. All four giant planets have freezing clouds, so students need another detail to tell them apart. The [catalog source](assets/planets/catalog.sql) supplies the measurements behind the cards. [JPL physical parameters](https://ssd.jpl.nasa.gov/planets/phys_par.html) · [NASA temperatures](https://science.nasa.gov/resource/solar-system-temperatures/) · [Ceres surface temperature](https://www.aanda.org/articles/aa/pdf/2020/01/aa36607-19.pdf) · [Eris](https://science.nasa.gov/dwarf-planets/eris/) · [Haumea occultation measurements](https://www.nature.com/articles/nature24051) · [Webb observations of Makemake](https://arxiv.org/abs/2509.06772)

The welcome screen shows Saturn and its rings. The opening leaves all three cards in play. Exactly two still fit after the first two hints together. Hint three singles out the target, and hint four confirms the length of its year. The cards describe density through familiar materials, and year lengths use Earth days or years. The projector’s **Did you know?** prompt cycles through seven one-sentence facts about density, orbits, atmospheres, and temperature, changing every 10 seconds. The player respects the device’s reduced-motion setting.

### The four classroom flights

The projector and controller share one **5:00 countdown** for both rounds. The launch briefing tells the crew how long they have to extract Astrobot before supplies run out. The clock starts at launch, includes narration, and pauses when the facilitator pauses the flight. Three short pings from the classroom speakers mark 10, 6, and 2 seconds remaining.

If time runs out, a nearby medical ship intercepts the crew’s signals and safely evacuates Astrobot. Points from completed rounds stay on the leaderboard. Select **Next team** for a fresh flight.

**Facilitator answer key.** Cards are listed in A, B, C order.

| Set | Visiting round | Home round |
|---|---|---|
| 1 | **Haumea**, Ceres, Mercury | **Makemake**, Venus, Jupiter |
| 2 | Mercury, **Venus**, Eris | Ceres, Saturn, **Pluto** |
| 3 | Neptune, **Jupiter**, Mars | Mercury, Pluto, **Ceres** |
| 4 | Uranus, **Neptune**, Venus | Mars, Haumea, **Mercury** |

Each group of four crews in the same session receives all four sets in random order. The last set of one group cannot be the first of the next. The scoreboard remembers dealt sets when you reopen that session. Practice shortcuts leave the crew rotation in place.

### Teams, points, and the session leaderboard

Enter a team nickname before starting, or leave it blank for a numbered crew. Each mission starts with **60 completion points**, plus up to **20 discovery points** and **20 pace points**. If a crew chooses another world that fits every clue heard so far, Astrobot acknowledges the choice and gives the next scheduled hint for free. Only a choice the evidence already rules out costs one point. A round’s award can reach zero. Students see the points they earned when they identify the planet. The discovery bonus is rounded from `20 / (1 + hints / 2)`. The pace bonus is rounded from `20 / (1 + decision seconds / 90)`. Only time while players can act counts. Replays are free, and the decision timer pauses while Astrobot speaks or the facilitator pauses the game. The terminal and browser share these awards.

At the finish, select **Next team**. The session board retains each flight, including points already earned on interrupted runs. Completed flights rank first, ties share their place, and the planet-only shortcut has its own standings. A full flight can earn **200 points**. A planet-only flight can earn **100**.

The launcher prints its session ID, which also appears on the facilitator screen. Standings are saved in `scoreboard.sqlite3` beside the trial logs. Pass the same `--session-id` and log directory to continue a session after closing the app. A fresh launch without a session ID starts a new board. For example, add `--session-id astronomy-club` to the usual launch command.

Select **Pause** on the PC controller to hold the game. Reachy finishes its current cue, then waits for **Resume**.

The letter cards work as soon as Astrobot finishes speaking.

Print the [one-page Letter PDF](card-jpegs/ASTROBOT%20Five%20Cards.pdf) at actual size. For A4, print the [card sheet](mission-1-cards.html) in portrait. You can also use the [five individual JPEGs](card-jpegs/ASTROBOT%20Five%20QR%20Cards.zip). The physical browser game automatically scans with Reachy's onboard camera. Hold the card in front of Reachy and lower it after the chime. Wait for Astrobot to finish before showing the next card. For the laptop webcam, launch the browser game with `--card-camera webcam`, open `/controller`, and click **Scan cards**. To use the terminal game with the onboard camera, run the command below. For Wireless, replace `--local` with `--host ROBOT_IP` using the verified address.

```sh
.venv/bin/python astrobot.py --robot --local --camera robot --seed 11 --condition guided --team-id REHEARSAL
```

In the terminal, enter a letter, `help`, or `replay`.

The cards retain their illustrated headers and cream backgrounds. Larger dark navy vector QR codes have transparent backgrounds and a four-module clear margin over the solid cream card. Keep that margin clear when printing or cutting. To regenerate the JPEGs, ZIP, Letter PDF, [A4 PDF](artifacts/ASTROBOT%20QR%20Cards.pdf), and preview after editing `mission-1-cards.html`, run `node scripts/export_cards.cjs` with the project's Playwright dependency, Google Chrome, and Python 3 installed.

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

## Game structure

The terminal, browser, and camera send commands to `StudySession`. The session deals both rounds up front and records each answer, hint, replay, and award separately. The player only receives the current round’s cards and story.

## Pilot the feedback comparison

`--condition guided` asks the crew to compare clues after a miss. `--condition direct` reveals the correct world. Match flights with `--seed` and save each run to its own log.

The original pilot design and simulation evidence are documented in [TESTING.md](TESTING.md). The current game logs first-choice accuracy and retries for each planet round.

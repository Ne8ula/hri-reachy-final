# ASTROBOT testing and pilot

Both missions run through `StudySession`. The player screen is `kids.html` and `player.html` is the facilitator console. `game.py` retains the rhythm rules, `planets.py` contains Solar System clue data, and `study.py` implements Mission 2, the optional rhythm follow-up, and trial logs. No paid API is required.

## Setup and execution

Windows PowerShell, from this repository:

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
.venv/Scripts/python.exe -m unittest discover -s tests -v
.venv/Scripts/python.exe simulate_pilot.py --output artifacts/my-new-pilot
.venv/Scripts/python.exe analyze_trials.py artifacts/my-new-pilot/logs --output artifacts/my-analysis
```

Use a new directory for each simulation run. Existing logs and batch directories are protected against overwrite. Runtime folders `.venv` and `.cache` are ignored by Git. The basic game, trial logger, and batch simulation use the Python standard library; QR tests and MuJoCo require the dependencies above.

Start MuJoCo in a separate PowerShell terminal:

```powershell
.venv/Scripts/python.exe -m reachy_mini.daemon.app.main --sim --headless --no-media --fastapi-host 127.0.0.1 --fastapi-port 8010 --no-preload-datasets
```

Then exercise both missions in each feedback condition:

```powershell
.venv/Scripts/python.exe -X utf8 test_mujoco.py --output artifacts/my-new-mujoco-check
```

This integration check uses the actual SDK, production pulse and feedback motions, and finite joint-state samples. Speech gestures are shortened to 0.15 seconds; speech synthesis is disabled. It is not a full-duration usability test. The daemon guard verifies MuJoCo is running before sending commands. It never connects to physical hardware.

For children, start the game and open http://127.0.0.1:8765/:

```powershell
.venv/Scripts/python.exe astrobot_play.py --text-only --condition guided --seed 11 --team-id TEAM01
```

Omit `--text-only` to use the running MuJoCo daemon for output. Use `--condition direct` for the matched team. The assigned condition applies to both missions. Stop the server before changing team IDs or conditions. `--full` uses six rhythms instead of three. The terminal alternative is:

```powershell
.venv/Scripts/python.exe astrobot.py --demo --seed 11 --condition guided --team-id TEAM01 --log trials/TEAM01.jsonl
```

In Mission 2, select **Ask for a Clue**, type `help`, or show the [Hint card](hint-card.html) to reveal one property for all three planets. The order is shuffled per seed. Lower the card after the chime and wait for the clue before reusing it. **Hear it Again** repeats the last clue without revealing another topic. Choose a planet on the player screen or type `choose A` using the team's letter.

The three planets use one-word categories based on measured Solar System properties. Exactly one matches the home profile. The correct choice finishes Mission 2 and triggers spoken congratulations.

## Historical pilot performed in simulation

We ran 24 scripted trials: 3 seeds (11, 22, 33) × 4 scenarios × 2 feedback conditions. Conditions receive identical puzzles and scripted behavior. The scenarios are first-attempt success, recovery after a mistake, repeated mistakes with deliberately wrong transfer answers, and an intentional stop before the second transfer answer. Each command advances a virtual clock by two seconds. These times are fixtures, not children's performance.

The batch completed 48 of 48 mission runs. Eighteen complete trial assessments and six intentionally incomplete assessments were expected. For **each condition**, Mission 1 records 9/12 correct scripted follow-ups; Mission 2 records 6/9 correct, with 3 missing. Equal condition results follow from the identical scripts and demonstrate no learning advantage. Nine trials per condition receive feedback in each mission; guided feedback discloses no answer, while direct feedback discloses it in those nine. Simulated helpfulness ratings are skipped.

Evidence is in `artifacts/pilot-verified/`: `logs/`, `missions.csv`, `summary.json`, and a manifest with source and log hashes. `artifacts/mujoco-final/receipt.json` records the two real MuJoCo integration runs. `artifacts/screenshots/receipt.json` records the browser checks and captured views. An initial MuJoCo attempt failed on a Windows console glyph; the pulse indicator was changed to ASCII before the passing runs. Earlier run folders are retained as development evidence.

## Small human pilot to run next

Proposed, not yet performed: six teams of three or four children, with three teams per feedback condition. Randomly assign one team in each matched seed pair to guided feedback and the other to direct feedback. Each team plays Mission 1 then Mission 2 once. Keep presentation mode, volume, facilitator wording, puzzles, and display setup identical. Use the three-signal version; measure the actual duration before claiming the proposed 5–6 minute budget is feasible.

After each mission, the team agrees on one unaided answer, then optionally rates helpfulness from 1 to 5. This is a **team-level** measure; do not count each child as an independent observation. Record technical interruptions and incomplete trials. Do not exclude teams merely because they got everything right without feedback. Report all-team outcomes and the feedback-exposed subset with their denominators. Compare descriptively; a single transfer item and a small convenience pilot cannot establish improved learning. Mission 2 results may carry over effects of the prior mission.

## Logs and analysis

`TrialLog` assigns a unique ID and records anonymous team code, seed, condition, mode, scenario, UTC start, schema version, and ordered events. The logs track attempts, correct counts, hints, replays, disclosure, completion, and recovery time. The optional Mission 1 follow-up records its answer. Browser resets and handled interruptions create abort events. An abrupt process kill may leave an incomplete log without an abort marker.

`analyze_trials.py` emits one CSV row per trial and mission. First-attempt rhythm accuracy is correct slots divided by signal count; planet accuracy is a binary correct choice. Follow-up accuracy uses only answered questions and reports missing questions separately. Summaries separate mode, presentation, signal count, condition, and mission, and include the feedback-exposed subset. A missing rating never becomes zero. Duplicate IDs, corrupt sequences, and inconsistent metadata are rejected. Recovery timing includes feedback playback; synthetic timing must not be used as participant evidence. Keep real-team logs separate from automated fixtures, and use `--scripted` when driving the browser automatically.

Browser regression and screenshots (requires Node, Playwright, and Edge):

```powershell
npm install
# Terminal 1
.venv/Scripts/python.exe astrobot_play.py --text-only --scripted --seed 11 --team-id SIM-BROWSER --log-dir artifacts/browser-fixtures
# Terminal 2
npm run test:browser
```

The browser script expects a fresh ready screen on port 8765. It tests the automatic handoff between missions, mistake recovery, named planets, direct selection, completion, restart, JavaScript errors, and layout at 390px. It captures the player pages and exercises browser audio scheduling.

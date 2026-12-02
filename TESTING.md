# ASTROBOT testing and pilot

Both planet rounds run through `StudySession`. The read-only projector uses `kids.html` at `/projector`. The PC controller uses `player.html` at `/controller`. Both connect to one PlayerSession. The twelve-world catalog and round deals are read by `planets.py`.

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

This integration check uses the actual SDK, production feedback motions, and finite joint-state samples. Speech gestures are shortened to 0.15 seconds; speech synthesis is disabled. It is not a full-duration usability test. The daemon guard verifies MuJoCo is running before sending commands. It never connects to physical hardware.

For children, start the game and open http://127.0.0.1:8765/:

```powershell
.venv/Scripts/python.exe astrobot_play.py --text-only --condition guided --seed 11 --team-id TEAM01
```

Omit `--text-only` to use the running MuJoCo daemon for output. Use `--condition direct` for the matched team. The assigned condition applies to both missions. Stop the server before changing team IDs or conditions. For a silent terminal test, run the following command.

```powershell
.venv/Scripts/python.exe astrobot.py --terminal-speech --seed 11 --condition guided --team-id TEAM01 --log trials/TEAM01.jsonl
```

In each round, confirm that all three named planets and all twelve fact values appear as the story starts. Show **Hint** four times, lowering it after each chime. After the first two hints together, exactly two cards should fit. The third hint identifies one card, and the fourth confirms its year. **Listen Again** returns to the opening story at any point. Submit one answer using A, B, or C on the PC controller or in the [five-card deck](mission-1-cards.html). The first correct choice deals three fresh worlds. The second opens the session leaderboard.

## Historical pilot performed in simulation

We ran 24 scripted trials: 3 seeds (11, 22, 33) × 4 scenarios × 2 feedback conditions. Conditions receive identical puzzles and scripted behavior. The scenarios are first-attempt success, recovery after a mistake, repeated mistakes with deliberately wrong transfer answers, and an intentional stop before the second transfer answer. Each command advances a virtual clock by two seconds. These times are fixtures, not children's performance.

The batch completed 48 of 48 mission runs. Eighteen complete trial assessments and six intentionally incomplete assessments were expected. For **each condition**, Mission 1 records 9/12 correct scripted follow-ups; Mission 2 records 6/9 correct, with 3 missing. Equal condition results follow from the identical scripts and demonstrate no learning advantage. Nine trials per condition receive feedback in each mission; guided feedback discloses no answer, while direct feedback discloses it in those nine. Simulated helpfulness ratings are skipped.

Evidence is in `artifacts/pilot-verified/`: `logs/`, `missions.csv`, `summary.json`, and a manifest with source and log hashes. `artifacts/mujoco-final/receipt.json` records the two real MuJoCo integration runs. `artifacts/screenshots/receipt.json` records the browser checks and captured views. An initial MuJoCo attempt failed on a Windows console glyph; the pulse indicator was changed to ASCII before the passing runs. Earlier run folders are retained as development evidence.

## Historical human pilot proposal

Proposed, not yet performed: six teams of three or four children, with three teams per feedback condition. Randomly assign one team in each matched seed pair to guided feedback and the other to direct feedback. Each team plays Mission 1 then Mission 2 once. Keep presentation mode, volume, facilitator wording, puzzles, and display setup identical. Use the three-signal version; measure the actual duration before claiming the proposed 5–6 minute budget is feasible.

After each mission, the team agrees on one unaided answer, then optionally rates helpfulness from 1 to 5. This is a **team-level** measure; do not count each child as an independent observation. Record technical interruptions and incomplete trials. Do not exclude teams merely because they got everything right without feedback. Report all-team outcomes and the feedback-exposed subset with their denominators. Compare descriptively; a single transfer item and a small convenience pilot cannot establish improved learning. Mission 2 results may carry over effects of the prior mission.

## Logs and analysis

`TrialLog` assigns a unique ID and records anonymous team code, seed, condition, mode, scenario, UTC start, schema version, and ordered events. The logs track attempts, correct counts, hints, replays, disclosure, completion, and recovery time. The analyzer also reads follow-up answers in archived rhythm trials. Browser resets and handled interruptions create abort events. An abrupt process kill may leave an incomplete log without an abort marker.

`analyze_trials.py` emits one CSV row per trial and mission. Each planet round records a correct or incorrect first choice. Archived rhythm accuracy uses correct slots divided by signal count. Follow-up accuracy uses only answered questions and reports missing questions separately. Summaries separate mode, presentation, signal count, condition, and mission, and include the feedback-exposed subset. A missing rating never becomes zero. Duplicate IDs, corrupt sequences, and inconsistent metadata are rejected. Recovery timing includes feedback playback; synthetic timing must not be used as participant evidence. Keep real-team logs separate from automated fixtures, and use `--scripted` when driving the browser automatically.

Browser regression and screenshots (requires Node, Playwright, and Edge):

```powershell
npm install
# Terminal 1
.venv/Scripts/python.exe astrobot_play.py --text-only --scripted --seed 11 --team-id SIM-BROWSER --log-dir artifacts/browser-fixtures
# Terminal 2
npm run test:browser
```

The browser script expects a fresh ready screen on port 8765. It tests the automatic handoff between missions, mistake recovery, automatic planet rotation, two teams on one session leaderboard, twelve facts, QR card inputs, opening-story replay after hints, direct selection, completion, restart, JavaScript errors, and layout at 390px. It opens the projector from the controller, checks pause and resume, tests both selection colors and the comparison clue, and captures both windows.

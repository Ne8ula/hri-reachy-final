"""Exercise both missions against a real headless MuJoCo daemon, without paid TTS.

Speech gestures are shortened for this integration check. Pulsar timings and
feedback motions use the production output adapter unchanged.
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from reachy_mini import ReachyMini

from game import Emotion, Stage
from reachy_output import ReachyOutput, _check_simulator
from simulate_pilot import SimulationClock, scripted_trial
from study import StudySession, TrialLog


class SmokeOutput(ReachyOutput):
    def __init__(self, mini):
        super().__init__(mini, sim=True, speech=False)
        self.speech_events = self.pulse_events = self.feedback_events = 0
        self.samples = []

    def sample(self):
        head, antennas = self.mini.get_current_joint_positions()
        values = np.array([*head, *antennas], dtype=float)
        if not np.isfinite(values).all():
            raise AssertionError("Non-finite simulator joints")
        self.samples.append(values.tolist())

    def speak(self, text, emotion=Emotion.NEUTRAL):
        self.speech_events += 1
        self._express(emotion, .15)
        self.sample()

    def signal(self, interval, pulses):
        self.pulse_events += 1
        super().signal(interval, pulses)
        self.sample()

    def feedback(self, correct):
        self.feedback_events += 1
        super().feedback(correct)
        self.sample()


def run(port, output):
    output.mkdir(parents=True, exist_ok=False)
    _check_simulator(port)
    start = time.monotonic()
    results = []
    with ReachyMini(host="localhost", port=port, connection_mode="localhost_only",
                   spawn_daemon=False, media_backend="no_media") as mini:
        for condition in ("guided", "direct"):
            adapter = SmokeOutput(mini)
            head, antennas, yaw = adapter._rest_pose()
            mini.goto_target(head=head, antennas=antennas, body_yaw=yaw, duration=.5)
            with TrialLog(output/f"{condition}.jsonl", condition=condition, seed=11, mode="mujoco",
                          team_id="SIM-MUJOCO", scenario="accelerated_motion_smoke") as log:
                clock = SimulationClock()
                session = StudySession(condition=condition, seed=11, record=log.record, clock=clock)
                try:
                    scripted_trial(session, "recover", clock, adapter)
                except BaseException:
                    session.end("integration_check_failed")
                    raise
                if session.stage != Stage.RESULTS:
                    raise AssertionError("Trial did not finish")
            time.sleep(.5)
            pose = np.array(mini.get_current_head_pose())
            rest_delta = float(np.max(np.abs(pose - np.array(head))))
            if not np.isfinite(pose).all() or rest_delta > .15:
                raise AssertionError(f"Rest pose failed: max matrix difference {rest_delta}")
            values = np.array(adapter.samples)
            results.append(dict(condition=condition, completed=True,
                speech_gestures=adapter.speech_events, pulse_sequences=adapter.pulse_events,
                feedback_motions=adapter.feedback_events, finite_joint_samples=len(adapter.samples),
                max_joint_range_radians=float(np.ptp(values,axis=0).max()), rest_pose_max_difference=rest_delta))
    receipt = dict(utc=datetime.now(timezone.utc).isoformat(), daemon_port=port,
        simulator="Reachy Mini 1.10.0 / MuJoCo", conditions=results,
        elapsed_wall_seconds=round(time.monotonic()-start,2),
        limits="No physical robot, camera, microphone, children, or paid speech. Speech gestures shortened to 0.15 s. "
               "Pulses and feedback use production adapter. Trial clock is synthetic; wall runtime reported separately. "
               "Windows sound API exercised; audibility was not independently measured.")
    (output/"receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print(json.dumps(receipt,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8010)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    run(args.port,args.output)

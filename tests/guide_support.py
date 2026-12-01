from time import monotonic, sleep


def finish_guide(player):
    deadline = monotonic() + 3
    while player.snapshot()["phase"] != "tutorial" and monotonic() < deadline:
        sleep(.01)
    for step in range(1, 4):
        guide = player.snapshot()["tutorial"]
        assert guide and guide["step"] == step, player.snapshot()["phase"]
        assert player.submit("guide next", tutorial_token=guide["token"])[0] == 200

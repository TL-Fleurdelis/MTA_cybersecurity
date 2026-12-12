"""Kiểm thử phát hiện end-to-end trên các kịch bản demo (seed cố định)."""
from dataclasses import replace

import numpy as np
import pytest

from config import Config
from robot import CHARGING, Robot, TaskBoard
from simulation import SCENARIOS, evaluate, first_alarms, run


def _run(name, **kw):
    res = run(replace(Config(), attacks=SCENARIOS[name], **kw), record=True)
    return res, evaluate(res), first_alarms(res)


def test_normal_no_false_alarm():
    _, m, _ = _run("normal")
    assert m["fp"] == 0


@pytest.mark.parametrize("name,reason", [
    ("tamper", "L1-AUTH"), ("replay", "L1-REPLAY"), ("spoof", "L3-CROSS"),
    ("compromised", "L3-CROSS"), ("battery", "L2-BATT"), ("mode", "L2-MODE"),
    ("task", "L2-TASK")])
def test_attack_detected_with_expected_reason(name, reason):
    res, m, alarms = _run(name)
    assert m["tp"] == m["n_targets"] == 1
    assert m["fp"] == 0
    target = res["targets"][0]
    assert reason in alarms[target][1]


def test_state_checks_needed_for_state_attacks():
    """Tắt kiểm tra trạng thái thì tấn công khai pin giả lọt qua cả 3 lớp."""
    _, m, _ = _run("battery", state_checks=False)
    assert m["tp"] == 0


@pytest.mark.parametrize("auth", ["hmac", "ed25519"])
def test_distributed_detects(auth):
    _, m, _ = _run("demo", mode="distributed", auth=auth)
    assert m["tp"] == m["n_targets"]
    assert m["fp"] == 0


def test_battery_model_physical():
    """Pin thật chỉ tăng khi sạc, robot đứng yên khi sạc."""
    cfg = Config()
    rng = np.random.default_rng(1)
    board = TaskBoard(cfg, rng)
    robots = [Robot(i, cfg, rng, board) for i in range(cfg.n_robots)]
    for _ in range(300):
        before = [r.battery for r in robots]
        for r in robots:
            r.move()
        for r, b in zip(robots, before):
            if r.mode == CHARGING:
                assert np.allclose(r.vel, 0)
            else:
                assert r.battery <= b + 1e-9
            assert 0 <= r.battery <= 100


def test_task_board_unique_owners():
    cfg = Config()
    rng = np.random.default_rng(2)
    board = TaskBoard(cfg, rng)
    robots = [Robot(i, cfg, rng, board) for i in range(cfg.n_robots)]
    for _ in range(200):
        for r in robots:
            r.move()
        tasks = [r.task for r in robots]
        assert len(set(tasks)) == len(tasks)

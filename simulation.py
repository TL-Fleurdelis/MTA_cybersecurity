"""simulation.py - Vòng lặp mô phỏng và đánh giá một lần chạy.

Chạy demo trên console:
    python3 simulation.py [kịch bản] [--ed25519] [--distributed]
    kịch bản: normal | tamper | replay | spoof | compromised | battery | mode | task | demo | demo_state
"""
import sys
from dataclasses import replace

import numpy as np

from attacks import AttackManager
from config import Config
from detector import make_detector
from robot import Robot, TaskBoard, measure_ranges, sign

# Kịch bản demo cho buổi bảo vệ
SCENARIOS = {
    "normal": [],
    "tamper": [{"type": "tamper", "targets": [2], "start": 40}],
    "replay": [{"type": "replay", "targets": [2], "start": 40}],
    "spoof": [{"type": "spoof_drift", "targets": [5], "start": 40, "magnitude": 0.5}],
    "compromised": [{"type": "compromised", "targets": [7], "start": 40}],
    "battery": [{"type": "state_battery", "targets": [4], "start": 40}],
    "mode": [{"type": "state_mode", "targets": [6], "start": 40}],
    "task": [{"type": "state_task", "targets": [1], "start": 40}],
    # Kịch bản liền mạch: bình thường -> sửa gói tin (lớp 1) -> GPS spoofing (lớp 3)
    "demo": [{"type": "tamper", "targets": [2], "start": 30, "end": 60},
             {"type": "spoof_drift", "targets": [5], "start": 80, "magnitude": 0.5}],
    # Kịch bản trạng thái chia sẻ: khai pin giả -> khai đang sạc -> giành nhiệm vụ
    "demo_state": [{"type": "state_battery", "targets": [4], "start": 30},
                   {"type": "state_mode", "targets": [6], "start": 60},
                   {"type": "state_task", "targets": [1], "start": 90}],
}


def run(cfg, record=False):
    rng = np.random.default_rng(cfg.seed)
    board = TaskBoard(cfg, rng)
    robots = [Robot(i, cfg, rng, board, cfg.auth) for i in range(cfg.n_robots)]
    atk = AttackManager(cfg.attacks, cfg.n_robots, cfg.seed)
    det = make_detector(cfg, [r.verify_key for r in robots], board.pos)
    T, n = cfg.steps, cfg.n_robots
    alarms = np.zeros((T, n), dtype=bool)
    rec = {"true": [], "reported": [], "reasons": [], "n_susp": [], "n_pairs": [],
           "attacked": [], "battery_true": [], "battery_rep": [], "mode_true": [],
           "mode_rep": []} if record else None

    for k in range(T):
        t = k * cfg.dt
        for r in robots:
            r.move()
        atk.apply_gps(robots, t)
        packets = [sign(atk.on_report(r.make_report(t), t, robots), r.key) for r in robots]
        packets = atk.on_channel(packets, t)
        out = det.step(t, packets, measure_ranges(robots, cfg, rng))
        alarms[k] = out["alarm"]
        if record:
            rep = np.full((n, 2), np.nan)
            brep, mrep = np.full(n, np.nan), np.full(n, -1)
            for p in packets:
                rep[p["id"]] = (p["x"], p["y"])
                brep[p["id"]], mrep[p["id"]] = p["battery"], p["mode"]
            rec["battery_true"].append([r.battery for r in robots])
            rec["battery_rep"].append(brep)
            rec["mode_true"].append([r.mode for r in robots])
            rec["mode_rep"].append(mrep)
            rec["true"].append(np.array([r.pos for r in robots]))
            rec["reported"].append(rep)
            rec["reasons"].append(out["reasons"])
            rec["n_susp"].append(out["n_susp"])
            rec["n_pairs"].append(out["n_pairs"])
            rec["attacked"].append(atk.under_attack(t))

    if record:
        for key in ("true", "reported", "n_susp", "n_pairs", "battery_true", "battery_rep",
                    "mode_true", "mode_rep"):
            rec[key] = np.array(rec[key])
    return {"cfg": cfg, "times": np.arange(T) * cfg.dt, "alarms": alarms,
            "targets": atk.targets(), "onset": atk.onset(), "rec": rec}


def evaluate(res, deadline=None):
    """Đánh giá theo robot trong một lần chạy.
    - Robot bị tấn công được phát hiện nếu có báo động tại/sau thời điểm bị tấn công
      (và trong vòng `deadline` giây nếu có đặt).
    - Robot bình thường bị báo động giả nếu có báo động bất kỳ lúc nào."""
    times, A = res["times"], res["alarms"]
    targets = res["targets"]
    delays = []
    for i in targets:
        idx = np.flatnonzero(A[:, i] & (times >= res["onset"][i]))
        if len(idx) and (deadline is None or times[idx[0]] - res["onset"][i] <= deadline):
            delays.append(times[idx[0]] - res["onset"][i])
    benign = [i for i in range(A.shape[1]) if i not in targets]
    return {"tp": len(delays), "n_targets": len(targets),
            "fp": int(sum(A[:, i].any() for i in benign)), "n_benign": len(benign),
            "delays": delays}


def first_alarms(res):
    """Thời điểm và lý do báo động đầu tiên của từng robot (cần record=True)."""
    out = {}
    for i in range(res["alarms"].shape[1]):
        idx = np.flatnonzero(res["alarms"][:, i])
        if len(idx):
            k = idx[0]
            why = set()
            for j in range(max(0, k - res["cfg"].confirm_m + 1), k + 1):
                why |= res["rec"]["reasons"][j][i]
            out[i] = (res["times"][k], sorted(why))
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0] if args else "demo"
    cfg = replace(Config(), attacks=SCENARIOS[name],
                  auth="ed25519" if "--ed25519" in sys.argv else "hmac",
                  mode="distributed" if "--distributed" in sys.argv else "central")
    res = run(cfg, record=True)
    print(f"Kịch bản '{name}': {cfg.n_robots} robot, {cfg.steps} bước, xác thực={cfg.auth}, "
          f"kiến trúc={cfg.mode}")
    print(f"Tấn công = {[{k: v for k, v in a.items()} for a in cfg.attacks]}")
    print(f"Robot bị tấn công (thực tế): {res['targets']}")
    alarms = first_alarms(res)
    if not alarms:
        print("Không có báo động.")
    for i, (t, why) in sorted(alarms.items(), key=lambda x: x[1][0]):
        tag = "ĐÚNG" if i in res["targets"] else "BÁO ĐỘNG GIẢ"
        print(f"  t={t:5.1f}s  robot {i:2d}  [{tag}]  lý do: {', '.join(why)}")
    m = evaluate(res)
    print(f"Phát hiện {m['tp']}/{m['n_targets']} robot bị tấn công, "
          f"báo động giả {m['fp']}/{m['n_benign']}, "
          f"thời gian phát hiện {[float(d) for d in m['delays']]} s")

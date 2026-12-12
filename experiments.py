"""experiments.py - Chạy các kịch bản thí nghiệm, xuất CSV vào thư mục results/.

Chạy:  python3 experiments.py            (đủ, 20 seed mỗi cấu hình, khoảng 10 phút)
       python3 experiments.py --quick    (5 seed, để thử nhanh)
       python3 experiments.py roc arch   (chỉ chạy một vài thí nghiệm)
Thí nghiệm: ablation, n_robots, gps_noise, strength, n_targets, roc, arch, auth

Chỉ số (tổng hợp theo robot qua nhiều seed):
    TPR   = số robot bị tấn công được phát hiện / tổng robot bị tấn công
    FPR   = số robot bình thường bị báo động giả / tổng robot bình thường
    delay = thời gian từ lúc bị tấn công đến báo động đầu tiên (trung bình, s)
"""
import csv
import os
import sys
import time
from dataclasses import replace

import numpy as np

from config import Config
from robot import make_credentials, sign, verify
from simulation import evaluate, run

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
QUICK = "--quick" in sys.argv
SEEDS = range(5 if QUICK else 20)
ATTACK_TYPES = ["tamper", "replay", "spoof_sudden", "spoof_drift", "compromised",
                "state_battery", "state_mode", "state_task"]
# (các lớp bật, có kiểm tra trạng thái chia sẻ hay không)
LAYER_SETS = {"L1": ((1,), False),
              "L1+L2 định vị": ((1, 2), False),
              "L1+L2 định vị+trạng thái": ((1, 2), True),
              "L1+L2+L3": ((1, 2, 3), True)}


def batch(attack, deadline=None, seeds=None, **kw):
    """Chạy một cấu hình trên nhiều seed, trả về TPR, FPR, delay."""
    tp = nt = fp = nb = 0
    delays = []
    for s in (seeds or SEEDS):
        cfg = replace(Config(), seed=s, attacks=[attack], **kw)
        m = evaluate(run(cfg), deadline)
        tp += m["tp"]; nt += m["n_targets"]; fp += m["fp"]; nb += m["n_benign"]
        delays += m["delays"]
    return {"tpr": tp / nt if nt else np.nan, "fpr": fp / nb,
            "delay": float(np.mean(delays)) if delays else np.nan}


def save(name, rows):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()})
    print(f"  -> results/{name} ({len(rows)} dòng)")


def exp_ablation():
    """So sánh: chỉ lớp 1, lớp 1+2, đủ 3 lớp, với từng kiểu tấn công."""
    rows = []
    for a in ATTACK_TYPES:
        for name, (layers, st) in LAYER_SETS.items():
            rows.append({"attack": a, "layers": name,
                         **batch({"type": a, "n_targets": 1}, layers=layers, state_checks=st)})
    save("ablation.csv", rows)


def exp_n_robots():
    rows = []
    for a in ["spoof_sudden", "spoof_drift", "compromised"]:
        for n in [5, 10, 20]:
            rows.append({"attack": a, "n_robots": n,
                         **batch({"type": a, "n_targets": 1}, n_robots=n)})
    save("n_robots.csv", rows)


def exp_gps_noise():
    rows = []
    for a in ["spoof_sudden", "spoof_drift"]:
        for sg in [1.0, 2.0, 3.0, 5.0]:
            rows.append({"attack": a, "gps_sigma": sg,
                         **batch({"type": a, "n_targets": 1}, gps_sigma=sg)})
    save("gps_noise.csv", rows)


def exp_strength():
    rows = []
    for m in [5, 10, 20, 40]:
        rows.append({"attack": "spoof_sudden", "magnitude": m,
                     **batch({"type": "spoof_sudden", "n_targets": 1, "magnitude": m})})
    for m in [0.1, 0.2, 0.5, 1.0]:
        rows.append({"attack": "spoof_drift", "magnitude": m,
                     **batch({"type": "spoof_drift", "n_targets": 1, "magnitude": m})})
    save("strength.csv", rows)


def exp_n_targets():
    rows = []
    for n in [5, 10, 20]:
        for k in [1, 2, 3]:
            rows.append({"n_robots": n, "n_targets": k,
                         **batch({"type": "spoof_drift", "n_targets": k}, n_robots=n)})
    save("n_targets.csv", rows)


def exp_roc():
    """Quét ngưỡng k_sigma của lớp 3 để vẽ ROC.
    Tấn công trôi dần 0.2 m/s (khó phát hiện); chỉ tính là phát hiện đúng nếu báo động
    trong vòng 30 s - nếu không giới hạn, tấn công kéo dài thì sớm muộn cũng bị bắt."""
    rows = []
    for k in [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]:
        for n in [5, 10, 20]:
            rows.append({"k_sigma": k, "n_robots": n,
                         **batch({"type": "spoof_drift", "n_targets": 1, "magnitude": 0.2},
                                 deadline=30, k_sigma=k, n_robots=n)})
    save("roc.csv", rows)


def exp_arch():
    """So sánh kiến trúc tập trung (HMAC) và phân tán giữa robot (Ed25519).
    Phân tán chậm hơn n lần nên chỉ chạy 10 seed (3 seed nếu --quick)."""
    seeds = range(3 if QUICK else 10)
    rows = []
    for n in [10, 20]:
        for a in ATTACK_TYPES:
            for mode, auth in [("central", "hmac"), ("distributed", "ed25519")]:
                rows.append({"attack": a, "n_robots": n, "mode": mode,
                             **batch({"type": a, "n_targets": 1}, seeds=seeds,
                                     n_robots=n, mode=mode, auth=auth)})
    save("arch.csv", rows)


def exp_auth():
    """Chi phí xác thực mỗi gói tin: thời gian ký, kiểm tra, kích thước thẻ."""
    p = {"id": 1, "seq": 1, "timestamp": 0.0, "x": 1.0, "y": 2.0, "vx": 0.1, "vy": 0.2,
         "heading": 0.3, "battery": 80.0, "mode": 0, "task_id": 3}
    rows = []
    N = 2000
    for scheme in ["hmac", "ed25519"]:
        sk, vk = make_credentials(1, 0, scheme)
        t0 = time.perf_counter()
        for _ in range(N):
            sign(p, sk)
        t_sign = (time.perf_counter() - t0) / N
        t0 = time.perf_counter()
        for _ in range(N):
            verify(p, vk)
        t_ver = (time.perf_counter() - t0) / N
        rows.append({"scheme": scheme, "sign_us": t_sign * 1e6, "verify_us": t_ver * 1e6,
                     "tag_bytes": len(p["sig"]) // 2, "payload_bytes": 2 * 4 + 7 * 8 + 2 * 4,
                     "non_repudiation": scheme == "ed25519"})
    save("auth.csv", rows)


if __name__ == "__main__":
    t0 = time.time()
    exps = [exp_ablation, exp_n_robots, exp_gps_noise, exp_strength, exp_n_targets, exp_roc,
            exp_arch, exp_auth]
    only = [a for a in sys.argv[1:] if not a.startswith("--")]   # vd: python3 experiments.py roc
    for f in exps:
        if only and f.__name__[4:] not in only:
            continue
        print(f"{f.__name__} ...")
        f()
    print(f"Xong sau {time.time() - t0:.0f}s, {len(SEEDS)} seed mỗi cấu hình.")

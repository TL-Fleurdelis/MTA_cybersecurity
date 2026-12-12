"""plots.py - Biểu đồ kết quả và animation demo.

Chạy:  python3 plots.py            (vẽ tất cả biểu đồ từ results/*.csv + demo.gif + demo_state.gif)
       python3 plots.py demo       (chỉ animation demo)
       python3 plots.py demo_state (animation tấn công trạng thái chia sẻ)
       python3 plots.py spoof      (animation cho một kịch bản trong SCENARIOS)
Ảnh lưu trong figures/.
"""
import csv
import os
import sys
from dataclasses import replace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter

from config import Config
from simulation import SCENARIOS, run

HERE = os.path.dirname(os.path.abspath(__file__))
RES, FIG = os.path.join(HERE, "results"), os.path.join(HERE, "figures")
# Bảng màu phân loại (thứ tự cố định) + màu trạng thái
C = ["#2a78d6", "#eb6834", "#1baf7a", "#f2a600"]
RED, GRAY, INK, MUTED = "#e34948", "#b5b4ad", "#0b0b0b", "#52514e"

plt.rcParams.update({
    "figure.dpi": 120, "savefig.dpi": 150, "font.size": 10,
    # Font có đủ dấu tiếng Việt; Ubuntu: sudo apt install fonts-dejavu-core
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Noto Sans", "Liberation Sans", "Arial", "sans-serif"],
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": GRAY, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.grid": True, "grid.color": "#ebeae6",
    "grid.linewidth": 0.8, "axes.axisbelow": True, "legend.frameon": False,
    "lines.linewidth": 2, "lines.markersize": 6,
})


def load(name):
    with open(os.path.join(RES, name)) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            try:
                r[k] = float(v)
            except ValueError:
                pass
    return rows


def save(fig, name):
    os.makedirs(FIG, exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, name), facecolor="white")
    plt.close(fig)
    print(f"  -> figures/{name}")


def lines(ax, rows, x, y, group, labels=None, scale=1.0):
    for c, g in zip(C, dict.fromkeys(r[group] for r in rows)):
        pts = [(r[x], r[y] * scale) for r in rows if r[group] == g]
        ax.plot(*zip(*pts), "o-", color=c, label=(labels or {}).get(g, g))


NAMES = {"tamper": "Sửa gói tin", "replay": "Phát lại", "spoof_sudden": "Spoof đột ngột",
         "spoof_drift": "Spoof trôi dần", "compromised": "Robot bị chiếm",
         "state_battery": "Khai pin giả", "state_mode": "Khai chế độ giả",
         "state_task": "Giành nhiệm vụ"}


# ---------------- Biểu đồ thí nghiệm ----------------
def plot_ablation():
    rows = load("ablation.csv")
    attacks = list(dict.fromkeys(r["attack"] for r in rows))
    sets = list(dict.fromkeys(r["layers"] for r in rows))
    fig, ax = plt.subplots(figsize=(10.5, 4))
    w = 0.8 / len(sets)
    for j, (s, c) in enumerate(zip(sets, C)):
        vals = [next(r["tpr"] for r in rows if r["attack"] == a and r["layers"] == s) * 100
                for a in attacks]
        x = np.arange(len(attacks)) + (j - (len(sets) - 1) / 2) * w
        ax.bar(x, vals, w - 0.03, color=c, label=s)
    ax.set_xticks(range(len(attacks)), [NAMES[a].replace(" ", "\n", 1) for a in attacks])
    ax.axvline(4.5, color=GRAY, lw=1, ls=":")
    ax.annotate("tấn công dữ liệu định vị", (0, 104), color=MUTED, fontsize=8)
    ax.annotate("tấn công trạng thái chia sẻ", (4.6, 104), color=MUTED, fontsize=8)
    ax.set_ylabel("TPR (%)")
    ax.set_ylim(0, 110)
    ax.grid(axis="x", visible=False)
    ax.set_title("Tỷ lệ phát hiện theo kiểu tấn công và số lớp bảo vệ", loc="left", color=INK)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.16), fontsize=8)
    save(fig, "ablation.png")


def plot_arch():
    rows = load("arch.csv")
    attacks = list(dict.fromkeys(r["attack"] for r in rows))
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8), sharey=True)
    lab = {"central": "Tập trung (HMAC)", "distributed": "Phân tán giữa robot (Ed25519)"}
    for ax, n in zip(axes, [10.0, 20.0]):
        for j, (mode, c) in enumerate(zip(["central", "distributed"], C)):
            vals = [next(r["delay"] for r in rows if r["attack"] == a and r["mode"] == mode
                         and r["n_robots"] == n) for a in attacks]
            ax.bar(np.arange(len(attacks)) + (j - 0.5) * 0.38, vals, 0.35, color=c, label=lab[mode])
        fprs = {m: np.mean([r["fpr"] for r in rows if r["mode"] == m and r["n_robots"] == n]) * 100
                for m in lab}
        ax.set_xticks(range(len(attacks)), [NAMES[a].replace(" ", "\n", 1) for a in attacks],
                      fontsize=7)
        ax.set_title(f"{int(n)} robot  (FPR TB: tập trung {fprs['central']:.1f}%, "
                     f"phân tán {fprs['distributed']:.1f}%)", loc="left", color=INK, fontsize=9)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Thời gian phát hiện (s)")
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.16), ncol=2, fontsize=8)
    save(fig, "arch.png")


def plot_state():
    """Kịch bản demo_state: pin khai báo so với pin thật, chế độ khai báo so với thật."""
    res = run(replace(Config(), attacks=SCENARIOS["demo_state"]), record=True)
    r, T = res["rec"], res["times"]
    sp = {s["type"]: s for s in SCENARIOS["demo_state"]}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.5, 3.6))
    i = sp["state_battery"]["targets"][0]
    a1.plot(T, r["battery_true"][:, i], color=C[0], lw=2, label="pin thật")
    a1.plot(T, r["battery_rep"][:, i], color=C[1], lw=2, label="pin khai báo")
    a1.axvline(sp["state_battery"]["start"], color=MUTED, lw=1, ls=":")
    t_al = T[np.argmax(res["alarms"][:, i])]
    a1.axvline(t_al, color=RED, lw=1, ls="--")
    a1.annotate(f" báo động L2-BATT t={t_al:.0f}s", (t_al, r["battery_true"][:, i].max() - 2),
                 color=RED, fontsize=8)
    a1.set(xlabel="Thời gian (s)", ylabel="Pin (%)")
    a1.set_title(f"R{i} khai pin không tụt", loc="left", color=INK)
    a1.legend(loc="upper left", bbox_to_anchor=(0, -0.18), ncol=2, fontsize=8)
    j = sp["state_mode"]["targets"][0]
    speed = np.r_[0, np.linalg.norm(np.diff(r["true"][:, j], axis=0), axis=1)]
    a2.plot(T, speed, color=C[0], lw=2, label="tốc độ thật (m/s)")
    ch = T[r["mode_rep"][:, j] == 2]
    if len(ch):
        a2.axvspan(ch[0], ch[-1] + 1, color=C[1], alpha=0.15, lw=0,
                   label="khai \"đang sạc\", vận tốc 0")
    a2.axvline(sp["state_mode"]["start"], color=MUTED, lw=1, ls=":")
    t_al = T[np.argmax(res["alarms"][:, j] & (T >= sp["state_mode"]["start"]))]
    a2.axvline(t_al, color=RED, lw=1, ls="--")
    a2.annotate(f" báo động L2-MODE t={t_al:.0f}s", (t_al, 2.3), color=RED, fontsize=8)
    a2.set(xlabel="Thời gian (s)", ylabel="Tốc độ (m/s)", ylim=(-0.1, 2.6))
    a2.set_title(f"R{j} khai đang sạc nhưng vẫn di chuyển", loc="left", color=INK)
    a2.legend(loc="upper left", bbox_to_anchor=(0, -0.18), ncol=2, fontsize=8)
    save(fig, "state.png")


def plot_n_robots():
    rows = load("n_robots.csv")
    lab = {"spoof_sudden": "Spoof đột ngột", "spoof_drift": "Spoof trôi dần",
           "compromised": "Robot bị chiếm"}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    lines(a1, rows, "n_robots", "fpr", "attack", lab, 100)
    lines(a2, rows, "n_robots", "delay", "attack", lab)
    a1.set(xlabel="Số robot", ylabel="FPR (%)", xticks=[5, 10, 20])
    a2.set(xlabel="Số robot", ylabel="Thời gian phát hiện (s)", xticks=[5, 10, 20])
    a1.set_title("Báo động giả theo số robot", loc="left", color=INK)
    a2.set_title("Thời gian phát hiện theo số robot", loc="left", color=INK)
    a2.legend()
    save(fig, "n_robots.png")


def plot_gps_noise():
    rows = load("gps_noise.csv")
    lab = {"spoof_sudden": "Spoof đột ngột 30 m", "spoof_drift": "Spoof trôi dần 0.5 m/s"}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    lines(a1, rows, "gps_sigma", "delay", "attack", lab)
    lines(a2, rows, "gps_sigma", "fpr", "attack", lab, 100)
    a1.set(xlabel="Nhiễu GPS σ (m)", ylabel="Thời gian phát hiện (s)")
    a2.set(xlabel="Nhiễu GPS σ (m)", ylabel="FPR (%)")
    a1.set_title("Thời gian phát hiện theo nhiễu GPS", loc="left", color=INK)
    a2.set_title("Báo động giả theo nhiễu GPS", loc="left", color=INK)
    a1.legend()
    save(fig, "gps_noise.png")


def plot_strength():
    rows = load("strength.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    for ax, a, xl in [(a1, "spoof_sudden", "Độ lệch đột ngột (m)"),
                      (a2, "spoof_drift", "Tốc độ trôi (m/s)")]:
        pts = [(r["magnitude"], r["delay"]) for r in rows if r["attack"] == a]
        ax.plot(*zip(*pts), "o-", color=C[0])
        ax.set(xlabel=xl, ylabel="Thời gian phát hiện (s)", ylim=(0, None))
    a1.set_title("Spoofing đột ngột", loc="left", color=INK)
    a2.set_title("Spoofing trôi dần", loc="left", color=INK)
    save(fig, "strength.png")


def plot_n_targets():
    rows = load("n_targets.csv")
    fig, ax = plt.subplots(figsize=(5.5, 3.6))
    lines(ax, rows, "n_targets", "fpr", "n_robots",
          {5.0: "5 robot", 10.0: "10 robot", 20.0: "20 robot"}, 100)
    ax.set(xlabel="Số robot bị tấn công cùng lúc", ylabel="FPR (%)", xticks=[1, 2, 3])
    ax.set_title("Báo động giả khi nhiều robot bị tấn công", loc="left", color=INK)
    ax.legend()
    save(fig, "n_targets.png")


def plot_roc():
    rows = load("roc.csv")
    fig, ax = plt.subplots(figsize=(5.5, 4.6))
    ax.plot([0, 100], [0, 100], color=GRAY, lw=1, ls="--")
    for c, n in zip(C, [5.0, 10.0, 20.0]):
        pts = sorted((r["fpr"] * 100, r["tpr"] * 100) for r in rows if r["n_robots"] == n)
        ax.plot(*zip(*([(0, 0)] + pts + [(100, 100)])), "o-", color=c, label=f"{int(n)} robot")
        k3 = next(r for r in rows if r["n_robots"] == n and r["k_sigma"] == 3.0)
        ax.plot(k3["fpr"] * 100, k3["tpr"] * 100, "o", ms=10, mfc="white", mec=c, mew=2)
    ax.annotate("điểm ○ = ngưỡng 3σ", (12, 40), color=MUTED)
    ax.set(xlabel="FPR (%)", ylabel="TPR trong 30 s (%)", xlim=(-2, 102), ylim=(-2, 102))
    ax.set_title("ROC lớp 3 (spoof trôi 0.2 m/s)", loc="left", color=INK)
    ax.legend(loc="lower right")
    save(fig, "roc.png")


# ---------------- Mô phỏng: quỹ đạo, residual, animation ----------------
def plot_trajectories():
    res = run(Config(), record=True)
    P = res["rec"]["true"]
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    for i in range(P.shape[1]):
        ax.plot(P[:, i, 0], P[:, i, 1], color=C[0], lw=1.2, alpha=0.6)
        ax.plot(*P[0, i], "o", color=C[0], ms=5)
        ax.annotate(f"R{i}", P[-1, i], color=INK, fontsize=8, xytext=(3, 3),
                    textcoords="offset points")
    ax.set(xlim=(0, res["cfg"].area), ylim=(0, res["cfg"].area), aspect="equal",
           xlabel="x (m)", ylabel="y (m)")
    ax.set_title("Quỹ đạo 10 robot (● điểm xuất phát)", loc="left", color=INK)
    save(fig, "trajectories.png")


def plot_vote():
    """Tỷ lệ cặp nghi ngờ của từng robot theo thời gian (kịch bản spoof trôi dần)."""
    res = run(replace(Config(), attacks=SCENARIOS["spoof"]), record=True)
    r = res["rec"]
    ratio = r["n_susp"] / np.maximum(r["n_pairs"], 1)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for i in range(ratio.shape[1]):
        if i not in res["targets"]:
            ax.plot(res["times"], ratio[:, i], color=GRAY, lw=1)
    for i in res["targets"]:
        ax.plot(res["times"], ratio[:, i], color=RED, lw=2, label=f"R{i} (bị spoof)")
        t_alarm = res["times"][np.argmax(res["alarms"][:, i])]
        ax.axvline(t_alarm, color=RED, lw=1, ls=":")
        ax.annotate(f" báo động t={t_alarm:.0f}s", (t_alarm, 0.62), color=RED)
    ax.axhline(0.5, color=INK, lw=1, ls="--")
    ax.axvline(SCENARIOS["spoof"][0]["start"], color=MUTED, lw=1, ls=":")
    ax.annotate(" bắt đầu spoof", (SCENARIOS["spoof"][0]["start"], 0.8), color=MUTED)
    ax.plot([], [], color=GRAY, lw=1, label="robot bình thường")
    ax.set(xlabel="Thời gian (s)", ylabel="Tỷ lệ cặp nghi ngờ", ylim=(-0.03, 1.05))
    ax.set_title("Biểu quyết lớp 3: robot bị tấn công khi vượt 50% (đường đứt)",
                 loc="left", color=INK)
    ax.legend(loc="upper left")
    save(fig, "vote.png")


def animate(name="demo", every=1):
    cfg = replace(Config(), attacks=SCENARIOS[name])
    res = run(cfg, record=True)
    r = res["rec"]
    n = cfg.n_robots
    fig, ax = plt.subplots(figsize=(6.4, 6.8))
    ax.set(xlim=(-15, cfg.area + 15), ylim=(-15, cfg.area + 15), aspect="equal")
    ax.grid(False)
    true_sc = ax.scatter([], [], s=90, zorder=3, edgecolors="white", linewidths=1.5)
    rep_sc = ax.scatter([], [], s=40, marker="x", color=MUTED, zorder=2)
    links = [ax.plot([], [], color=MUTED, lw=1, ls=":")[0] for _ in range(n)]
    labels = [ax.annotate(f"R{i}", (0, 0), fontsize=8, color=INK, xytext=(6, 6),
                          textcoords="offset points") for i in range(n)]
    title = ax.set_title("", loc="left", color=INK)
    alert = ax.text(0.01, -0.13, "", transform=ax.transAxes, va="top", fontsize=9,
                    color=RED, family="monospace")
    ax.scatter([], [], s=60, color=C[0], label="vị trí thật (bình thường)")
    ax.scatter([], [], s=60, color=RED, label="BỊ PHÁT HIỆN tấn công")
    ax.scatter([], [], s=30, marker="x", color=MUTED, label="vị trí khai báo")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.03), fontsize=8, ncol=3)

    def phase(t):
        now = [s for s in cfg.attacks if t >= s["start"] and (s.get("end") is None or t < s["end"])]
        if not now:
            return "Hệ thống bình thường"
        names = {"tamper": "Hacker sửa gói tin", "replay": "Phát lại gói tin",
                 "spoof_sudden": "GPS spoofing đột ngột", "spoof_drift": "GPS spoofing trôi dần",
                 "compromised": "Robot bị chiếm quyền", "state_battery": "Khai pin giả",
                 "state_mode": "Khai đang sạc", "state_task": "Giành nhiệm vụ"}
        return " + ".join(f"{names[s['type']]} (R{s['targets'][0]})" for s in now)

    def frame(k):
        P, R, A = r["true"][k], r["reported"][k], res["alarms"][k]
        true_sc.set_offsets(P)
        true_sc.set_color([RED if a else C[0] for a in A])
        true_sc.set_edgecolor("white")
        rep_sc.set_offsets(np.nan_to_num(R, nan=-100))
        for i in range(n):
            far = np.linalg.norm(R[i] - P[i]) > 6
            links[i].set_data(*(zip(P[i], R[i]) if far else ([], [])))
            labels[i].xy = P[i]
        t = res["times"][k]
        title.set_text(f"t = {t:5.1f} s   |   {phase(t)}")
        msgs = []
        for i in np.flatnonzero(A):
            why = set()
            for j in range(max(0, k - cfg.confirm_m + 1), k + 1):
                why |= r["reasons"][j][i]
            msgs.append(f"⚠ CẢNH BÁO R{i}: {', '.join(sorted(why)) or 'đang theo dõi'}")
        alert.set_text("\n".join(msgs))
        return [true_sc, rep_sc, title, alert, *links, *labels]

    anim = FuncAnimation(fig, frame, frames=range(0, cfg.steps, every), blit=False)
    os.makedirs(FIG, exist_ok=True)
    path = os.path.join(FIG, f"{name}.gif")
    fig.subplots_adjust(bottom=0.2, top=0.94)
    anim.save(path, writer=PillowWriter(fps=8))
    plt.close(fig)
    print(f"  -> figures/{name}.gif")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg != "all":
        animate(arg)
    else:
        for f in [plot_ablation, plot_n_robots, plot_gps_noise, plot_strength,
                  plot_n_targets, plot_roc, plot_arch, plot_state, plot_trajectories, plot_vote]:
            f()
        animate("demo")
        animate("demo_state")

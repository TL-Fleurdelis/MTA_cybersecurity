"""attacks.py - Các kiểu tấn công, bật/tắt qua Config.attacks.

Mỗi tấn công là một dict:
    type       : xem DEFAULTS
    targets    : danh sách id robot bị tấn công (hoặc n_targets để chọn ngẫu nhiên)
    start, end : thời điểm bắt đầu / kết thúc (s), end=None là đến hết
    magnitude  : cường độ, ý nghĩa theo từng kiểu (xem DEFAULTS)

Mô hình đe dọa:
    - Kẻ tấn công kênh truyền đọc, sửa, chặn, phát lại gói tin nhưng KHÔNG có khóa.
    - Kẻ tấn công GPS làm lệch vị trí GPS của robot mục tiêu (gói tin vẫn ký hợp lệ).
    - Robot bị chiếm quyền (Byzantine) có khóa, gửi dữ liệu giả kèm chữ ký hợp lệ:
        compromised   : vị trí giả, vận tốc và hướng khai báo khớp quỹ đạo giả;
        state_battery : khai pin cao hơn thật (tụt chậm) để được giao nhiều nhiệm vụ / không bị gọi về sạc;
        state_mode    : khai "đang sạc" và vận tốc 0 để né phân công trong khi vẫn di chuyển;
        state_task    : giành nhiệm vụ mà robot khác đang làm.
    - Không ai làm giả được phép đo khoảng cách UWB.
"""
import numpy as np

from robot import CHARGING

DEFAULTS = {
    "tamper": 15.0,        # số mét cộng vào x, y trên đường truyền
    "replay": 10,          # phát lại gói tin cũ từ 10 bước trước
    "spoof_sudden": 30.0,  # GPS lệch đột ngột 30 m
    "spoof_drift": 0.5,    # GPS lệch tăng dần 0.5 m/s
    "compromised": 0.5,    # robot khai vị trí giả trôi 0.5 m/s, vận tốc + hướng khai báo khớp
    "state_battery": 0.0,  # tỉ lệ tụt pin khai báo so với thật (0 = khai pin không bao giờ tụt)
    "state_mode": 2.0,     # khai "charging", pin khai báo tăng 2 %/s (khớp tốc độ sạc)
    "state_task": 1,       # giành nhiệm vụ của 1 robot khác
}
CHANNEL = {"tamper", "replay"}
GPS = {"spoof_sudden", "spoof_drift"}
INSIDER = {"compromised", "state_battery", "state_mode", "state_task"}


class AttackManager:
    def __init__(self, specs, n, seed):
        rng = np.random.default_rng(seed + 10_000)   # rng riêng: cùng seed thì thế giới giống nhau
        self.specs = []
        for s in specs:
            s = dict(s)
            if s["type"] not in DEFAULTS:
                raise ValueError(f"Kiểu tấn công không hợp lệ: {s['type']}")
            if "targets" not in s:
                s["targets"] = [int(i) for i in rng.choice(n, s.get("n_targets", 1), replace=False)]
            s.setdefault("start", 50.0)
            s.setdefault("end", None)
            s.setdefault("magnitude", DEFAULTS[s["type"]])
            angles = rng.uniform(0, 2 * np.pi, len(s["targets"]))
            s["dir"] = {i: np.array([np.cos(a), np.sin(a)]) for i, a in zip(s["targets"], angles)}
            s["mem"] = {}                            # trạng thái riêng của từng tấn công
            self.specs.append(s)
        self.sent = {}   # bộ đệm gói tin đã nghe lén, dùng cho replay

    @staticmethod
    def active(s, t):
        return t >= s["start"] and (s["end"] is None or t < s["end"])

    def targets(self):
        return sorted({i for s in self.specs for i in s["targets"]})

    def onset(self):
        out = {}
        for s in self.specs:
            for i in s["targets"]:
                out[i] = min(out.get(i, np.inf), s["start"])
        return out

    def under_attack(self, t):
        return {i for s in self.specs if self.active(s, t) for i in s["targets"]}

    # --- Tấn công vào cảm biến GPS ---
    def apply_gps(self, robots, t):
        for r in robots:
            r.gps_offset[:] = 0.0
        for s in self.specs:
            if not self.active(s, t):
                continue
            for i in s["targets"]:
                if s["type"] == "spoof_sudden":
                    robots[i].gps_offset += s["magnitude"] * s["dir"][i]
                elif s["type"] == "spoof_drift":
                    robots[i].gps_offset += s["magnitude"] * (t - s["start"]) * s["dir"][i]

    # --- Robot bị chiếm quyền: sửa bản tin TRƯỚC khi ký ---
    def on_report(self, rep, t, robots=None):
        i = rep["id"]
        for s in self.specs:
            if s["type"] not in INSIDER or not self.active(s, t) or i not in s["targets"]:
                continue
            m, mem = s["magnitude"], s["mem"].setdefault(i, {})
            if s["type"] == "compromised":
                d = s["dir"][i]
                off = m * (t - s["start"]) * d
                rep["x"] += off[0]
                rep["y"] += off[1]
                rep["vx"] += m * d[0]          # khai vận tốc khớp quỹ đạo giả -> qua được L2-VEL
                rep["vy"] += m * d[1]
                rep["heading"] = float(np.arctan2(rep["vy"], rep["vx"]))   # ... và L2-HEAD
            elif s["type"] == "state_battery":
                # pin khai báo = mức lúc bắt đầu tấn công - m * (mức tụt thật kể từ đó)
                if "b0" not in mem:
                    mem["b0"] = rep["battery"]
                    mem["true0"] = robots[i].battery if robots else rep["battery"]
                true_drop = mem["true0"] - (robots[i].battery if robots else rep["battery"])
                rep["battery"] = float(mem["b0"] - m * true_drop)
            elif s["type"] == "state_mode":
                # khai đang sạc: vận tốc 0, pin tăng đúng tốc độ sạc -> qua L2-MODE và L2-BATT
                if "b" not in mem:
                    mem["b"] = rep["battery"]
                mem["b"] = min(mem["b"] + m, 99.0)
                rep.update(mode=CHARGING, vx=0.0, vy=0.0, battery=float(mem["b"]))
            elif s["type"] == "state_task":
                # nhận nhiệm vụ của robot khác (chọn một lần, giữ nguyên)
                if "tid" not in mem and robots:
                    others = [r for r in robots if r.id != i]
                    victim = others[int(s["dir"][i][0] * 1e6) % len(others)]
                    mem["tid"] = victim.task
                rep["task_id"] = int(mem.get("tid", rep["task_id"]))
        return rep

    # --- Tấn công trên đường truyền: SAU khi ký ---
    def on_channel(self, packets, t):
        out = []
        for p in packets:
            i = p["id"]
            buf = self.sent.setdefault(i, [])
            buf.append(dict(p))
            del buf[:-100]
            for s in self.specs:
                if not self.active(s, t) or i not in s["targets"]:
                    continue
                if s["type"] == "tamper":
                    p = dict(p)
                    p["x"] += s["magnitude"] * s["dir"][i][0]
                    p["y"] += s["magnitude"] * s["dir"][i][1]
                elif s["type"] == "replay":
                    k = int(s["magnitude"])
                    if len(buf) > k:
                        p = dict(buf[-1 - k])   # chặn gói thật, gửi gói cũ (chữ ký vẫn hợp lệ)
            out.append(p)
        return out

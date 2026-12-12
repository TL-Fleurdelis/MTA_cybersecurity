"""detector.py - Cơ chế kiểm chứng 3 lớp cho dữ liệu định vị và trạng thái chia sẻ.

Lớp 1 - Toàn vẹn truyền : chữ ký/HMAC hợp lệ, seq tăng dần, timestamp còn mới.
Lớp 2 - Hợp lý vật lý và nhất quán trạng thái (từng robot, theo thời gian):
    L2-JUMP : bước nhảy vị trí <= v_max*dt + ngưỡng nhiễu.
    L2-VEL  : vận tốc khai báo khớp độ dịch chuyển GPS trong cửa sổ W bước.
    L2-HEAD : hướng khai báo khớp hướng của vector vận tốc khai báo.
    L2-MODE : chế độ khớp chuyển động (idle/charging => vận tốc ~0 và GPS quanh điểm neo;
              charging => pin tăng đúng tốc độ sạc).
    L2-BATT : pin chỉ tăng khi đang sạc; mức tụt pin khớp quãng đường khai báo (mô hình năng lượng).
    L2-TASK : không nhận nhiệm vụ của robot khác; chỉ đổi nhiệm vụ sau khi đã tới và dừng ở điểm cũ.
Lớp 3 - Đối chiếu chéo giữa robot:
    residual_ij = d_GPS(i,j) - d_UWB(i,j); cặp nghi ngờ nếu |residual| > k*sigma (tức thời)
    hoặc |EWMA(residual)| > k*sigma_ewma (trôi dần); robot bị tấn công nếu nghi ngờ ở > 50% số cặp.
Quyết định: báo động khi bị gắn cờ ở >= confirm_k trong confirm_m bước gần nhất.

Hai kiến trúc:
    Detector            - tập trung, một trạm nhận mọi gói tin và mọi phép đo khoảng cách.
    DistributedDetector - mỗi robot chạy một Detector cục bộ trên láng giềng trong tầm liên lạc,
                          kết luận cuối bằng biểu quyết của các robot quan sát.
"""
from collections import deque

import numpy as np

from robot import CHARGING, IDLE, MOVING, verify


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


class Detector:
    def __init__(self, cfg, keys, task_pos=None):
        self.cfg = cfg
        self.keys = keys
        self.task_pos = task_pos
        self._verify = verify
        n = self.n = len(keys)
        self.last_seq = [-1] * n
        W = max(cfg.l2_window, cfg.batt_window)
        # lịch sử từng robot: (t, pos, vel, heading, battery, mode, task)
        self.hist = [deque(maxlen=W) for _ in range(n)]
        self.claim = {}                               # sổ nhiệm vụ: task -> robot
        self.cur_task = [None] * n
        self.anchor = [None] * n
        self.bad_task = [None] * n                    # nhiệm vụ nhận trái phép (đổi khi chưa xong việc cũ)                      # [tổng vị trí, số mẫu] khi khai đứng yên
        self.ewma = np.zeros((n, n))
        self.count = np.zeros((n, n), dtype=int)     # số bước liên tục cặp có dữ liệu
        self.flags = [deque(maxlen=cfg.confirm_m) for _ in range(n)]
        # residual = sai số khoảng cách từ 2 GPS (chiếu lên 1 phương) + sai số UWB
        self.sigma_r = np.hypot(np.sqrt(2) * cfg.gps_sigma, cfg.range_sigma)
        a = cfg.ewma_alpha
        self.sigma_s = self.sigma_r * np.sqrt(a / (2 - a))   # độ lệch chuẩn của EWMA
        self.warmup = int(np.ceil(1 / a))

    # ------------------------------------------------------------------ lớp 1
    def _layer1(self, t, packets, reasons):
        cfg, n = self.cfg, self.n
        accepted = {}
        for p in packets:
            i = p.get("id")
            if not isinstance(i, int) or not 0 <= i < n:
                continue
            if 1 in cfg.layers:
                if not self._verify(p, self.keys[i]):
                    reasons[i].add("L1-AUTH")
                    continue
                if p["seq"] <= self.last_seq[i] or abs(t - p["timestamp"]) > cfg.max_age:
                    reasons[i].add("L1-REPLAY")
                    continue
                self.last_seq[i] = p["seq"]
            accepted[i] = p
        return accepted

    # ------------------------------------------------------------------ lớp 2
    def _layer2(self, t, i, p, reasons):
        cfg = self.cfg
        pos = np.array([p["x"], p["y"]])
        vel = np.array([p["vx"], p["vy"]])
        h = self.hist[i]
        sg = np.sqrt(2) * cfg.gps_sigma               # độ lệch chuẩn hiệu 2 lần đo GPS
        sb = np.sqrt(2) * cfg.batt_sigma              # độ lệch chuẩn hiệu 2 lần đo pin
        k = cfg.l2_k
        if h:
            t0, p0, _, _, b0, m0, _ = h[-1]
            # --- định vị ---
            if np.linalg.norm(pos - p0) > cfg.v_max * (t - t0) + k * sg:
                reasons[i].add("L2-JUMP")
            W = cfg.l2_window
            if len(h) >= W:
                tw, pw = h[-W][0], h[-W][1]
                T = t - tw
                v_gps = (pos - pw) / T
                v_decl = np.mean([e[2] for e in list(h)[-W + 1:]] + [vel], axis=0)
                if np.linalg.norm(v_gps - v_decl) > k * sg / T + 3 * cfg.vel_sigma:
                    reasons[i].add("L2-VEL")
        if cfg.state_checks:
            self._state(t, i, p, vel, reasons, k, sb)
        h.append((t, pos, vel, p["heading"], p["battery"], p["mode"], p["task_id"]))

    def _state(self, t, i, p, vel, reasons, k, sb):
        cfg, h = self.cfg, self.hist[i]
        speed = np.linalg.norm(vel)
        mode, batt = p["mode"], p["battery"]
        sv = np.sqrt(2) * cfg.vel_sigma
        # --- giá trị hợp lệ ---
        if mode not in (MOVING, IDLE, CHARGING) or not -1 <= batt <= 101:
            reasons[i].add("L2-MODE")
            return
        # --- hướng khớp vận tốc (chỉ khi đang chạy đủ nhanh để hướng có nghĩa) ---
        if mode == MOVING and speed > 5 * sv:
            dth = abs(_wrap(p["heading"] - np.arctan2(vel[1], vel[0])))
            if dth > k * np.hypot(cfg.heading_sigma, cfg.vel_sigma / speed):
                reasons[i].add("L2-HEAD")
        # --- chế độ khớp chuyển động ---
        if mode in (IDLE, CHARGING) and speed > k * sv:
            reasons[i].add("L2-MODE")
        # khai đứng yên thì vị trí GPS phải quanh điểm neo (trung bình các lần đứng yên trước)
        pos = np.array([p["x"], p["y"]])
        if mode in (IDLE, CHARGING):
            a = self.anchor[i]
            if a is not None:
                c = a[0] / a[1]
                if np.linalg.norm(pos - c) > k * cfg.gps_sigma * np.sqrt(1 + 1 / a[1]):
                    reasons[i].add("L2-MODE")
                a[0] = a[0] + pos
                a[1] += 1
            else:
                self.anchor[i] = [pos.copy(), 1]
        else:
            self.anchor[i] = None
        if not h:
            return
        t0, _, _, _, b0, m0, task0 = h[-1]
        dt = t - t0
        db = batt - b0
        # --- pin: chỉ tăng khi sạc, sạc đúng tốc độ ---
        if mode == CHARGING and m0 == CHARGING and batt < 100 - k * sb:
            if abs(db - cfg.batt_charge * dt) > k * sb:
                reasons[i].add("L2-MODE")
        elif mode != CHARGING and db > k * sb:
            reasons[i].add("L2-BATT")
        # --- pin: mức tụt khớp quãng đường khai báo (cửa sổ liên tục, không sạc) ---
        Wb = cfg.batt_window
        if len(h) >= Wb - 1:
            win = list(h)[-(Wb - 1):]
            times = [e[0] for e in win] + [t]
            if (all(e[5] != CHARGING for e in win) and mode != CHARGING
                    and np.isclose(times[-1] - times[0], (Wb - 1) * cfg.dt)):
                speeds = [np.linalg.norm(e[2]) for e in win[1:]] + [speed]
                dist = sum(speeds) * cfg.dt
                expected = cfg.batt_move * dist + cfg.batt_idle * (times[-1] - times[0])
                drop = win[0][4] - batt
                sd = np.hypot(sb, cfg.batt_move * cfg.vel_sigma * cfg.dt * np.sqrt(Wb))
                if abs(drop - expected) > k * sd:
                    reasons[i].add("L2-BATT")
        # --- nhiệm vụ ---
        tid = p["task_id"]
        if self.task_pos is None or not 0 <= tid < len(self.task_pos):
            reasons[i].add("L2-TASK")
            return
        if task0 != tid:
            p_prev = h[-1][1]
            done = (m0 == IDLE and np.linalg.norm(p_prev - self.task_pos[task0])
                    <= k * np.sqrt(2) * cfg.gps_sigma)
            self.bad_task[i] = None if done else tid
        if self.bad_task[i] is not None:
            if tid == self.bad_task[i]:
                reasons[i].add("L2-TASK")         # vẫn giữ nhiệm vụ nhận trái phép
            else:
                self.bad_task[i] = None

    def _forget(self, i):
        self.hist[i].clear()
        self.anchor[i] = self.bad_task[i] = None
        if self.claim.get(self.cur_task[i]) == i:
            del self.claim[self.cur_task[i]]
        self.cur_task[i] = None

    def _tasks(self, accepted, reasons):
        """Sổ nhiệm vụ: mỗi nhiệm vụ một chủ (ai nhận trước là chủ). Robot nhận nhiệm vụ
        mà chủ cũ vẫn đang giữ bị gắn cờ ở mọi bước cho tới khi bỏ nhiệm vụ đó."""
        changed = []
        for i, p in accepted.items():
            tid = p["task_id"]
            if self.cur_task[i] != tid:
                old = self.cur_task[i]
                if old is not None and self.claim.get(old) == i:
                    del self.claim[old]
                self.cur_task[i] = tid
                changed.append(i)
        # cùng bước có nhiều robot nhận một nhiệm vụ: ưu tiên robot đổi nhiệm vụ hợp lệ
        for i in sorted(changed, key=lambda j: self.bad_task[j] is not None):
            tid = self.cur_task[i]
            owner = self.claim.get(tid)
            if owner is None or owner == i or self.cur_task[owner] != tid:
                self.claim[tid] = i
        for i in accepted:
            owner = self.claim.get(self.cur_task[i])
            if owner is not None and owner != i and self.cur_task[owner] == self.cur_task[i]:
                reasons[i].add("L2-TASK")

    # ------------------------------------------------------------------ lớp 3
    def _layer3(self, pos, ranges, reasons):
        cfg, n = self.cfg, self.n
        ok = ~np.isnan(pos[:, 0])
        P = np.nan_to_num(pos)
        D_gps = np.linalg.norm(P[:, None] - P[None], axis=2)
        mask = ok[:, None] & ok[None, :] & ~np.isnan(ranges)
        e = np.where(mask, D_gps - np.nan_to_num(ranges), 0.0)
        self.count = np.where(mask, self.count + 1, 0)
        a = cfg.ewma_alpha
        self.ewma = np.where(self.count == 1, e, (1 - a) * self.ewma + a * e)
        self.ewma[~mask] = 0.0
        k = cfg.k_sigma
        susp = mask & ((np.abs(e) > k * self.sigma_r) |
                       ((self.count >= self.warmup) & (np.abs(self.ewma) > k * self.sigma_s)))
        n_pairs = mask.sum(1)
        n_susp = susp.sum(1)
        vote = (n_pairs >= cfg.min_pairs) & (n_susp > cfg.vote_ratio * n_pairs)
        for i in np.flatnonzero(vote):
            reasons[i].add("L3-CROSS")
        return n_pairs, n_susp

    # ------------------------------------------------------------------ một bước
    def step(self, t, packets, ranges):
        cfg, L, n = self.cfg, self.cfg.layers, self.n
        reasons = [set() for _ in range(n)]
        pos = np.full((n, 2), np.nan)

        accepted = self._layer1(t, packets, reasons)
        for i in range(n):
            if i not in accepted:                     # mất gói (ngoài tầm/bị loại): quên lịch sử
                self._forget(i)
        for i, p in accepted.items():
            pos[i] = (p["x"], p["y"])
        if 2 in L:
            for i in sorted(accepted):
                self._layer2(t, i, accepted[i], reasons)
            if cfg.state_checks:
                self._tasks(accepted, reasons)

        n_pairs = np.zeros(n, dtype=int)
        n_susp = np.zeros(n, dtype=int)
        if 3 in L:
            n_pairs, n_susp = self._layer3(pos, ranges, reasons)

        alarm = np.zeros(n, dtype=bool)
        for i in range(n):
            self.flags[i].append(bool(reasons[i]))
            alarm[i] = sum(self.flags[i]) >= cfg.confirm_k
        return {"reasons": reasons, "alarm": alarm, "pos": pos,
                "n_pairs": n_pairs, "n_susp": n_susp}


class DistributedDetector:
    """Phát hiện phân tán: robot i chỉ nghe gói tin của láng giềng trong tầm liên lạc và
    dùng phép đo khoảng cách mà các láng giềng chia sẻ. Robot j bị kết luận tấn công khi
    hơn observer_ratio số robot đang quan sát j cùng báo động (biểu quyết, LeBlanc 2013).

    Lưu ý khóa: với HMAC, mọi robot phải biết khóa của mọi robot khác -> một robot bị chiếm
    có thể giả mạo gói tin của robot khác. Nên dùng auth="ed25519" ở chế độ này: mỗi robot
    chỉ cần khóa công khai của láng giềng.
    """

    def __init__(self, cfg, keys, task_pos=None):
        self.cfg = cfg
        self.n = len(keys)
        self.local = [Detector(cfg, keys, task_pos) for _ in range(self.n)]
        self._cache = {}
        for d in self.local:      # mỗi gói tin chỉ cần kiểm chữ ký một lần (mô phỏng cho nhanh)
            d._verify = self._cached_verify

    def _cached_verify(self, p, key):
        k = id(p)
        if k not in self._cache:
            self._cache[k] = verify(p, key)
        return self._cache[k]

    def step(self, t, packets, ranges):
        n = self.n
        self._cache = {}
        heard = ~np.isnan(ranges)                     # heard[i, j]: i và j trong tầm của nhau
        by_id = {p.get("id"): p for p in packets}
        votes = np.zeros(n, dtype=int)
        observers = np.zeros(n, dtype=int)
        reasons = [set() for _ in range(n)]
        for i, det in enumerate(self.local):
            nb = np.flatnonzero(heard[i])
            members = set(nb.tolist()) | {i}
            local_pk = [p for j, p in by_id.items() if j in members]
            R = np.full_like(ranges, np.nan)
            idx = np.array(sorted(members))
            R[np.ix_(idx, idx)] = ranges[np.ix_(idx, idx)]
            out = det.step(t, local_pk, R)
            for j in nb:
                observers[j] += 1
                if out["alarm"][j]:
                    votes[j] += 1
                    reasons[j] |= out["reasons"][j]
        alarm = (observers > 0) & (votes > self.cfg.observer_ratio * observers)
        return {"reasons": reasons, "alarm": alarm, "pos": None,
                "n_pairs": observers, "n_susp": votes}


def make_detector(cfg, keys, task_pos=None):
    cls = DistributedDetector if cfg.mode == "distributed" else Detector
    return cls(cfg, keys, task_pos)

"""robot.py - Robot, mô hình cảm biến, trạng thái chia sẻ, đóng gói và ký gói tin.

Gói tin (bản tin trạng thái chia sẻ, tương tự Basic Safety Message của V2X - SAE J2735):
    {id, seq, timestamp,                    # định danh + chống phát lại
     x, y, vx, vy, heading,                 # dữ liệu định vị
     battery, mode, task_id,                # trạng thái chia sẻ
     sig}                                   # thẻ xác thực
sig = HMAC-SHA256(key, payload)  (RFC 2104)   hoặc   Ed25519(sk, payload)  (RFC 8032)

Trạng thái chia sẻ được dùng cho phối hợp nhóm: phân công nhiệm vụ dựa trên pin và
nhiệm vụ đang nhận (Gerkey & Matarić 2004). Robot nói dối trạng thái có thể giành
nhiệm vụ, né việc, hoặc làm cả nhóm phân công sai.
"""
import hashlib
import hmac
import struct

import numpy as np

try:  # Ed25519 là tùy chọn: chỉ cần khi Config.auth == "ed25519"
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (Ed25519PrivateKey,
                                                                   Ed25519PublicKey)
except ImportError:  # pragma: no cover
    Ed25519PrivateKey = Ed25519PublicKey = InvalidSignature = None

# Chế độ hoạt động
MOVING, IDLE, CHARGING = 0, 1, 2
MODE_NAMES = {MOVING: "moving", IDLE: "idle", CHARGING: "charging"}

FIELDS = ("id", "seq", "timestamp", "x", "y", "vx", "vy", "heading",
          "battery", "mode", "task_id")
_FMT = "<2i7d2i"


# ---------------------------------------------------------------- xác thực
def _payload(p):
    """Mã hóa nhị phân cố định các trường cần ký (tránh lỗi làm tròn khi dùng JSON)."""
    return struct.pack(_FMT, p["id"], p["seq"], p["timestamp"], p["x"], p["y"],
                       p["vx"], p["vy"], p["heading"], p["battery"],
                       p["mode"], p["task_id"])


def make_credentials(rid, seed, scheme="hmac"):
    """Trả về (khóa ký của robot, khóa kiểm tra của bên nhận).

    - hmac   : khóa đối xứng chia sẻ trước, hai khóa giống nhau.
    - ed25519: khóa bí mật chỉ robot giữ, bên nhận chỉ có khóa công khai
               -> bên nhận không giả mạo được gói tin, có tính chống chối bỏ.
    Mô phỏng dẫn xuất khóa từ seed để chạy lặp lại được; thực tế dùng os.urandom(32).
    """
    material = hashlib.sha256(f"de16-key-{seed}-{rid}".encode()).digest()
    if scheme == "hmac":
        return material, material
    if scheme == "ed25519":
        if Ed25519PrivateKey is None:
            raise ImportError("Cần cài 'cryptography' để dùng Ed25519: pip install cryptography")
        sk = Ed25519PrivateKey.from_private_bytes(material)
        return sk, sk.public_key()
    raise ValueError(f"Lược đồ xác thực không hợp lệ: {scheme}")


def sign(p, cred):
    data = _payload(p)
    if isinstance(cred, bytes):
        p["sig"] = hmac.new(cred, data, hashlib.sha256).hexdigest()
    else:
        p["sig"] = cred.sign(data).hex()
    return p


def verify(p, cred):
    try:
        data = _payload(p)
        tag = bytes.fromhex(p.get("sig", ""))
    except (KeyError, TypeError, ValueError, struct.error):
        return False                      # gói tin thiếu trường / sai kiểu -> từ chối
    if isinstance(cred, bytes):
        return hmac.compare_digest(hmac.new(cred, data, hashlib.sha256).digest(), tag)
    try:
        cred.verify(tag, data)
        return True
    except InvalidSignature:
        return False


# ---------------------------------------------------------------- bảng nhiệm vụ
class TaskBoard:
    """Bảng nhiệm vụ chung: mỗi điểm nhiệm vụ chỉ một robot được nhận tại một thời điểm."""

    def __init__(self, cfg, rng):
        n = max(cfg.n_tasks, cfg.n_robots + 1)          # luôn còn nhiệm vụ trống
        self.pos = rng.uniform(0, cfg.area, (n, 2))
        self.owner = np.full(n, -1)
        self.rng = rng

    def claim(self, rid):
        free = np.flatnonzero(self.owner == -1)
        tid = int(self.rng.choice(free))
        self.owner[tid] = rid
        return tid

    def release(self, tid):
        self.owner[tid] = -1


# ---------------------------------------------------------------- robot
class Robot:
    def __init__(self, rid, cfg, rng, board, scheme="hmac"):
        self.id = rid
        self.cfg = cfg
        self.rng = rng
        self.board = board
        self.pos = rng.uniform(0, cfg.area, 2)          # vị trí thật
        self.vel = np.zeros(2)
        self.heading = rng.uniform(-np.pi, np.pi)
        self.speed = rng.uniform(0.5, 1.0) * cfg.v_max
        self.battery = rng.uniform(*cfg.batt_init)      # pin thật (%)
        self.mode = MOVING
        self.task = board.claim(rid)
        self.idle_left = 0
        self.key, self.verify_key = make_credentials(rid, cfg.seed, scheme)
        self.seq = 0
        self.gps_offset = np.zeros(2)                   # do kẻ tấn công GPS spoofing đặt

    def move(self):
        cfg = self.cfg
        dt = cfg.dt
        # --- chuyển chế độ ---
        if self.mode == CHARGING and self.battery >= cfg.batt_full:
            self.mode = MOVING
        elif self.mode != CHARGING and self.battery < cfg.batt_low:
            self.mode = CHARGING
        if self.mode == IDLE:
            self.idle_left -= 1
            if self.idle_left <= 0:                     # xong nhiệm vụ -> nhận nhiệm vụ mới
                self.board.release(self.task)
                self.task = self.board.claim(self.id)
                self.mode = MOVING

        # --- chuyển động + pin ---
        if self.mode == MOVING:
            d = self.board.pos[self.task] - self.pos
            dist = np.linalg.norm(d)
            step = min(self.speed * dt, dist)
            self.vel = d / max(dist, 1e-9) * step / dt
            self.pos = self.pos + self.vel * dt
            self.heading = float(np.arctan2(self.vel[1], self.vel[0])) if step > 0 else self.heading
            self.battery -= cfg.batt_move * step + cfg.batt_idle * dt
            if dist <= self.speed * dt:                 # tới điểm nhiệm vụ
                self.mode, self.idle_left = IDLE, cfg.idle_steps
        else:
            self.vel = np.zeros(2)
            if self.mode == CHARGING:
                self.battery = min(100.0, self.battery + cfg.batt_charge * dt)
            else:
                self.battery -= cfg.batt_idle * dt
        self.battery = max(self.battery, 0.0)

    def gps(self):
        """GPS = vị trí thật + độ lệch giả mạo (nếu có) + nhiễu."""
        return self.pos + self.gps_offset + self.rng.normal(0, self.cfg.gps_sigma, 2)

    def make_report(self, t):
        """Bản tin trạng thái chưa ký. Vận tốc lấy từ odometry, hướng từ IMU (không phụ thuộc GPS)."""
        cfg = self.cfg
        g = self.gps()
        v = self.vel + self.rng.normal(0, cfg.vel_sigma, 2)
        h = self.heading + self.rng.normal(0, cfg.heading_sigma)
        self.seq += 1
        return {"id": self.id, "seq": self.seq, "timestamp": float(t),
                "x": float(g[0]), "y": float(g[1]), "vx": float(v[0]), "vy": float(v[1]),
                "heading": float(np.angle(np.exp(1j * h))),
                "battery": float(self.battery + self.rng.normal(0, cfg.batt_sigma)),
                "mode": int(self.mode), "task_id": int(self.task)}


def measure_ranges(robots, cfg, rng):
    """Đo khoảng cách UWB giữa mọi cặp: khoảng cách thật + nhiễu, NaN nếu ngoài tầm.
    Giả định: đo theo thời gian bay hai chiều (two-way ranging, distance bounding
    - Brands & Chaum 1993) nên kẻ tấn công không rút ngắn được khoảng cách đo."""
    P = np.array([r.pos for r in robots])
    D = np.linalg.norm(P[:, None] - P[None], axis=2)
    noise = np.triu(rng.normal(0, cfg.range_sigma, D.shape), 1)
    R = D + noise + noise.T
    R[D > cfg.range_max] = np.nan
    np.fill_diagonal(R, np.nan)
    return R

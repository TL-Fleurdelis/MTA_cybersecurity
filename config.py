"""config.py - Tham số mô phỏng và phát hiện.

Đơn vị: mét, giây, phần trăm pin (%).
"""
from dataclasses import dataclass, field


@dataclass
class Config:
    # --- Môi trường ---
    n_robots: int = 10
    area: float = 80.0          # vùng hoạt động area x area (m)
    dt: float = 1.0             # chu kỳ gửi gói tin (s)
    steps: int = 150            # số bước mô phỏng
    v_max: float = 2.0          # vận tốc tối đa của robot (m/s)
    seed: int = 0

    # --- Cảm biến định vị ---
    gps_sigma: float = 2.0      # nhiễu GPS mỗi trục (m)
    range_sigma: float = 0.2    # nhiễu đo khoảng cách UWB (m)
    range_max: float = 50.0     # tầm đo khoảng cách = tầm liên lạc (m)
    vel_sigma: float = 0.1      # nhiễu vận tốc từ odometry (m/s)
    heading_sigma: float = 0.05  # nhiễu hướng từ IMU/la bàn (rad)

    # --- Trạng thái chia sẻ: pin, chế độ, nhiệm vụ ---
    n_tasks: int = 30           # số điểm nhiệm vụ trên bảng nhiệm vụ chung
    batt_init: tuple = (40.0, 100.0)   # pin ban đầu ngẫu nhiên trong khoảng (%)
    batt_move: float = 0.15     # tiêu hao khi di chuyển (%/m)
    batt_idle: float = 0.02     # tiêu hao nền (%/s)
    batt_charge: float = 2.0    # tốc độ sạc (%/s)
    batt_low: float = 20.0      # dưới ngưỡng này robot dừng lại sạc
    batt_full: float = 95.0     # sạc đến ngưỡng này thì làm việc tiếp
    batt_sigma: float = 0.1     # nhiễu đo pin (%)
    idle_steps: int = 3         # số bước dừng tại điểm nhiệm vụ trước khi nhận nhiệm vụ mới

    # --- Xác thực thông điệp ---
    auth: str = "hmac"          # "hmac" (HMAC-SHA256, RFC 2104) | "ed25519" (chữ ký số, RFC 8032)

    # --- Lớp 1: toàn vẹn truyền ---
    max_age: float = 2.0        # gói tin cũ hơn max_age giây bị loại

    # --- Lớp 2: hợp lý vật lý + nhất quán trạng thái ---
    l2_k: float = 4.0           # hệ số ngưỡng theo độ lệch chuẩn nhiễu
    l2_window: int = 5          # cửa sổ (bước) so vận tốc khai báo với độ dịch chuyển GPS
    state_checks: bool = True   # bật kiểm tra trạng thái chia sẻ (pin, chế độ, hướng, nhiệm vụ)
    batt_window: int = 10       # cửa sổ (bước) đối chiếu mức tụt pin với quãng đường khai báo

    # --- Lớp 3: đối chiếu chéo ---
    k_sigma: float = 3.0        # ngưỡng residual = k_sigma * sigma
    vote_ratio: float = 0.5     # nghi ngờ ở hơn 50% số cặp -> bị tấn công
    min_pairs: int = 3          # cần ít nhất 3 cặp mới đủ căn cứ biểu quyết
    ewma_alpha: float = 0.1     # hệ số làm mượt theo thời gian (bắt spoofing trôi dần)

    # --- Quyết định cuối ---
    confirm_k: int = 3          # báo động khi bị gắn cờ ở >= 3 ...
    confirm_m: int = 5          # ... trong 5 bước gần nhất
    layers: tuple = (1, 2, 3)   # các lớp được bật

    # --- Kiến trúc phát hiện ---
    mode: str = "central"       # "central" (trạm trung tâm) | "distributed" (mỗi robot tự kiểm tra láng giềng)
    observer_ratio: float = 0.5  # phân tán: kết luận khi hơn 50% robot quan sát cùng báo động

    # --- Tấn công: danh sách dict, xem attacks.py ---
    # ví dụ: [{"type": "spoof_drift", "targets": [3], "start": 50, "magnitude": 0.5}]
    attacks: list = field(default_factory=list)

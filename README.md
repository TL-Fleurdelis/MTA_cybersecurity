# Đề 16 – Nghiên cứu kiểm chứng tính toàn vẹn dữ liệu định vị và trạng thái chia sẻ giữa robot

Mô phỏng bằng **Python** (numpy, matplotlib, hmac, hashlib, cryptography) cho một nhóm robot
liên tục chia sẻ **bản tin trạng thái** gồm dữ liệu định vị (vị trí, vận tốc, hướng) và trạng thái
vận hành (pin, chế độ, nhiệm vụ). Bộ kiểm chứng 3 lớp phát hiện bản tin bị sửa, bị phát lại, GPS
bị đánh lừa và robot bị chiếm quyền nói dối về vị trí hoặc trạng thái.

Tổng quan tài liệu và 26 tài liệu tham khảo: [`docs/tong_quan_tai_lieu.md`](docs/tong_quan_tai_lieu.md).

## Cài đặt

Cần Python 3.9 trở lên. Trên Ubuntu/Debian lệnh là `python3` (không có `python`).

**Cách 1 – Ubuntu/Debian, cài bằng apt** (đơn giản nhất):

```bash
sudo apt update
sudo apt install python3-numpy python3-matplotlib python3-pil python3-cryptography \
                 python3-pytest fonts-dejavu-core
```

`fonts-dejavu-core` cung cấp font có đủ dấu tiếng Việt cho biểu đồ. Nếu vẫn thấy cảnh báo
`Glyph ... missing from font`, xóa bộ nhớ đệm font của matplotlib rồi chạy lại:
`rm -rf ~/.cache/matplotlib`.

**Cách 2 – mọi hệ điều hành, cài bằng pip trong môi trường ảo (venv):**
**Lưu ý: de16 là tên folder chứa nội dung bài tập, tên folder có thể khác**
```bash
cd de16
python3 -m venv .venv                     # Ubuntu có thể cần: sudo apt install python3-venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Thư viện dùng: `numpy`, `matplotlib`, `pillow` (xuất GIF), `cryptography` (chữ ký Ed25519),
`pytest` (kiểm thử). `hmac`, `hashlib`, `struct`, `csv` có sẵn trong Python.

## Chạy

**Mọi lệnh đều chạy bên trong thư mục `de16`** (`cd de16` trước).

```bash
cd de16
python3 simulation.py demo                # kịch bản liền mạch: sửa gói tin -> GPS spoofing
python3 simulation.py demo_state          # khai pin giả -> khai đang sạc -> giành nhiệm vụ
python3 simulation.py battery             # từng kịch bản: normal | tamper | replay | spoof |
                                          #   compromised | battery | mode | task
python3 simulation.py demo --distributed --ed25519   # phát hiện phân tán giữa robot, chữ ký Ed25519
python3 experiments.py                    # toàn bộ thí nghiệm (~10 phút), ghi results/*.csv
python3 experiments.py --quick            # 5 seed thay vì 20 (~3 phút)
python3 experiments.py arch auth          # chỉ chạy vài thí nghiệm
python3 plots.py                          # vẽ biểu đồ vào figures/ (đọc từ results/*.csv)
python3 -m pytest                         # 33 kiểm thử đơn vị
```

`pytest.ini` giới hạn pytest chỉ chạy thư mục `tests/`. Nếu chạy pytest từ thư mục khác (ví dụ
thư mục home) nó sẽ quét cả các dự án khác, nên luôn `cd de16` trước.

## Xem kết quả ở đâu

| Lệnh | Kết quả | Xem bằng |
|---|---|---|
| `simulation.py <kịch bản>` | In ra **terminal**: robot nào bị báo động, lúc nào, lý do (`L1-AUTH`, `L2-BATT`, `L3-CROSS`…), số báo động đúng/giả | Đọc ngay trên terminal |
| `experiments.py` | Bảng số liệu trong **`results/*.csv`**: TPR (tỷ lệ phát hiện), FPR (báo động giả), delay (thời gian phát hiện, s) | LibreOffice Calc, Excel, hoặc `column -s, -t < results/ablation.csv` |
| `plots.py` | Biểu đồ **`figures/*.png`** và animation **`figures/demo.gif`**, **`figures/demo_state.gif`** | Trình xem ảnh: `xdg-open figures/ablation.png`; GIF mở bằng trình duyệt: `firefox figures/demo_state.gif` |
| `pytest` | Dòng cuối `33 passed` là đạt | Terminal |

Ý nghĩa từng file kết quả:

| CSV | Hình | Nội dung |
|---|---|---|
| `ablation.csv` | `ablation.png` | Tỷ lệ phát hiện 8 kiểu tấn công khi bật lần lượt từng lớp (bảng chính của báo cáo) |
| `arch.csv` | `arch.png` | Tập trung (HMAC) so với phân tán giữa robot (Ed25519) |
| `auth.csv` | – | Thời gian ký/kiểm tra và kích thước thẻ của HMAC và Ed25519 |
| `n_robots.csv` | `n_robots.png` | Ảnh hưởng của số robot (5, 10, 20) |
| `n_targets.csv` | `n_targets.png` | Nhiều robot bị tấn công cùng lúc |
| `gps_noise.csv` | `gps_noise.png` | Ảnh hưởng của nhiễu GPS |
| `strength.csv` | `strength.png` | Ảnh hưởng của cường độ spoofing |
| `roc.csv` | `roc.png` | Đường ROC khi quét ngưỡng lớp 3 |
| – | `state.png` | Pin khai báo so với pin thật; khai "đang sạc" nhưng vẫn chạy |
| – | `vote.png` | Biểu quyết lớp 3 theo thời gian |
| – | `trajectories.png` | Quỹ đạo các robot |

Thư mục `results/` và `figures/` đã có sẵn kết quả chạy đầy đủ (20 seed), nên có thể xem ngay
mà không cần chạy lại. Chạy lại sẽ ghi đè.

## Cấu trúc

| File | Nội dung |
|---|---|
| `config.py` | Toàn bộ tham số: nhiễu cảm biến, mô hình pin, ngưỡng, lớp bật/tắt, lược đồ xác thực, kiến trúc |
| `robot.py` | Robot, bảng nhiệm vụ chung, mô hình pin/chế độ, GPS (σ=2 m), UWB (σ=0.2 m, tầm 50 m), đóng gói và ký bản tin (HMAC-SHA256 hoặc Ed25519) |
| `attacks.py` | 8 kiểu tấn công: 5 vào dữ liệu định vị, 3 vào trạng thái chia sẻ |
| `detector.py` | Bộ kiểm chứng 3 lớp, bản tập trung (`Detector`) và bản phân tán giữa robot (`DistributedDetector`) |
| `simulation.py` | Vòng lặp mô phỏng, kịch bản demo, đánh giá |
| `experiments.py` | 8 thí nghiệm, xuất CSV |
| `plots.py` | Biểu đồ và animation |
| `tests/` | Kiểm thử pytest: xác thực, từng tấn công, mô hình pin, bảng nhiệm vụ |
| `docs/tong_quan_tai_lieu.md` | Tổng quan nghiên cứu liên quan, so sánh, tài liệu tham khảo |

## Bản tin chia sẻ

```
{id, seq, timestamp,              định danh, chống phát lại
 x, y, vx, vy, heading,           dữ liệu định vị (GPS, odometry, IMU)
 battery, mode, task_id,          trạng thái chia sẻ (mode: moving | idle | charging)
 sig}                             HMAC-SHA256 (32 B) hoặc Ed25519 (64 B) trên 72 byte nhị phân
```

Bản tin này tương tự CAM (ETSI) / BSM (SAE J2735) trong giao thông hợp tác. Nhóm robot dùng nó để
phân công nhiệm vụ: mỗi robot nhận một điểm nhiệm vụ trên bảng chung, tới nơi thì dừng 3 s rồi nhận
nhiệm vụ mới, pin dưới 20% thì dừng sạc tới 95%. Pin tiêu hao 0.15 %/m và 0.02 %/s.

## Mô hình đe dọa

| Kẻ tấn công | Năng lực | Tấn công mô phỏng |
|---|---|---|
| Trên kênh truyền | Đọc, sửa, chặn, phát lại gói tin; **không có khóa** | `tamper`, `replay` |
| GPS spoofing | Làm lệch GPS của robot mục tiêu; bản tin vẫn ký hợp lệ | `spoof_sudden` (30 m), `spoof_drift` (0.5 m/s) |
| Robot bị chiếm quyền (Byzantine) | **Có khóa**; nói dối nhất quán | `compromised`: vị trí giả trôi 0.5 m/s, vận tốc và hướng khớp quỹ đạo giả |
| | | `state_battery`: khai pin không tụt, để được giao việc / né lệnh về sạc |
| | | `state_mode`: khai "đang sạc", vận tốc 0, pin tăng đúng tốc độ sạc, nhưng thực tế vẫn chạy |
| | | `state_task`: giành nhiệm vụ robot khác đang làm |

Giả định: khoảng cách UWB đo bằng thời gian bay hai chiều (distance bounding) nên không ai làm
ngắn đi được; bộ kiểm chứng biết mô hình năng lượng của robot và bảng nhiệm vụ.

## Cơ chế kiểm chứng

1. **Lớp 1 – toàn vẹn thông điệp:** kiểm tra HMAC/chữ ký, `seq` phải tăng, `timestamp` không cũ quá 2 s.
2. **Lớp 2 – hợp lý vật lý và nhất quán trạng thái** (theo từng robot, theo thời gian):
   - `L2-JUMP`: bước nhảy vị trí ≤ `v_max·dt + 4·√2·σ_GPS`
   - `L2-VEL`: vận tốc khai báo trung bình 5 bước khớp độ dịch chuyển GPS
   - `L2-HEAD`: hướng khai báo khớp hướng vector vận tốc
   - `L2-MODE`: `idle`/`charging` ⇒ vận tốc ≈ 0 và GPS quanh điểm neo; `charging` ⇒ pin tăng đúng 2 %/s
   - `L2-BATT`: pin chỉ tăng khi sạc; mức tụt trong 10 s khớp quãng đường khai báo theo mô hình năng lượng
   - `L2-TASK`: mỗi nhiệm vụ một chủ; chỉ đổi nhiệm vụ sau khi đã tới và dừng ở điểm cũ
3. **Lớp 3 – đối chiếu chéo giữa robot:** `residual_ij = d_GPS − d_UWB`, σ_r = √(2σ_GPS² + σ_UWB²).
   Cặp nghi ngờ nếu `|residual| > 3σ_r` (tức thời) hoặc `|EWMA(residual)| > 3σ_EWMA` (trôi dần,
   α = 0.1). Robot bị tấn công nếu nghi ngờ ở **> 50%** số cặp (cần ≥ 3 cặp).
4. **Quyết định:** báo động khi bị gắn cờ ở ≥ 3 trong 5 bước gần nhất.

Ý tưởng xuyên suốt: **trạng thái → chuyển động → vị trí → phép đo vật lý của láng giềng.**
Muốn nói dối về pin hay chế độ mà qua được L2, robot phải nói dối luôn về vận tốc. Vận tốc giả
lại mâu thuẫn với GPS, nên phải giả tiếp vị trí, và vị trí giả mâu thuẫn với khoảng cách UWB mà
các robot láng giềng đo được (L3).

**Hai kiến trúc** (`Config.mode`):
- `central`: một trạm nhận mọi bản tin và phép đo.
- `distributed`: mỗi robot chạy bộ kiểm chứng riêng trên các láng giềng trong tầm 50 m, dùng phép
  đo khoảng cách láng giềng chia sẻ. Robot j bị kết luận tấn công khi hơn 50% robot đang quan sát
  j cùng báo động. Chế độ này nên dùng Ed25519: với HMAC, mọi robot phải biết khóa của nhau nên
  một robot bị chiếm có thể giả mạo bản tin của robot khác.

## Kết quả chính (10 robot, 20 seed, 1 robot bị tấn công)

**Ablation** (`results/ablation.csv`, `figures/ablation.png`), tỷ lệ phát hiện TPR:

| Tấn công | L1 | L1+L2 định vị | L1+L2 định vị+trạng thái | L1+L2+L3 | Thời gian phát hiện (đủ lớp) |
|---|---|---|---|---|---|
| Sửa gói tin | 100% | 100% | 100% | 100% | 2.0 s |
| Phát lại | 100% | 100% | 100% | 100% | 2.0 s |
| Spoof đột ngột 30 m | 0% | 100% | 100% | 100% | 2.0 s |
| Spoof trôi dần 0.5 m/s | 0% | 0% | 95% | 100% | 16.9 s |
| Robot bị chiếm (vị trí) | 0% | 0% | 100% | 100% | 14.2 s |
| Khai pin giả | 0% | 0% | 100% | 100% | 4.9 s |
| Khai chế độ giả | 0% | 20% | 100% | 100% | 10.6 s |
| Giành nhiệm vụ | 0% | 0% | 100% | 100% | 2.0 s |

Báo động giả (FPR) với đủ 3 lớp: 0.6–1.7% ở 10 robot, 0% ở 20 robot, 6.3% ở 5 robot.

Nhận xét cho báo cáo:
- Mỗi lớp bắt một nhóm tấn công mà lớp trước bỏ sót. **Ba tấn công trạng thái chỉ bị bắt khi bật
  kiểm tra trạng thái**: tắt nó đi thì khai pin giả và giành nhiệm vụ lọt qua cả 3 lớp (có kiểm thử
  `test_state_checks_needed_for_state_attacks`).
- Kiểm tra trạng thái còn **gián tiếp bắt được tấn công vị trí** (spoof trôi dần 95%, robot bị
  chiếm 100%, nhưng chậm hơn: 41.5 s và 21.1 s). Robot khai "idle" tại điểm nhiệm vụ nhưng GPS cứ
  trôi, hoặc khai đã xong nhiệm vụ khi vị trí khai báo cách điểm nhiệm vụ quá xa. Lớp 3 rút thời
  gian xuống 16.9 s và 14.2 s.
- **Phân tán giữa robot** (`figures/arch.png`): TPR 100% với cả 8 tấn công, chậm hơn tập trung
  dưới 1 s, FPR 1.1% so với 0.8% (10 robot). Mỗi robot chỉ thấy láng giềng nên có ít cặp đối
  chiếu hơn.
- **Chi phí xác thực** (`results/auth.csv`, CPython trên máy chạy thử): HMAC ký 1.41 µs, kiểm tra
  1.53 µs, thẻ 32 B. Ed25519 ký 26.9 µs, kiểm tra 83.7 µs, thẻ 64 B. Thời gian đo phụ thuộc máy,
  chạy lại `python3 experiments.py auth` sẽ ra số hơi khác. Cả hai đều rất nhỏ so với chu kỳ
  1 s; Ed25519 đổi chi phí lấy tính chống chối bỏ.
- 5 robot là điểm yếu: ít láng giềng trong tầm 50 m nên biểu quyết dễ sai. 2–3 robot bị tấn công
  cùng lúc trong nhóm 5 làm FPR lên 62–100% (robot tốt bị đa số kẻ xấu "tố cáo"), đúng giới hạn lý
  thuyết của biểu quyết đa số (LeBlanc et al., 2013). Với 20 robot, 3 kẻ tấn công vẫn giữ FPR 0%.
- Nhiễu GPS lớn làm phát hiện trôi dần chậm hơn (11.7 s ở σ=1 m lên 26.8 s ở σ=5 m), vì ngưỡng tỉ lệ với σ.
- ROC (`figures/roc.png`, spoof trôi 0.2 m/s, phải phát hiện trong 30 s): ở ngưỡng 3σ, 10 robot đạt
  TPR 75% với FPR 1.7%; hạ về 2.5σ được TPR 85% với FPR 3.3%.

## Hạn chế và hướng phát triển

- Tấn công dịch chuyển **cả bầy** cùng một vector giữ nguyên mọi khoảng cách, nên lớp 3 không phát
  hiện được (trường hợp "tấn công không phát hiện được" của Pasqualetti et al., 2013). Hướng khắc
  phục: robot neo hoặc trạm gốc có vị trí tin cậy.
- Bộ kiểm chứng cần biết mô hình năng lượng. Robot thật tiêu hao pin phụ thuộc tải và địa hình,
  nên cần ước lượng mô hình trực tuyến và nới ngưỡng `L2-BATT`.
- Nhiễu GPS mô phỏng là nhiễu trắng; GPS thật có nhiễu tương quan theo thời gian, cần chỉnh lại σ_EWMA.
- Chế độ phân tán giả định láng giềng chia sẻ phép đo khoảng cách trung thực; robot bị chiếm có
  thể khai sai phép đo hoặc "tố cáo" robot tốt. Cần kiểm tra chéo hai đầu phép đo và điều kiện
  r-robustness của đồ thị.
- Chưa mô phỏng phân phối và thu hồi khóa. Có thể mở rộng sang ROS 2 + SROS2 hoặc PX4/Gazebo
  (MAVLink 2 signing tương ứng lớp 1).

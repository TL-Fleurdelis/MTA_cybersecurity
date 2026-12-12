# Tổng quan tài liệu – Kiểm chứng tính toàn vẹn dữ liệu định vị và trạng thái chia sẻ giữa robot

Tài liệu này tóm tắt các hướng nghiên cứu liên quan, chỉ ra đề tài kế thừa gì từ từng hướng và
mã nguồn hiện thực ý tưởng đó ở đâu. Danh mục tài liệu đầy đủ ở cuối (mục 7), đánh số [n].

## 1. Bài toán

Trong hệ đa robot (multi-robot system, swarm), mỗi robot định kỳ phát một **bản tin trạng thái**
cho các robot khác và cho trạm điều phối: vị trí, vận tốc, hướng, mức pin, chế độ hoạt động,
nhiệm vụ đang nhận. Cả nhóm dựa vào các bản tin này để tránh va chạm, giữ đội hình và phân công
nhiệm vụ [7], [23]. Cách làm này giống bản tin CAM của ETSI [21] và BSM của SAE J2735 trong giao
thông hợp tác, cũng là những bản tin phát quảng bá chứa vị trí, tốc độ, hướng và trạng thái xe.

Nếu dữ liệu chia sẻ bị sai lệch, dù do kẻ tấn công trên kênh truyền, do cảm biến bị đánh lừa
(GPS spoofing) hay do chính một robot bị chiếm quyền, cả nhóm sẽ ra quyết định sai. *Kiểm chứng
tính toàn vẹn* ở đây có hai nghĩa:

1. **Toàn vẹn thông điệp**: bản tin nhận được đúng là bản robot đã gửi, không bị sửa, không bị phát lại.
2. **Toàn vẹn ngữ nghĩa (plausibility)**: nội dung bản tin khớp với thực tế vật lý. Bản tin có
   chữ ký hợp lệ vẫn có thể sai, khi cảm biến bị lừa hoặc khi người gửi nói dối.

Mật mã chỉ giải quyết được nghĩa thứ nhất. Nghĩa thứ hai cần kiểm tra tính hợp lý và đối chiếu
chéo, là trọng tâm của các nghiên cứu về *misbehavior detection* [18]–[20].

## 2. Xác thực thông điệp (lớp 1)

- **HMAC** [1] dùng khóa đối xứng, rất nhanh (ký 1.41 µs, kiểm tra 1.53 µs mỗi gói theo `results/auth.csv`).
  MAVLink 2, giao thức phổ biến của UAV/robot (PX4, ArduPilot), dùng chính cơ chế này: chữ ký
  SHA-256 rút gọn 48 bit, kèm timestamp 48 bit chống phát lại [12]. Hạn chế là bên kiểm tra
  giữ cùng khóa nên có thể giả mạo bản tin, và không có tính chống chối bỏ.
- **Chữ ký số Ed25519** [2], [3]: robot giữ khóa bí mật, bên nhận chỉ cần khóa công khai. Chi
  phí cao hơn (ký 26.9 µs, kiểm tra 83.7 µs theo `results/auth.csv`) nhưng chống chối bỏ được, và đây là điều kiện
  bắt buộc khi kiểm tra phân tán: nếu dùng HMAC, mọi robot phải biết khóa của mọi robot khác.
  Giao thông hợp tác dùng chữ ký ECDSA theo IEEE 1609.2 [22]. ROS 2 dùng DDS-Security với
  chứng chỉ X.509 qua bộ công cụ SROS2 [11].
- **Chống phát lại**: số thứ tự tăng dần và nhãn thời gian còn mới [12]. Mo & Sinopoli [26]
  chỉ ra phát lại là tấn công nguy hiểm với hệ điều khiển vì dữ liệu cũ vẫn "hợp lệ".

→ Hiện thực: `robot.py` (`sign`, `verify`, `make_credentials`), `detector.py` (`_layer1`),
tùy chọn `Config.auth = "hmac" | "ed25519"`.

## 3. Tấn công vào dữ liệu định vị

- **GPS spoofing**: tín hiệu GNSS dân sự không được xác thực, nên kẻ tấn công phát tín hiệu giả
  để kéo vị trí nạn nhân lệch dần mà không gây bước nhảy [13]–[15]. Kerns và cộng sự [14] đã chiếm
  quyền điều khiển một UAV thật bằng cách này. Vì robot ký bản tin bằng chính vị trí sai, chữ ký
  vẫn hợp lệ, nên lớp 1 không phát hiện được.
- **Robot bị chiếm quyền (Byzantine)** [4]: có khóa hợp lệ, cố ý gửi dữ liệu giả nhất quán (vị
  trí, vận tốc, hướng khớp nhau) để qua mặt các kiểm tra đơn lẻ. Bài toán đồng thuận chịu lỗi
  Byzantine trên mạng robot được LeBlanc và cộng sự [5] phân tích. Kết quả quan trọng của họ là
  biểu quyết theo láng giềng chỉ đúng khi số kẻ xấu trong vùng lân cận đủ nhỏ, so với độ kết nối
  của đồ thị (khái niệm *r-robustness*).

## 4. Kiểm tra tính hợp lý và đối chiếu chéo (lớp 2, lớp 3)

- **Kiểm tra hợp lý theo thời gian** (vận tốc tối đa, bước nhảy, vận tốc khai báo khớp độ dịch
  chuyển) là nhóm phương pháp cơ bản trong khảo sát của van der Heijden và cộng sự [19] và trong
  bộ dữ liệu VeReMi [20]. → `detector.py`, các luật `L2-JUMP`, `L2-VEL`, `L2-HEAD`.
- **Xác minh vị trí bằng đo khoảng cách vật lý**: Leinmüller và cộng sự [18] dùng cường độ tín
  hiệu và cảm biến của nút láng giềng để xác minh vị trí khai báo. Čapkun & Hubaux [17] đề xuất
  *verifiable multilateration* dựa trên *distance bounding* [16]: đo thời gian bay hai chiều,
  nên kẻ tấn công có thể làm khoảng cách đo dài ra nhưng không làm ngắn đi được. UWB two-way
  ranging trong đề tài dựa trên giả định này. Gil và cộng sự [6] dùng "dấu vân tay" kênh WiFi
  vật lý để phát hiện robot giả mạo danh tính (Sybil) trong mạng đa robot. Ý tưởng chung là dùng
  **một đại lượng vật lý mà kẻ tấn công không kiểm soát được** làm mốc tin cậy.
  → `robot.py:measure_ranges`, `detector.py:_layer3`.
- **Phát hiện thay đổi theo thời gian**: spoofing trôi dần cho từng mẫu residual rất nhỏ, nên
  cần tích lũy. Đề tài dùng EWMA của Roberts [24], ngưỡng σ·√(α/(2−α)). Pasqualetti và cộng sự
  [25] chứng minh giới hạn lý thuyết: tấn công giữ đầu ra luôn nhất quán với một quỹ đạo hợp lệ
  ("undetectable attack") thì không bộ phát hiện nào bắt được. Trong đề tài, đó chính là trường
  hợp cả bầy bị dịch chuyển cùng một vector (xem mục Hạn chế trong README).
- **Biểu quyết đa số / phát hiện phân tán**: mỗi robot tự kiểm tra láng giềng, kết luận bằng
  biểu quyết [5], [9]. Strobel và cộng sự [9] dùng blockchain để loại bỏ robot Byzantine trong
  quyết định tập thể của bầy. → `detector.py:DistributedDetector`, `Config.mode = "distributed"`.

## 5. Trạng thái chia sẻ ngoài vị trí

Phần lớn nghiên cứu misbehavior detection tập trung vào vị trí và vận tốc. Tuy vậy, khảo sát an
ninh robot [8], [10] và phân loại hệ đa robot bền vững [7] đều nêu rằng robot bị chiếm có thể
**nói dối về khả năng và trạng thái** của mình để thao túng phân công nhiệm vụ. Phân công nhiệm
vụ đa robot (Gerkey & Matarić [23]) thường dựa trên chi phí và năng lực mà robot tự khai, trong
đó có mức pin. Đề tài mở rộng ý tưởng kiểm tra hợp lý sang trạng thái, bằng cách **ràng buộc
trạng thái vào chuyển động**:

| Trường | Luật kiểm chứng | Căn cứ |
|---|---|---|
| `battery` | Chỉ tăng khi `mode = charging`; mức tụt trong 10 s khớp mô hình năng lượng (hệ số %/m × quãng đường khai báo + tiêu hao nền) | Mô hình năng lượng đã biết của robot |
| `mode` | `idle`/`charging` ⇒ vận tốc ≈ 0 và GPS dao động quanh điểm neo; `charging` ⇒ pin tăng đúng tốc độ sạc | Nhất quán chế độ ↔ chuyển động |
| `heading` | Khớp hướng vector vận tốc khi đang chạy | IMU ↔ odometry |
| `task_id` | Mỗi nhiệm vụ một chủ (sổ nhiệm vụ); chỉ đổi nhiệm vụ sau khi đã tới và dừng ở điểm cũ | Bảng nhiệm vụ chung [23] |

Ý chính: muốn nói dối về trạng thái mà không bị lớp 2 bắt, kẻ tấn công phải nói dối luôn về
chuyển động. Khi đó vận tốc giả mâu thuẫn với GPS (L2-VEL); muốn che tiếp thì phải giả cả vị
trí, và vị trí giả lại mâu thuẫn với khoảng cách UWB mà láng giềng đo được (L3). Chuỗi ràng buộc
**trạng thái → chuyển động → vị trí → phép đo vật lý của láng giềng** là đóng góp chính của bài.

## 6. Vị trí của đề tài so với các nghiên cứu

| Hướng | Đại diện | Đề tài kế thừa | Đề tài khác/giản lược |
|---|---|---|---|
| Xác thực bản tin | MAVLink 2 signing [12], IEEE 1609.2 [22], SROS2 [11] | HMAC + seq + timestamp; tùy chọn Ed25519 | Không mô phỏng phân phối/thu hồi khóa |
| Misbehavior detection V2X | [18]–[20] | Kiểm tra hợp lý, đối chiếu chéo | Áp dụng cho robot, thêm trạng thái pin/chế độ/nhiệm vụ |
| Xác minh vị trí vật lý | [6], [16], [17] | Khoảng cách UWB làm mốc tin cậy | Giả định UWB không bị giả (bỏ qua tấn công kéo dài khoảng cách) |
| Đồng thuận Byzantine | [4], [5], [9] | Biểu quyết đa số, chế độ phân tán | Không chứng minh điều kiện r-robustness |
| Phát hiện tấn công CPS | [24]–[26] | EWMA, giới hạn tấn công không phát hiện được | Không dùng mô hình động học đầy đủ / bộ lọc Kalman |

## 7. Tài liệu tham khảo

[1] H. Krawczyk, M. Bellare, R. Canetti, "HMAC: Keyed-Hashing for Message Authentication," RFC 2104, IETF, 1997. https://www.rfc-editor.org/rfc/rfc2104

[2] S. Josefsson, I. Liusvaara, "Edwards-Curve Digital Signature Algorithm (EdDSA)," RFC 8032, IETF, 2017. https://www.rfc-editor.org/rfc/rfc8032

[3] D. J. Bernstein, N. Duif, T. Lange, P. Schwabe, B.-Y. Yang, "High-speed high-security signatures," *Journal of Cryptographic Engineering*, 2(2), pp. 77–89, 2012.

[4] L. Lamport, R. Shostak, M. Pease, "The Byzantine Generals Problem," *ACM Transactions on Programming Languages and Systems*, 4(3), pp. 382–401, 1982.

[5] H. J. LeBlanc, H. Zhang, X. Koutsoukos, S. Sundaram, "Resilient Asymptotic Consensus in Robust Networks," *IEEE Journal on Selected Areas in Communications*, 31(4), pp. 766–781, 2013.

[6] S. Gil, S. Kumar, M. Mazumder, D. Katabi, D. Rus, "Guaranteeing spoof-resilient multi-robot networks," *Autonomous Robots*, 41(6), pp. 1383–1400, 2017 (bản hội nghị: RSS 2015). https://dspace.mit.edu/handle/1721.1/110570

[7] A. Prorok, M. Malencia, L. Carlone, G. S. Sukhatme, B. M. Sadler, V. Kumar, "Beyond Robustness: A Taxonomy of Approaches towards Resilient Multi-Robot Systems," arXiv:2109.12343, 2021. https://arxiv.org/abs/2109.12343

[8] F. Higgins, A. Tomlinson, K. M. Martin, "Threats to the Swarm: Security Considerations for Swarm Robotics," Technical Report RHUL-MA-2008-20, Royal Holloway, University of London, 2008. https://pure.royalholloway.ac.uk/en/publications/threats-to-the-swarm-security-considerations-for-swarm-robotics/

[9] V. Strobel, E. Castelló Ferrer, M. Dorigo, "Managing Byzantine Robots via Blockchain Technology in a Swarm Robotics Collective Decision Making Scenario," *Proc. AAMAS 2018*, pp. 541–549. https://dspace.mit.edu/handle/1721.1/115883

[10] J.-P. A. Yaacoub, H. N. Noura, O. Salman, A. Chehab, "Robotics cyber security: vulnerabilities, attacks, countermeasures, and recommendations," *International Journal of Information Security*, 21, pp. 115–158, 2022. doi:10.1007/s10207-021-00545-8

[11] V. Mayoral-Vilches, R. White, G. Caiazza, M. Arguedas, "SROS2: Usable Cyber Security Tools for ROS 2," *Proc. IEEE/RSJ IROS 2022*. arXiv:2208.02615

[12] A. Koubâa, A. Allouch, M. Alajlan, Y. Javed, A. Belghith, M. Khalgui, "Micro Air Vehicle Link (MAVLink) in a Nutshell: A Survey," *IEEE Access*, 7, pp. 87658–87680, 2019; và tài liệu "Message Signing", MAVLink Developer Guide. https://mavlink.io/en/guide/message_signing.html

[13] N. O. Tippenhauer, C. Pöpper, K. B. Rasmussen, S. Čapkun, "On the Requirements for Successful GPS Spoofing Attacks," *Proc. ACM CCS 2011*, pp. 75–86.

[14] A. J. Kerns, D. P. Shepard, J. A. Bhatti, T. E. Humphreys, "Unmanned Aircraft Capture and Control Via GPS Spoofing," *Journal of Field Robotics*, 31(4), pp. 617–636, 2014. doi:10.1002/rob.21513

[15] M. L. Psiaki, T. E. Humphreys, "GNSS Spoofing and Detection," *Proceedings of the IEEE*, 104(6), pp. 1258–1270, 2016.

[16] S. Brands, D. Chaum, "Distance-Bounding Protocols," *Proc. EUROCRYPT '93*, LNCS 765, pp. 344–359, 1994.

[17] S. Čapkun, J.-P. Hubaux, "Secure Positioning of Wireless Devices with Application to Sensor Networks," *Proc. IEEE INFOCOM 2005*, pp. 1917–1928. https://infoscience.epfl.ch/record/30096

[18] T. Leinmüller, E. Schoch, F. Kargl, "Position Verification Approaches for Vehicular Ad Hoc Networks," *IEEE Wireless Communications*, 13(5), pp. 16–21, 2006.

[19] R. W. van der Heijden, S. Dietzel, T. Leinmüller, F. Kargl, "Survey on Misbehavior Detection in Cooperative Intelligent Transportation Systems," *IEEE Communications Surveys & Tutorials*, 21(1), pp. 779–811, 2019. arXiv:1610.06810

[20] R. W. van der Heijden, T. Lukaseder, F. Kargl, "VeReMi: A Dataset for Comparable Evaluation of Misbehavior Detection in VANETs," *Proc. SecureComm 2018*. arXiv:1804.06701

[21] ETSI EN 302 637-2, "Intelligent Transport Systems; Vehicular Communications; Basic Set of Applications; Part 2: Specification of Cooperative Awareness Basic Service" (bản tin CAM). Tham khảo thêm SAE J2735 (Basic Safety Message).

[22] IEEE Std 1609.2-2016, "IEEE Standard for Wireless Access in Vehicular Environments — Security Services for Applications and Management Messages."

[23] B. P. Gerkey, M. J. Matarić, "A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems," *International Journal of Robotics Research*, 23(9), pp. 939–954, 2004.

[24] S. W. Roberts, "Control Chart Tests Based on Geometric Moving Averages," *Technometrics*, 1(3), pp. 239–250, 1959.

[25] F. Pasqualetti, F. Dörfler, F. Bullo, "Attack Detection and Identification in Cyber-Physical Systems," *IEEE Transactions on Automatic Control*, 58(11), pp. 2715–2729, 2013.

[26] Y. Mo, B. Sinopoli, "Secure Control Against Replay Attacks," *Proc. 47th Allerton Conference*, pp. 911–918, 2009.

*Ghi chú:* tên bài, tác giả và nơi đăng của các tài liệu có đường dẫn đã được đối chiếu trực
tuyến. Số trang của một số bài được ghi theo thông tin xuất bản phổ biến, nên kiểm tra lại
trên Google Scholar hoặc trang DOI trước khi nộp.

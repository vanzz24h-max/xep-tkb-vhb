# Hệ thống xếp thời khóa biểu — Trường Đại học VHB

Ứng dụng web (Flask + SQLite) giúp phòng đào tạo **xếp thời khóa biểu tự động**, phát hiện xung đột lịch,
và cho giảng viên, sinh viên xem lịch của chính mình. Đề tài: *Phát triển phần mềm sắp xếp thời khóa biểu cho trường Đại học VHB*.

## Tính năng

**Quản trị (phòng đào tạo)**
- Quản lý danh mục: giảng viên, phòng học, môn học, lớp học, sinh viên, phân công giảng dạy (thêm, sửa, xóa, tìm kiếm không cần gõ dấu).
- **Xếp tự động** thời khóa biểu cho một học kỳ: tránh trùng giảng viên, lớp, phòng; tránh **lịch bận** của giảng viên; giới hạn số tiết một giảng viên dạy mỗi ngày (chỉnh được ngay trên nút Xếp tự động); chia nhỏ buổi khi hết chỗ liền nhau; **báo rõ nguyên nhân và gợi ý** khi phân công còn thiếu tiết.
- Sửa tay từng tiết (có kiểm tra trùng lịch và cảnh báo phòng nhỏ, sai loại phòng, tiết vắt qua sáng và chiều).
- **Kiểm tra xung đột**: trùng giảng viên, lớp, phòng, hoặc tiết rơi vào giờ giảng viên bận.
- Xem lịch **theo lớp, theo giảng viên, theo phòng**; **xuất Excel** (mỗi lớp, giảng viên, phòng một sheet), xuất CSV, in.
- **Sao chép** thời khóa biểu từ học kỳ này sang học kỳ khác.
- Trang tổng quan: số liệu, số tiết dạy mỗi tuần của từng giảng viên, mức sử dụng phòng, các phân công còn thiếu tiết.
- Quản lý tài khoản (đặt lại mật khẩu, xóa, tạo tài khoản còn thiếu) và xem **nhật ký thay đổi** (ai làm gì, lúc nào, từ IP nào).

**Giảng viên**: xem và xuất lịch dạy của mình; **đăng ký lịch bận** (các tiết không dạy được) để xếp tự động tránh; đổi mật khẩu.

**Sinh viên**: xem và xuất lịch của lớp mình; đổi mật khẩu. Không sửa được bất cứ dữ liệu nào.

**Bảo mật**: đăng nhập 3 vai trò, mật khẩu mã hóa (PBKDF2), chống CSRF, khóa đăng nhập khi sai quá nhiều lần, phân quyền kiểm tra ở phía máy chủ.

## Cài đặt và chạy

Yêu cầu: **Python 3.10 trở lên** (đã chạy thử trên 3.12 và 3.14).

```powershell
# 1) Mở terminal trong thư mục dự án
cd C:\Users\admin\Downloads\okok22222

# 2) Cài thư viện (một lần)
pip install -r requirements.txt

# 3) Chạy
python app.py
```

Mở trình duyệt: **http://127.0.0.1:5000/**

Lần chạy đầu tiên, ứng dụng tự tạo file cơ sở dữ liệu `tkb_vhb.db` cùng dữ liệu mẫu (5 giảng viên, 5 phòng,
6 môn, 4 lớp, 9 phân công, 12 sinh viên) và các tài khoản. Sau khi đăng nhập bằng `admin`, vào **Thời khóa biểu → Xếp tự động**.

## Tài khoản mẫu

| Vai trò | Tên đăng nhập | Mật khẩu |
|---|---|---|
| Quản trị | `admin` | `admin123` |
| Giảng viên | mã giảng viên viết thường, ví dụ `gv001` … `gv005` | `123456` |
| Sinh viên | mã sinh viên viết thường, ví dụ `sv0101`, `sv0201`… | `123456` |

> **Đổi mật khẩu `admin` trước khi demo hoặc đưa ra ngoài** (menu góc dưới thanh bên → *Đổi mật khẩu*).
> Thêm giảng viên hoặc sinh viên mới thì tài khoản được tạo tự động (mật khẩu `123456`).

## Cấu trúc thư mục

```
okok22222/
├── app.py              # Ứng dụng Flask: đường dẫn (route), phân quyền, truy vấn CSDL
├── scheduler.py        # Thuật toán xếp thời khóa biểu tự động
├── requirements.txt    # Thư viện cần cài
├── tkb_vhb.db          # Cơ sở dữ liệu SQLite (tự tạo khi chạy lần đầu)
├── static/
│   ├── style.css       # Giao diện (tông xanh VHB, chế độ sáng / tối)
│   ├── logo.png
│   └── logo_white.png
└── templates/          # Giao diện HTML (Jinja2)
    ├── base.html  index.html  list.html  form.html
    ├── tkb.html  tkb_form.html  xung_dot.html  lich_ban.html
    └── login.html  doi_mat_khau.html  tai_khoan.html  nhat_ky.html
```

## Thuật toán xếp tự động (`scheduler.py`)

Thuật toán **tham lam** (greedy) kèm kiểm tra ràng buộc và cơ chế chia nhỏ buổi khi hết chỗ:

1. Học Thứ 2 đến Thứ 7, mỗi ngày 12 tiết (sáng: tiết 1–6, chiều: tiết 7–12). Một buổi học không vắt qua giữa sáng và chiều.
2. Mỗi phân công được chia thành các buổi tối đa 3 tiết (ví dụ 5 tiết/tuần → 3 + 2).
3. Xếp trước các phân công "khó": nhiều tiết, giảng viên có nhiều tiết bận, môn thực hành.
4. Với mỗi buổi, thử mọi (thứ, tiết, phòng) hợp lệ và chọn phương án điểm phạt thấp nhất.
5. **Ràng buộc cứng** (không bao giờ vi phạm):
   - không trùng giảng viên, lớp, phòng;
   - không xếp vào tiết giảng viên đã đăng ký bận;
   - mỗi giảng viên dạy tối đa N tiết mỗi ngày (mặc định 6, nhập N ở ô cạnh nút *Xếp tự động*).
6. **Ràng buộc mềm** (ưu tiên theo thứ tự): đúng loại phòng và đủ chỗ (môn thực hành cần đúng phòng thực hành hơn là đủ chỗ;
   môn lý thuyết cần đủ chỗ hơn là đúng loại phòng) → tránh xếp hai buổi cùng môn một ngày → rải đều các ngày của lớp → hạn chế Thứ 7 → ưu tiên buổi sáng.
7. **Chia nhỏ buổi**: nếu không còn khung giờ liền nhau cho một buổi dài, buổi đó được chia nhỏ (3 → 2 + 1 → 1 + 1 + 1) và thử lại thay vì bỏ sót.
8. **Báo cáo sau mỗi lần xếp** (hiện ở trang Tổng quan):
   - phân công còn thiếu tiết, kèm **nguyên nhân chính** (giảng viên bận, giảng viên đủ tiết trong ngày, giảng viên đang dạy lớp khác, lớp kín lịch, hết phòng) và gợi ý xử lý;
   - các **lưu ý mềm**: phòng nhỏ hơn sĩ số, sai loại phòng, buổi bị chia nhỏ.

## Cơ sở dữ liệu

11 bảng SQLite: `giang_vien`, `mon_hoc`, `lop_hoc`, `phong_hoc`, `sinh_vien`, `phan_cong`, `thoi_khoa_bieu`, `lich_ban`, `xep_bao_cao`, `users`, `nhat_ky`.
Xem sơ đồ quan hệ trong `ER_diagram.png` và mô tả chi tiết từng bảng trong tài liệu *Mô tả cơ sở dữ liệu*.

- Đặt lại toàn bộ dữ liệu: tắt ứng dụng, xóa file `tkb_vhb.db`, chạy lại `python app.py`.
- Sao lưu: chép file `tkb_vhb.db` ra nơi khác.

## Cho người khác xem từ xa (tạm thời)

Dùng Cloudflare Quick Tunnel (không cần tài khoản):

```powershell
winget install Cloudflare.cloudflared      # một lần
python app.py                              # cửa sổ 1
cloudflared tunnel --url http://localhost:5000   # cửa sổ 2, sẽ in ra đường link https://....trycloudflare.com
```

Chỉ làm khi `debug=False` (mặc định trong `app.py`), đã đổi mật khẩu `admin`, và có thể đặt khóa phiên riêng:
`$env:SECRET_KEY="chuoi-ngau-nhien-dai"` trước khi chạy `python app.py`.

## Hạn chế đã biết

- Thuật toán tham lam cho kết quả tốt nhưng không đảm bảo tối ưu toàn cục; tình huống quá chật có thể còn phân công thiếu tiết (khi đó hệ thống nêu nguyên nhân để xử lý tay).
- Phân công chưa gắn theo học kỳ: các học kỳ dùng chung một bộ phân công.
- Bộ đếm đăng nhập sai nằm trong bộ nhớ (tắt ứng dụng là xóa).
- Chạy bằng máy chủ phát triển của Flask, phù hợp bài tập lớn và demo; triển khai thật nên dùng máy chủ WSGI (waitress, gunicorn) và HTTPS.

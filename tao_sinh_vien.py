"""
Tạo sinh viên mẫu, chia đều theo ngành, mã sinh viên theo quy luật.

Cách chạy (trong thư mục dự án, SAU KHI đã chạy `python app.py` ít nhất một lần với bản app.py mới):
    python tao_sinh_vien.py                 # thêm 100 sinh viên
    python tao_sinh_vien.py --so 150        # thêm 150 sinh viên
    python tao_sinh_vien.py --xoa-mau       # xóa 12 sinh viên mẫu cũ (SV0101...) rồi thêm mới

Quy luật mã sinh viên:   [2 số cuối năm nhập học][MÃ NGÀNH][số thứ tự 3 chữ số]
    ví dụ  24CNTT001, 24CNTT002, ... | 24KT001 ... | 23CNTT001 ...
- Năm nhập học lấy từ "Khóa" của lớp (2024-2028 -> 24).
- Mỗi ngành có mã ngành riêng nên mã sinh viên của các ngành không bao giờ trùng nhau
  (nếu hai ngành khác tên mà dùng chung một mã ngành thì script dừng lại và báo để bạn sửa).
- Script lấy các ngành ĐANG CÓ trong mục Lớp học, không tự thêm ngành mới.
- Số thứ tự chạy tăng dần riêng cho từng (khóa, ngành).

Sau khi chạy xong, mở lại `python app.py`: tài khoản đăng nhập của sinh viên được tạo tự động
(tên đăng nhập = mã sinh viên viết thường, ví dụ 24cntt001; mật khẩu 123456).
"""
import argparse
import os
import random
import re
import sqlite3

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')

HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Huỳnh', 'Phan', 'Vũ', 'Võ', 'Đặng',
      'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý', 'Đinh', 'Trịnh', 'Mai', 'Tạ']
NAM = (['Văn', 'Minh', 'Quốc', 'Đức', 'Gia', 'Tuấn', 'Hữu', 'Thành'],
       ['Anh', 'Bảo', 'Cường', 'Dũng', 'Hải', 'Huy', 'Khoa', 'Long', 'Nam', 'Phong',
        'Quân', 'Sơn', 'Trung', 'Tùng', 'Việt', 'Hiếu', 'Kiên', 'Lâm', 'Nghĩa', 'Đạt'])
NU = (['Thị', 'Ngọc', 'Thu', 'Thanh', 'Phương', 'Khánh', 'Bảo', 'Diệu'],
      ['Anh', 'Chi', 'Dung', 'Hà', 'Hạnh', 'Hương', 'Lan', 'Linh', 'Mai', 'Ngân',
       'Nhung', 'Thảo', 'Trang', 'Vy', 'Yến', 'Ly', 'My', 'Oanh', 'Quỳnh', 'Trâm'])


def tao_ten(rng, da_dung):
    while True:
        dem, ten = NAM if rng.random() < 0.5 else NU
        ho_ten = f"{rng.choice(HO)} {rng.choice(dem)} {rng.choice(ten)}"
        if ho_ten not in da_dung:
            da_dung.add(ho_ten)
            return ho_ten


def nam_nhap_hoc(khoa_hoc):
    m = re.match(r'\s*(\d{4})', khoa_hoc or '')
    return int(m.group(1)) % 100 if m else 24


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--so', type=int, default=100, help='số sinh viên cần tạo (mặc định 100)')
    ap.add_argument('--xoa-mau', action='store_true', help='xóa sinh viên mẫu cũ dạng SV0101 trước khi tạo')
    args = ap.parse_args()

    if not os.path.exists(DB):
        raise SystemExit('Chưa có tkb_vhb.db. Hãy chạy `python app.py` một lần trước rồi thử lại.')
    db = sqlite3.connect(DB)
    db.execute('PRAGMA foreign_keys = ON')
    if 'ma_nganh' not in [r[1] for r in db.execute('PRAGMA table_info(lop_hoc)')]:
        raise SystemExit('CSDL chưa nâng cấp (thiếu cột ma_nganh). Hãy chạy `python app.py` bằng bản app.py mới rồi tắt đi, sau đó chạy lại script này.')

    if args.xoa_mau:
        ids = [r[0] for r in db.execute("SELECT id FROM sinh_vien WHERE ma_sv GLOB 'SV[0-9][0-9][0-9][0-9]'")]
        for i in ids:
            db.execute('DELETE FROM users WHERE sinh_vien_id=?', (i,))
            db.execute('DELETE FROM sinh_vien WHERE id=?', (i,))
        print(f'Đã xóa {len(ids)} sinh viên mẫu cũ.')

    # 1) gom lớp theo ngành (mã ngành); mỗi mã ngành chỉ được thuộc về 1 tên ngành
    nganh, ten_cua_ma = {}, {}
    for id_, ma, ten, khoa in db.execute(
            "SELECT id, upper(trim(ma_nganh)), ma_lop, khoa_hoc FROM lop_hoc ORDER BY ma_nganh, id"):
        if not ma:
            print(f'Bỏ qua lớp id={id_} vì chưa có mã ngành.')
            continue
        nganh.setdefault(ma, []).append((id_, khoa))
        ten_cua_ma.setdefault(ma, set()).add((ten or '').strip())
    trung = {ma: t for ma, t in ten_cua_ma.items() if len(t) > 1}
    if trung:
        print('DỪNG: các mã ngành sau đang dùng chung cho nhiều ngành khác tên, mã sinh viên sẽ không phân biệt được:')
        for ma, t in trung.items():
            print(f'  - {ma}: ' + ' / '.join(sorted(t)))
        raise SystemExit('Hãy vào mục Lớp học, sửa mã ngành của một trong các ngành đó cho khác nhau '
                         '(ví dụ Kế toán -> KTOAN), rồi chạy lại script.')
    ds_nganh = sorted(nganh)
    if not ds_nganh:
        raise SystemExit('Không có ngành nào trong mục Lớp học.')

    # 2) chia đều số sinh viên cho các ngành, rồi chia đều cho các lớp trong ngành
    base, du = divmod(args.so, len(ds_nganh))
    rng = random.Random(2024)
    da_dung = {r[0] for r in db.execute('SELECT ho_ten FROM sinh_vien')}
    tong = 0
    thong_ke = {}
    for k, ma in enumerate(ds_nganh):
        so_ng = base + (1 if k < du else 0)
        lops = nganh[ma]
        for j in range(so_ng):
            lop_id, khoa = lops[j % len(lops)]
            yy = f'{nam_nhap_hoc(khoa):02d}'
            tien_to = f'{yy}{ma}'
            # số thứ tự kế tiếp của (khóa, ngành)
            cuoi = db.execute("SELECT ma_sv FROM sinh_vien WHERE ma_sv GLOB ? ORDER BY ma_sv DESC LIMIT 1",
                              (tien_to + '[0-9][0-9][0-9]',)).fetchone()
            stt = int(cuoi[0][len(tien_to):]) + 1 if cuoi else 1
            db.execute('INSERT INTO sinh_vien (ma_sv, ho_ten, lop_hoc_id) VALUES (?,?,?)',
                       (f'{tien_to}{stt:03d}', tao_ten(rng, da_dung), lop_id))
            tong += 1
        thong_ke[ma] = so_ng
    db.commit()
    db.close()

    print(f'\nĐã tạo {tong} sinh viên:')
    for ma, so in thong_ke.items():
        print(f'  - {ma:8s}: {so} sinh viên ({' / '.join(sorted(ten_cua_ma[ma]))})')
    print('\nMở lại `python app.py` để hệ thống tạo tài khoản đăng nhập cho sinh viên mới.')


if __name__ == '__main__':
    main()

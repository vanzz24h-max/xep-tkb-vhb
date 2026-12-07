"""
Bổ sung lớp học cho khớp với các ngành đã nhập (môn học, sinh viên, giảng viên).

Cách chạy (trong thư mục dự án, SAU KHI đã chạy `python app.py` bản mới ít nhất một lần):
    python tao_lop_hoc.py                 # mỗi ngành có ít nhất 2 lớp
    python tao_lop_hoc.py --so-lop 3      # mỗi ngành có ít nhất 3 lớp
    python tao_lop_hoc.py --khong-sua     # CHỈ thêm lớp mới, không sửa bất cứ lớp nào đang có

Script làm 3 việc:
1. Sửa mã ngành trùng: lớp ngành "Kế toán" đang dùng mã KT (trùng Kinh tế) thì đổi thành KTOAN.
2. Đổi tên lớp bị trùng (ví dụ hai lớp cùng tên KT1A -> Kế toán thành KTOAN1A).
3. Với mỗi ngành trong danh sách bên dưới: nếu chưa có đủ số lớp thì thêm lớp mới,
   tên theo quy luật [MÃ NGÀNH]1[A, B, C...] (ví dụ DD1A, DD1B), sĩ số 40, cùng khóa với lớp cũ của ngành đó.
   Ngành chưa có lớp nào thì tạo mới (khóa 2024-2028).
Không xóa và không sửa sĩ số của các lớp đã có. Chạy lại nhiều lần không tạo thêm khi đã đủ.

Thứ tự nên chạy:  tao_lop_hoc.py  ->  nhap_mon_hoc.py  ->  tao_sinh_vien.py  ->  tao_giang_vien.py  ->  python app.py
(lớp có trước thì sinh viên được chia đều cho các lớp của ngành, và mỗi lớp đều được phân công môn).
"""
import argparse
import os
import re
import sqlite3
import string

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')

# mã ngành -> tên ngành (khớp với danh sách môn học)
NGANH = {
    'CNTT': 'Công nghệ thông tin',
    'KTO': 'Kỹ thuật ô tô',
    'LOG': 'Logistics & Quản lý chuỗi cung ứng',
    'NNA': 'Ngôn ngữ Anh',
    'NNTC': 'Ngôn ngữ Trung Quốc',
    'QHCC': 'Quan hệ công chúng',
    'TKDH': 'Thiết kế đồ họa',
    'TMDT': 'Thương mại điện tử',
    'TTDPT': 'Truyền thông đa phương tiện',
    'YHCT': 'Y học cổ truyền',
    'DD': 'Điều dưỡng',
    'DUOC': 'Dược học',
    'KT': 'Kinh tế',
    'KTOAN': 'Kế toán',
}
SI_SO_MOI = 40
KHOA_MAC_DINH = '2024-2028'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--so-lop', type=int, default=2, help='số lớp tối thiểu mỗi ngành (mặc định 2)')
    ap.add_argument('--khong-sua', action='store_true', help='chỉ thêm lớp mới, không đổi mã ngành / tên lớp đang có')
    args = ap.parse_args()

    if not os.path.exists(DB):
        raise SystemExit('Chưa có tkb_vhb.db. Hãy chạy `python app.py` một lần trước rồi thử lại.')
    db = sqlite3.connect(DB)
    db.execute('PRAGMA foreign_keys = ON')
    if 'ma_nganh' not in [r[1] for r in db.execute('PRAGMA table_info(lop_hoc)')]:
        raise SystemExit('CSDL chưa nâng cấp (thiếu cột ma_nganh). Hãy chạy `python app.py` bằng bản app.py mới nhất '
                         'rồi tắt đi, sau đó chạy lại script này.')

    # 1) Kế toán dùng mã KT -> KTOAN
    sua = 0 if args.khong_sua else db.execute("UPDATE lop_hoc SET ma_nganh='KTOAN' WHERE upper(trim(ma_nganh))='KT' AND lower(trim(ma_lop)) LIKE '%kế toán%'").rowcount
    if sua:
        print(f'Đã đổi mã ngành của {sua} lớp Kế toán từ KT thành KTOAN.')

    # 2) tên lớp trùng -> đổi các lớp sau theo mã ngành
    da_thay = 0
    while not args.khong_sua:
        trung = db.execute("SELECT ten_lop FROM lop_hoc GROUP BY ten_lop HAVING COUNT(*) > 1").fetchall()
        if not trung:
            break
        ten = trung[0][0]
        lops = db.execute("SELECT id, upper(trim(ma_nganh)) FROM lop_hoc WHERE ten_lop=? ORDER BY id", (ten,)).fetchall()
        for lid, ma in lops[1:]:
            moi = (ma or 'LOP') + re.sub(r'^[A-Za-z]+', '', ten) if not ten.upper().startswith(ma or '#') else ten + '-2'
            while db.execute('SELECT 1 FROM lop_hoc WHERE ten_lop=?', (moi,)).fetchone():
                moi += '-2'
            db.execute('UPDATE lop_hoc SET ten_lop=? WHERE id=?', (moi, lid))
            print(f'Đã đổi tên lớp trùng "{ten}" thành "{moi}" (ngành {ma}).')
            da_thay += 1

    # 3) bổ sung lớp cho đủ số lớp mỗi ngành
    them = []
    for ma, ten_nganh in NGANH.items():
        co = db.execute("SELECT ten_lop, khoa_hoc, ma_lop FROM lop_hoc WHERE upper(trim(ma_nganh))=? ORDER BY id", (ma,)).fetchall()
        khoa = co[0][1] if co and co[0][1] else KHOA_MAC_DINH
        if co and co[0][2]:
            ten_nganh = co[0][2]          # giữ đúng cách viết tên ngành của lớp đã có
        da_dung = {r[0] for r in db.execute('SELECT ten_lop FROM lop_hoc')}
        chu = iter(string.ascii_uppercase)
        for _ in range(max(0, args.so_lop - len(co))):
            while True:
                ten_lop = f'{ma}1{next(chu)}'
                if ten_lop not in da_dung:
                    break
            db.execute('INSERT INTO lop_hoc (ma_lop, ma_nganh, ten_lop, si_so, khoa_hoc) VALUES (?,?,?,?,?)',
                       (ten_nganh, ma, ten_lop, SI_SO_MOI, khoa))
            da_dung.add(ten_lop)
            them.append((ma, ten_lop))
    db.commit()

    print(f'\nĐã thêm {len(them)} lớp mới.' if them else '\nCác ngành đã đủ lớp, không cần thêm.')
    for ma, ten in them:
        print(f'  + {ma:6s} {ten}')
    print('\nSố lớp mỗi ngành hiện nay:')
    for ma, ten_nganh in NGANH.items():
        ds = [r[0] for r in db.execute("SELECT ten_lop FROM lop_hoc WHERE upper(trim(ma_nganh))=? ORDER BY id", (ma,))]
        print(f'  {ma:6s} {ten_nganh}: {len(ds)} lớp ({", ".join(ds)})')
    db.close()
    print('\nTiếp theo: chạy nhap_mon_hoc.py, tao_sinh_vien.py, tao_giang_vien.py (nếu chưa), rồi python app.py.')


if __name__ == '__main__':
    main()

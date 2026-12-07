"""
Tạo giảng viên mẫu và phân công giảng dạy (chia đều theo môn).

Cách chạy (trong thư mục dự án, SAU KHI đã chạy `python app.py` bản mới ít nhất một lần):
    python tao_giang_vien.py                       # 20 giảng viên, học kỳ HK1-2024
    python tao_giang_vien.py --so-gv 30            # 30 giảng viên
    python tao_giang_vien.py --hoc-ky HK1-2026     # phân công cho học kỳ khác
    python tao_giang_vien.py --mon-moi-lop 5       # mỗi lớp học 5 môn trong học kỳ

Cách chia:
1. Tạo giảng viên mới, mã GV tiếp nối mã đang có (GV011, GV012, ...).
2. Mỗi lớp được phân công đủ số môn (mặc định 4).
3. Chia giảng viên cho các môn theo khối lượng: môn có nhiều tiết thì nhiều giảng viên dạy, môn ít tiết thì ít người,
   rồi ghép môn vào giảng viên sao cho số tiết mỗi tuần của các giảng viên gần bằng nhau.
   Với từng (lớp, môn), chọn giảng viên đang dạy môn đó mà hiện ít tiết nhất.
   - Môn có "Mã ngành" trùng mã ngành của lớp là môn riêng của ngành đó, chỉ xếp cho lớp thuộc ngành đó;
     các lớp cùng ngành được xếp các nhóm môn khác nhau (xoay vòng).
   - Môn có mã ngành không trùng ngành nào (ví dụ DC = môn đại cương) là môn chung: mỗi lớp học 1 môn chung
     (đổi bằng --mon-chung), xếp xoay vòng cho các lớp.
4. Số tiết mỗi tuần = số tiết của môn / 15 (45 tiết -> 3 tiết, 30 tiết -> 2 tiết).
Không tạo trùng: cặp (lớp, môn) đã có phân công trong học kỳ đó sẽ được bỏ qua.

Sau khi chạy xong, mở lại `python app.py`: tài khoản giảng viên tự được tạo
(tên đăng nhập = mã giảng viên viết thường, ví dụ gv011; mật khẩu 123456).
"""
import argparse
import math
import os
import random
import sqlite3

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')
DEFAULT_HK = 'HK1-2024'

HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Huỳnh', 'Phan', 'Vũ', 'Võ', 'Đặng',
      'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý', 'Đinh', 'Trịnh', 'Mai', 'Tạ']
NAM = (['Văn', 'Minh', 'Quốc', 'Đức', 'Hữu', 'Thanh', 'Xuân', 'Ngọc'],
       ['An', 'Bình', 'Cường', 'Dũng', 'Hải', 'Hùng', 'Khoa', 'Long', 'Nam', 'Phong',
        'Quang', 'Sơn', 'Thắng', 'Trung', 'Tuấn', 'Việt', 'Hiếu', 'Kiên', 'Lâm', 'Đạt'])
NU = (['Thị', 'Ngọc', 'Thu', 'Thanh', 'Phương', 'Kim', 'Bích', 'Diệu'],
      ['Anh', 'Châu', 'Dung', 'Hà', 'Hạnh', 'Hương', 'Lan', 'Linh', 'Mai', 'Ngân',
       'Nhung', 'Thảo', 'Trang', 'Vân', 'Yến', 'Ly', 'My', 'Oanh', 'Quỳnh', 'Hoa'])


def tao_ten(rng, da_dung):
    while True:
        dem, ten = NAM if rng.random() < 0.5 else NU
        ho_ten = f"{rng.choice(HO)} {rng.choice(dem)} {rng.choice(ten)}"
        if ho_ten not in da_dung:
            da_dung.add(ho_ten)
            return ho_ten


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mon-chung', type=int, default=1, help='số môn chung (đại cương) mỗi lớp học (mặc định 1)')
    ap.add_argument('--so-gv', type=int, default=20, help='số giảng viên cần tạo (mặc định 20)')
    ap.add_argument('--hoc-ky', default=DEFAULT_HK, help=f'học kỳ cần phân công (mặc định {DEFAULT_HK})')
    ap.add_argument('--mon-moi-lop', type=int, default=4, help='số môn mỗi lớp học trong học kỳ (mặc định 4)')
    args = ap.parse_args()

    if not os.path.exists(DB):
        raise SystemExit('Chưa có tkb_vhb.db. Hãy chạy `python app.py` một lần trước rồi thử lại.')
    db = sqlite3.connect(DB)
    db.execute('PRAGMA foreign_keys = ON')
    if 'hoc_ky' not in [r[1] for r in db.execute('PRAGMA table_info(phan_cong)')]:
        raise SystemExit('CSDL chưa nâng cấp (phân công chưa gắn theo học kỳ). Hãy chạy `python app.py` bằng bản '
                         'app.py mới nhất rồi tắt đi, sau đó chạy lại script này.')

    mons = db.execute('SELECT id, ma_mon, ten_mon, so_tiet FROM mon_hoc ORDER BY id').fetchall()
    lops = db.execute("SELECT id, upper(trim(ma_nganh)), ten_lop FROM lop_hoc ORDER BY id").fetchall()
    if not mons or not lops:
        raise SystemExit('Cần có ít nhất 1 môn học và 1 lớp học trước khi phân công.')

    # ---- 1) tạo giảng viên mới ----
    rng = random.Random(2025)
    da_dung = {r[0] for r in db.execute('SELECT ten_gv FROM giang_vien')}
    so_max = 0
    for (ma,) in db.execute('SELECT ma_gv FROM giang_vien'):
        digits = ''.join(ch for ch in ma if ch.isdigit())
        if digits:
            so_max = max(so_max, int(digits))
    gv_moi = []   # {'id', 'ma', 'ten', 'mons': set(mon_id), 'tai': tiết/tuần, 'so_pc': số phân công}
    for k in range(args.so_gv):
        ma = f'GV{so_max + k + 1:03d}'
        gid = db.execute('INSERT INTO giang_vien (ma_gv, ten_gv, khoa) VALUES (?,?,?)',
                         (ma, tao_ten(rng, da_dung), '')).lastrowid
        gv_moi.append({'id': gid, 'ma': ma, 'ten': db.execute('SELECT ten_gv FROM giang_vien WHERE id=?', (gid,)).fetchone()[0],
                       'mons': [], 'tai': 0, 'so_pc': 0})

    # ---- 2) chọn môn cho từng lớp ----
    ma_nganh_set = {l[1] for l in lops if l[1]}
    mon_rieng = {}      # mã ngành -> các môn riêng của ngành
    mon_chung = []
    for m in mons:
        if (m[1] or '').strip().upper() in ma_nganh_set:
            mon_rieng.setdefault(m[1].strip().upper(), []).append(m)
        else:
            mon_chung.append(m)

    da_co = {(r[0], r[1]) for r in db.execute('SELECT lop_hoc_id, mon_hoc_id FROM phan_cong WHERE hoc_ky=?', (args.hoc_ky,))}
    cap = []        # các cặp (lớp, môn) cần phân công: (lop_id, mon, số tiết/tuần)
    bo_qua, pointer = 0, 0   # pointer: con trỏ xoay vòng trên danh sách môn chung
    thu_tu_lop = {}          # mã ngành -> số lớp đã xử lý (để các lớp cùng ngành học các môn khác nhau)
    for lop_id, ma_ng, ten_lop in lops:
        rieng = mon_rieng.get(ma_ng, [])
        so_chung = min(args.mon_chung, args.mon_moi_lop, len(mon_chung)) if rieng else min(args.mon_moi_lop, len(mon_chung))
        so_rieng = min(args.mon_moi_lop - so_chung, len(rieng))
        j = thu_tu_lop.get(ma_ng, 0)
        thu_tu_lop[ma_ng] = j + 1
        chon = [rieng[(j * so_rieng + i) % len(rieng)] for i in range(so_rieng)]   # cửa sổ xoay vòng trên môn của ngành
        for _ in range(min(args.mon_moi_lop - len(chon), len(mon_chung))):
            chon.append(mon_chung[pointer % len(mon_chung)])
            pointer += 1
        for m in chon:
            if (lop_id, m[0]) in da_co:
                bo_qua += 1
            else:
                cap.append((lop_id, m, max(1, min(6, round((m[3] or 45) / 15)))))

    # ---- 3) chia giảng viên cho các môn theo khối lượng ----
    nhu_cau, so_cap = {}, {}          # mon_id -> tổng tiết/tuần, số cặp (lớp, môn)
    for lop_id, m, t in cap:
        nhu_cau[m[0]] = nhu_cau.get(m[0], 0) + t
        so_cap[m[0]] = so_cap.get(m[0], 0) + 1
    so_gv_mon = {mid: 1 for mid in nhu_cau}      # số giảng viên cho từng môn
    while sum(so_gv_mon.values()) < len(gv_moi):
        mo_rong = [mid for mid in nhu_cau if so_gv_mon[mid] < so_cap[mid]]
        if not mo_rong:
            break
        best = max(mo_rong, key=lambda mid: nhu_cau[mid] / so_gv_mon[mid])
        so_gv_mon[best] += 1
    khoi = sorted(((nhu_cau[mid] / n, mid) for mid, n in so_gv_mon.items() for _ in range(n)), reverse=True)
    tai_du_kien = {g['id']: 0 for g in gv_moi}
    for tiet, mid in khoi:            # mỗi khối giao cho giảng viên đang có ít tiết nhất
        g = min(gv_moi, key=lambda g: (tai_du_kien[g['id']], len(g['mons']), g['id']))
        tai_du_kien[g['id']] += tiet
        if mid not in g['mons']:
            g['mons'].append(mid)

    n_pc = 0
    for lop_id, m, tiet_tuan in sorted(cap, key=lambda c: (-c[2], c[1][0], c[0])):
        ung_vien = [g for g in gv_moi if m[0] in g['mons']]
        gv = min(ung_vien, key=lambda g: (g['tai'], g['so_pc'], g['id']))
        db.execute('INSERT INTO phan_cong (giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan, hoc_ky) '
                   'VALUES (?,?,?,?,?)', (gv['id'], m[0], lop_id, tiet_tuan, args.hoc_ky))
        gv['tai'] += tiet_tuan
        gv['so_pc'] += 1
        n_pc += 1
    for g in gv_moi:                  # chỉ ghi môn mà giảng viên thật sự được phân công dạy
        da_day = db.execute('SELECT DISTINCT mon_hoc_id FROM phan_cong WHERE giang_vien_id=?', (g['id'],)).fetchall()
        g['mons'] = [r[0] for r in da_day]
    ten_mon_cua = {m[0]: m[2] for m in mons}
    for g in gv_moi:             # Khoa / Bộ môn = môn chính của giảng viên
        if g['mons']:
            db.execute('UPDATE giang_vien SET khoa=? WHERE id=?', (ten_mon_cua[g['mons'][0]], g['id']))
    db.commit()
    db.close()

    tai = [g['tai'] for g in gv_moi]
    print(f'Đã tạo {len(gv_moi)} giảng viên ({gv_moi[0]["ma"]} … {gv_moi[-1]["ma"]}) '
          f'và {n_pc} phân công cho học kỳ {args.hoc_ky}' + (f' (bỏ qua {bo_qua} cặp đã có)' if bo_qua else '') + '.')
    print(f'Số tiết/tuần mỗi giảng viên: thấp nhất {min(tai)}, cao nhất {max(tai)}, trung bình {sum(tai) / len(tai):.1f}.')
    print()
    for g in gv_moi:
        ten_mon = ', '.join(ten_mon_cua[i] for i in g['mons'])
        print(f"  {g['ma']}  {g['ten']:22s} {g['so_pc']:2d} phân công, {g['tai']:2d} tiết/tuần  | dạy: {ten_mon}")
    print('\nMở lại `python app.py` để tạo tài khoản đăng nhập cho giảng viên mới, rồi vào Thời khóa biểu -> Xếp tự động.')


if __name__ == '__main__':
    main()

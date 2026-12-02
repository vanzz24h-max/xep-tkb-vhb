"""
Thuật toán xếp thời khóa biểu tự động (tham lam + kiểm tra ràng buộc).

generate_timetable(phan_congs, phong_hocs, lich_ban=None, max_tiet_ngay=MAX_TIET_NGAY_GV) -> dict
    {'ket_qua': [...],    # các buổi đã xếp: phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet
     'thieu':   [...],    # phân công chưa đủ tiết, kèm nguyên nhân
     'canh_bao': [...]}   # lưu ý: phòng nhỏ hơn sĩ số, sai loại phòng, buổi bị chia nhỏ

generate_timetable_raw(phan_congs, phong_hocs, lich_ban=None) -> list[dict]
    Bản rút gọn, chỉ trả về danh sách các buổi đã xếp (không giới hạn tiết mỗi ngày).

Ràng buộc CỨNG (không bao giờ vi phạm):
- Học Thứ 2 -> Thứ 7, mỗi ngày 12 tiết (sáng: 1-6, chiều: 7-12).
- Một buổi học không vắt qua giữa sáng và chiều; mỗi buổi tối đa 3 tiết.
- Không trùng giảng viên, lớp, phòng trong cùng thời điểm.
- Không xếp vào tiết giảng viên đã đăng ký bận (lich_ban: danh sách bộ (giang_vien_id, thu, tiet)).
- Giảng viên dạy tối đa max_tiet_ngay tiết mỗi ngày (nếu đặt giới hạn).

Ràng buộc MỀM (ưu tiên, theo thứ tự quan trọng giảm dần):
- Phòng đúng loại và đủ chỗ. Môn thực hành cần đúng phòng thực hành hơn là đủ chỗ;
  môn lý thuyết cần đủ chỗ hơn là đúng loại phòng.
- Tránh xếp 2 buổi cùng môn trong một ngày; rải đều các ngày của lớp; hạn chế Thứ 7; ưu tiên buổi sáng.

Khi không tìm được chỗ cho một buổi dài, thuật toán chia nhỏ buổi đó (3 -> 2 + 1 -> 1 + 1 + 1)
rồi thử lại, thay vì bỏ sót. Phân công vẫn thiếu tiết sẽ được báo kèm nguyên nhân.
"""

THU_LIST = [2, 3, 4, 5, 6, 7]

SANG = (1, 6)
CHIEU = (7, 12)
MAX_BUOI = 3            # số tiết tối đa của 1 buổi học
MAX_TIET_NGAY_GV = 6    # mặc định: 1 giảng viên dạy tối đa 6 tiết mỗi ngày

# mã nguyên nhân -> (mô tả, gợi ý xử lý)
LY_DO_TEXT = {
    'gv_qua_tai_ngay': ('giảng viên đã đủ số tiết tối đa mỗi ngày', 'tăng giới hạn tiết mỗi ngày'),
    'gv_ban': ('giảng viên đã đăng ký bận', 'nhờ giảng viên bớt giờ bận'),
    'gv_trung': ('giảng viên đang dạy lớp khác', 'giảm tải cho giảng viên hoặc đổi người dạy'),
    'lop_trung': ('lớp đã kín lịch', 'giảm số tiết hoặc tách lớp'),
    'het_phong': ('không còn phòng trống', 'thêm phòng học'),
}


def giai_thich(ly_do):
    """ly_do: danh sách (mã, số lần) đã sắp xếp giảm dần -> câu giải thích tiếng Việt."""
    ly_do = [(k, c) for k, c in ly_do if k in LY_DO_TEXT]
    if not ly_do:
        return 'Không còn khung giờ phù hợp.'
    tong = sum(c for _, c in ly_do)
    phan = [f"{LY_DO_TEXT[k][0]} ({round(c * 100 / tong)}%)" for k, c in ly_do[:2]]
    return f"Nguyên nhân chính: {'; '.join(phan)}. Gợi ý: {LY_DO_TEXT[ly_do[0][0]][1]}."


def _chia_buoi(so_tiet):
    """Chia số tiết/tuần thành các buổi, vd 5 -> [3, 2], 7 -> [3, 2, 2]."""
    n_buoi = -(-so_tiet // MAX_BUOI)  # làm tròn lên
    base, du = divmod(so_tiet, n_buoi)
    return [base + (1 if i < du else 0) for i in range(n_buoi)]


def _overlap_busy(busy, key, thu, start, n):
    return any((key, thu, t) in busy for t in range(start, start + n))


def _mark(busy, key, thu, start, n):
    for t in range(start, start + n):
        busy.add((key, thu, t))


def _diem_phong(pc, p):
    """Điểm phạt của phòng p với phân công pc (thấp là tốt) và hai cờ (sai loại, thiếu chỗ)."""
    loai = pc.get('mon_loai_phong')
    sai_loai = p.get('loai_phong') != loai
    thieu_cho = (p.get('suc_chua') or 0) < (pc.get('si_so') or 0)
    if loai == 'Thuc hanh':
        pen = (3 if sai_loai else 0) + (1 if thieu_cho else 0)
    else:
        pen = (1 if sai_loai else 0) + (2 if thieu_cho else 0)
    return pen, sai_loai, thieu_cho


def _chon_phong(pc, phong_hocs, busy_phong, thu, start, n):
    """Chọn phòng trống tốt nhất. Trả về (phòng, điểm phạt) hoặc None nếu hết phòng."""
    trong = [p for p in phong_hocs if not _overlap_busy(busy_phong, p['id'], thu, start, n)]
    if not trong:
        return None
    best = min(trong, key=lambda p: (_diem_phong(pc, p)[0], p.get('suc_chua') or 0))
    return best, _diem_phong(pc, best)[0]


def generate_timetable(phan_congs, phong_hocs, lich_ban=None, max_tiet_ngay=MAX_TIET_NGAY_GV):
    ban_gv = set()        # lịch bận đã đăng ký: (giang_vien_id, thu, tiet)
    busy_gv, busy_lop, busy_phong = set(), set(), set()
    so_ban = {}           # giang_vien_id -> số tiết bận
    for gv_id, thu, tiet in (lich_ban or []):
        ban_gv.add((gv_id, thu, tiet))
        so_ban[gv_id] = so_ban.get(gv_id, 0) + 1
    tai_ngay = {}         # (lop_id, thu) -> số tiết đã học, để rải đều các ngày
    tai_gv_ngay = {}      # (giang_vien_id, thu) -> số tiết đã dạy trong ngày
    phong_theo_id = {p['id']: p for p in phong_hocs}
    ket_qua, thieu, canh_bao = [], [], []

    # Xếp trước các phân công khó: nhiều tiết, giảng viên bận nhiều, môn thực hành
    thu_tu = sorted(phan_congs, key=lambda p: (-(p['so_tiet_tuan']),
                                               -so_ban.get(p['giang_vien_id'], 0),
                                               0 if p.get('mon_loai_phong') == 'Thuc hanh' else 1,
                                               p['id']))

    def tim_cho(pc, n, ngay_da_dung):
        """Tìm khung giờ + phòng tốt nhất cho 1 buổi n tiết. Trả về (ứng viên, đếm nguyên nhân bị loại)."""
        gv, lop = pc['giang_vien_id'], pc['lop_hoc_id']
        ung_vien, dem = None, {}
        for thu in THU_LIST:
            for lo, hi in (SANG, CHIEU):
                for start in range(lo, hi - n + 2):
                    if max_tiet_ngay and tai_gv_ngay.get((gv, thu), 0) + n > max_tiet_ngay:
                        ly = 'gv_qua_tai_ngay'
                    elif _overlap_busy(ban_gv, gv, thu, start, n):
                        ly = 'gv_ban'
                    elif _overlap_busy(busy_gv, gv, thu, start, n):
                        ly = 'gv_trung'
                    elif _overlap_busy(busy_lop, lop, thu, start, n):
                        ly = 'lop_trung'
                    else:
                        r = _chon_phong(pc, phong_hocs, busy_phong, thu, start, n)
                        if not r:
                            ly = 'het_phong'
                        else:
                            phong, penalty = r
                            diem = (
                                penalty,                                 # đúng loại / đủ chỗ trước
                                1 if thu in ngay_da_dung else 0,         # tránh cùng 1 môn 2 buổi/ngày
                                tai_ngay.get((lop, thu), 0),             # rải đều các ngày
                                1 if thu == 7 else 0,                    # hạn chế Thứ 7
                                0 if lo == SANG[0] else 1,               # ưu tiên buổi sáng
                                thu, start,
                            )
                            if ung_vien is None or diem < ung_vien[0]:
                                ung_vien = (diem, thu, start, phong)
                            continue
                    dem[ly] = dem.get(ly, 0) + 1
        return ung_vien, dem

    for pc in thu_tu:
        ngay_da_dung = set()
        hang_doi = list(_chia_buoi(pc['so_tiet_tuan']))
        ke_hoach = list(hang_doi)
        da_xep, da_chia = [], False
        thieu_tiet, ly_do_tong, cb_da_co = 0, {}, set()
        while hang_doi:
            n = hang_doi.pop(0)
            ung_vien, dem = tim_cho(pc, n, ngay_da_dung)
            if ung_vien is None:
                if n > 1:                       # không có chỗ liền nhau: chia nhỏ rồi thử lại
                    hang_doi[0:0] = [n - 1, 1]
                    da_chia = True
                    continue
                thieu_tiet += n                 # đến 1 tiết vẫn không xếp được
                for k, v in dem.items():
                    ly_do_tong[k] = ly_do_tong.get(k, 0) + v
                continue
            _, thu, start, phong = ung_vien
            _mark(busy_gv, pc['giang_vien_id'], thu, start, n)
            _mark(busy_lop, pc['lop_hoc_id'], thu, start, n)
            _mark(busy_phong, phong['id'], thu, start, n)
            tai_ngay[(pc['lop_hoc_id'], thu)] = tai_ngay.get((pc['lop_hoc_id'], thu), 0) + n
            tai_gv_ngay[(pc['giang_vien_id'], thu)] = tai_gv_ngay.get((pc['giang_vien_id'], thu), 0) + n
            ngay_da_dung.add(thu)
            da_xep.append(n)
            ket_qua.append({'phan_cong_id': pc['id'], 'phong_hoc_id': phong['id'],
                            'thu': thu, 'tiet_bat_dau': start, 'so_tiet': n})
            _, sai_loai, thieu_cho = _diem_phong(pc, phong)
            if thieu_cho and ('phong_nho', phong['id']) not in cb_da_co:
                cb_da_co.add(('phong_nho', phong['id']))
                canh_bao.append({'phan_cong_id': pc['id'], 'loai': 'phong_nho',
                                 'chi_tiet': f"Phòng {phong.get('ma_phong', phong['id'])} chứa {phong.get('suc_chua')} người, "
                                             f"nhỏ hơn sĩ số {pc.get('si_so')}."})
            if sai_loai and ('sai_loai_phong', phong['id']) not in cb_da_co:
                cb_da_co.add(('sai_loai_phong', phong['id']))
                canh_bao.append({'phan_cong_id': pc['id'], 'loai': 'sai_loai_phong',
                                 'chi_tiet': f"Phòng {phong.get('ma_phong', phong['id'])} là phòng "
                                             f"{'lý thuyết' if phong.get('loai_phong') == 'Ly thuyet' else 'thực hành'}, "
                                             f"môn này cần phòng {'thực hành' if pc.get('mon_loai_phong') == 'Thuc hanh' else 'lý thuyết'}."})
        if da_chia and da_xep:
            canh_bao.append({'phan_cong_id': pc['id'], 'loai': 'chia_nho',
                             'chi_tiet': f"Không còn khung giờ liền nhau nên chia thành các buổi "
                                         f"{' + '.join(map(str, da_xep))} tiết (dự kiến {' + '.join(map(str, ke_hoach))})."})
        if thieu_tiet:
            ly_do = sorted(ly_do_tong.items(), key=lambda kv: -kv[1])
            thieu.append({'phan_cong_id': pc['id'], 'so_tiet_thieu': thieu_tiet,
                          'ly_do': ly_do, 'giai_thich': giai_thich(ly_do)})
    return {'ket_qua': ket_qua, 'thieu': thieu, 'canh_bao': canh_bao}


def generate_timetable_raw(phan_congs, phong_hocs, lich_ban=None):
    """Chỉ trả về danh sách buổi đã xếp, không giới hạn tiết mỗi ngày của giảng viên."""
    return generate_timetable(phan_congs, phong_hocs, lich_ban, max_tiet_ngay=None)['ket_qua']

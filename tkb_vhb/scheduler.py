"""
Thuật toán xếp thời khóa biểu tự động (tham lam + tránh trùng lịch).

generate_timetable_raw(phan_congs, phong_hocs) -> list[dict]
Mỗi phần tử trả về gồm: phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet

Quy tắc:
- Học Thứ 2 -> Thứ 7, mỗi ngày 12 tiết (sáng: 1-6, chiều: 7-12).
- Một buổi học không vắt qua giữa sáng và chiều.
- Không trùng giảng viên, lớp, phòng trong cùng thời điểm.
- Phòng đúng loại và đủ chỗ được ưu tiên.
- Mỗi buổi tối đa 3 tiết, rải đều các ngày.
"""

THU_LIST = [2, 3, 4, 5, 6, 7]

SANG = (1, 6)
CHIEU = (7, 12)
MAX_BUOI = 3  # số tiết tối đa của 1 buổi học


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


def _chon_phong(pc, phong_hocs, busy_phong, thu, start, n):
    """Chọn phòng trống: ưu tiên đúng loại + đủ chỗ + nhỏ nhất đủ dùng."""
    trong = [p for p in phong_hocs if not _overlap_busy(busy_phong, p['id'], thu, start, n)]
    if not trong:
        return None
    si_so = pc.get('si_so') or 0
    loai = pc.get('mon_loai_phong')

    def diem(p):
        dung_loai = 0 if p.get('loai_phong') == loai else 1
        du_cho = 0 if (p.get('suc_chua') or 0) >= si_so else 1
        return (dung_loai + du_cho * 2, p.get('suc_chua') or 0)

    best = min(trong, key=diem)
    # Bỏ qua phòng sai loại hoặc thiếu chỗ nếu còn khả năng thử khung giờ khác
    return best, diem(best)[0]


def generate_timetable_raw(phan_congs, phong_hocs):
    busy_gv, busy_lop, busy_phong = set(), set(), set()
    tai_ngay = {}  # (lop_id, thu) -> số tiết đã học, để rải đều các ngày
    ket_qua = []

    # Xếp trước các phân công khó: nhiều tiết, môn thực hành
    thu_tu = sorted(phan_congs, key=lambda p: (-(p['so_tiet_tuan']),
                                               0 if p.get('mon_loai_phong') == 'Thuc hanh' else 1,
                                               p['id']))

    for pc in thu_tu:
        ngay_da_dung = set()
        for n in _chia_buoi(pc['so_tiet_tuan']):
            ung_vien = None  # (diem, thu, start, phong_id)
            for thu in THU_LIST:
                for lo, hi in (SANG, CHIEU):
                    for start in range(lo, hi - n + 2):
                        if _overlap_busy(busy_gv, pc['giang_vien_id'], thu, start, n):
                            continue
                        if _overlap_busy(busy_lop, pc['lop_hoc_id'], thu, start, n):
                            continue
                        r = _chon_phong(pc, phong_hocs, busy_phong, thu, start, n)
                        if not r:
                            continue
                        phong, penalty = r
                        diem = (
                            penalty,                                   # đúng loại/đủ chỗ trước
                            1 if thu in ngay_da_dung else 0,           # tránh cùng 1 môn 2 buổi/ngày
                            tai_ngay.get((pc['lop_hoc_id'], thu), 0),  # rải đều các ngày
                            1 if thu == 7 else 0,                      # hạn chế Thứ 7
                            0 if lo == SANG[0] else 1,                 # ưu tiên buổi sáng
                            thu, start,
                        )
                        if ung_vien is None or diem < ung_vien[0]:
                            ung_vien = (diem, thu, start, phong['id'])
            if ung_vien is None:
                continue  # không còn chỗ trống: bỏ qua buổi này (app sẽ báo thiếu tiết)
            _, thu, start, phong_id = ung_vien
            _mark(busy_gv, pc['giang_vien_id'], thu, start, n)
            _mark(busy_lop, pc['lop_hoc_id'], thu, start, n)
            _mark(busy_phong, phong_id, thu, start, n)
            tai_ngay[(pc['lop_hoc_id'], thu)] = tai_ngay.get((pc['lop_hoc_id'], thu), 0) + n
            ngay_da_dung.add(thu)
            ket_qua.append({'phan_cong_id': pc['id'], 'phong_hoc_id': phong_id,
                            'thu': thu, 'tiet_bat_dau': start, 'so_tiet': n})
    return ket_qua

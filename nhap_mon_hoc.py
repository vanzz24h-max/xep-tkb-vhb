"""
Nhập danh sách môn học theo ngành vào cơ sở dữ liệu.

Cách chạy (trong thư mục dự án, SAU KHI đã chạy `python app.py` bản mới ít nhất một lần):
    python nhap_mon_hoc.py                # nhập 150 môn của 15 nhóm (14 ngành + môn đại cương)
    python nhap_mon_hoc.py --xoa-mau      # xóa 6 môn mẫu cũ (CNPM, CSDL, ...) rồi nhập

Quy ước:
- Cột "Mã ngành" của môn = mã ngành của lớp (CNTT, KTO, LOG, NNA, NNTC, QHCC, TKDH, TMDT, TTDPT, YHCT, DD, DUOC, KT, KTOAN).
  Môn đại cương dùng chung cho mọi ngành có mã ngành là DC.
- Ngành Kế toán dùng mã KTOAN (Kinh tế giữ KT) để hai ngành không trùng mã. Nhớ đổi mã ngành của lớp Kế toán thành KTOAN.
- Số tín chỉ: 3 tín chỉ = 45 tiết (mặc định), 2 tín chỉ = 30 tiết (các môn ngắn như Kỹ năng mềm, Giáo dục thể chất...).
- Loại phòng: môn lập trình, thiết kế, phần mềm -> Phòng máy; môn thí nghiệm, thực hành nghề, xưởng -> Thực hành;
  Giáo dục quốc phòng / thể chất -> Hội trường; còn lại -> Phòng thường. Có thể sửa lại trong mục Môn học.
- Nếu chưa có phòng loại Thực hành, script thêm 3 phòng TH101, TH102, TH103 (sức chứa 40) để các môn thực hành có chỗ xếp.
  Thêm cờ --khong-them-phong nếu không muốn.
- Chạy lại nhiều lần không bị trùng (môn đã có cùng mã ngành và tên môn sẽ được bỏ qua).
"""
import argparse
import os
import sqlite3

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')

MAY, TH, HT = 'May', 'Thuc hanh', 'Hoi truong'     # loại phòng đặc biệt; mặc định là 'Thuong'

# mã ngành -> (tên ngành, [tên môn]); loại phòng và tín chỉ đặt riêng bên dưới
NGANH = {
    'CNTT': ('Công nghệ thông tin', [
        'Lập trình cơ bản', 'Cấu trúc dữ liệu và giải thuật', 'Cơ sở dữ liệu', 'Mạng máy tính', 'Hệ điều hành',
        'Kỹ thuật phần mềm', 'Lập trình hướng đối tượng', 'Lập trình Web', 'Trí tuệ nhân tạo', 'An toàn thông tin',
        'Phân tích thiết kế hệ thống', 'Toán rời rạc']),
    'KTO': ('Kỹ thuật ô tô', [
        'Cơ khí đại cương', 'Vẽ kỹ thuật', 'Nguyên lý động cơ đốt trong', 'Kết cấu ô tô', 'Điện ô tô',
        'Hệ thống truyền lực', 'Hệ thống phanh và treo', 'Chẩn đoán và sửa chữa ô tô', 'Ô tô điện và hybrid',
        'Điều khiển tự động trên ô tô']),
    'LOG': ('Logistics & Quản lý chuỗi cung ứng', [
        'Nhập môn Logistics', 'Quản trị chuỗi cung ứng', 'Quản trị kho hàng', 'Vận tải và giao nhận quốc tế',
        'Thương mại quốc tế', 'Hải quan', 'Quản trị mua hàng', 'Hoạch định nhu cầu', 'Thanh toán quốc tế']),
    'NNA': ('Ngôn ngữ Anh', [
        'Ngữ âm và âm vị học', 'Ngữ pháp tiếng Anh', 'Nghe – Nói – Đọc – Viết', 'Văn học Anh – Mỹ', 'Biên dịch',
        'Phiên dịch', 'Tiếng Anh thương mại', 'Ngôn ngữ học đại cương', 'Văn hóa các nước nói tiếng Anh',
        'Phương pháp giảng dạy tiếng Anh']),
    'NNTC': ('Ngôn ngữ Trung Quốc', [
        'Hán ngữ cơ bản', 'Nghe – Nói – Đọc – Viết tiếng Trung', 'Ngữ pháp Hán ngữ', 'Hán tự', 'Dịch thuật Trung – Việt',
        'Tiếng Trung thương mại', 'Văn hóa Trung Quốc', 'Lịch sử Trung Quốc', 'Tiếng Trung du lịch']),
    'QHCC': ('Quan hệ công chúng', [
        'Nhập môn Quan hệ công chúng', 'Truyền thông marketing tích hợp', 'Quản trị khủng hoảng truyền thông',
        'Tổ chức sự kiện', 'Viết cho PR', 'Truyền thông xã hội', 'Tâm lý học truyền thông', 'Đạo đức nghề nghiệp',
        'Quan hệ báo chí']),
    'TKDH': ('Thiết kế đồ họa', [
        'Nguyên lý thị giác', 'Typography', 'Photoshop', 'Illustrator', 'Thiết kế nhận diện thương hiệu', 'Thiết kế UI/UX',
        'Thiết kế bao bì', 'Vẽ mỹ thuật cơ bản', 'Lịch sử mỹ thuật', 'Nhiếp ảnh', 'Motion graphics']),
    'TMDT': ('Thương mại điện tử', [
        'Nhập môn Thương mại điện tử', 'Marketing số', 'Quản trị website bán hàng', 'Thanh toán điện tử',
        'Logistics thương mại điện tử', 'Phân tích dữ liệu kinh doanh', 'SEO và quảng cáo trực tuyến',
        'Luật Thương mại điện tử', 'Quản trị quan hệ khách hàng (CRM)']),
    'TTDPT': ('Truyền thông đa phương tiện', [
        'Cơ sở lý luận truyền thông', 'Báo chí đa phương tiện', 'Quay phim và dựng phim', 'Thiết kế đồ họa 2D/3D',
        'Sản xuất podcast', 'Kịch bản truyền thông', 'Nhiếp ảnh báo chí', 'Truyền thông kỹ thuật số',
        'Sản xuất chương trình truyền hình']),
    'YHCT': ('Y học cổ truyền', [
        'Giải phẫu học', 'Sinh lý học', 'Lý luận cơ bản Y học cổ truyền', 'Dược liệu học', 'Châm cứu',
        'Xoa bóp bấm huyệt', 'Bệnh học nội khoa YHCT', 'Phương tễ', 'Dưỡng sinh', 'Kết hợp Đông – Tây y']),
    'DD': ('Điều dưỡng', [
        'Điều dưỡng cơ bản', 'Giải phẫu – Sinh lý', 'Dược lý', 'Chăm sóc người bệnh nội khoa',
        'Chăm sóc người bệnh ngoại khoa', 'Điều dưỡng nhi khoa', 'Điều dưỡng sản phụ khoa', 'Dinh dưỡng và tiết chế',
        'Kiểm soát nhiễm khuẩn', 'Cấp cứu ban đầu']),
    'DUOC': ('Dược học', [
        'Hóa đại cương – vô cơ', 'Hóa hữu cơ', 'Hóa phân tích', 'Hóa dược', 'Dược lý', 'Bào chế và sinh dược học',
        'Dược liệu', 'Dược lâm sàng', 'Pháp chế dược', 'Kiểm nghiệm thuốc', 'Độc chất học']),
    'KT': ('Kinh tế', [
        'Kinh tế vi mô', 'Kinh tế vĩ mô', 'Nguyên lý thống kê', 'Kinh tế lượng', 'Tài chính – Tiền tệ',
        'Kinh tế quốc tế', 'Kinh tế phát triển', 'Luật kinh tế', 'Quản trị học', 'Marketing căn bản']),
    'KTOAN': ('Kế toán', [
        'Nguyên lý kế toán', 'Kế toán tài chính', 'Kế toán quản trị', 'Kế toán chi phí', 'Kiểm toán căn bản', 'Thuế',
        'Phân tích báo cáo tài chính', 'Kế toán máy (MISA)', 'Tài chính doanh nghiệp', 'Hệ thống thông tin kế toán']),
    'DC': ('Môn đại cương (dùng chung)', [
        'Triết học Mác – Lênin', 'Kinh tế chính trị Mác – Lênin', 'Chủ nghĩa xã hội khoa học', 'Tư tưởng Hồ Chí Minh',
        'Lịch sử Đảng Cộng sản Việt Nam', 'Pháp luật đại cương', 'Tin học đại cương', 'Tiếng Anh cơ bản',
        'Giáo dục quốc phòng', 'Giáo dục thể chất', 'Kỹ năng mềm']),
}

# môn cần phòng đặc biệt; môn không có trong bảng này dùng phòng thường
LOAI_PHONG = {
    # Phòng máy
    'Lập trình cơ bản': MAY, 'Cấu trúc dữ liệu và giải thuật': MAY, 'Cơ sở dữ liệu': MAY, 'Mạng máy tính': MAY,
    'Lập trình hướng đối tượng': MAY, 'Lập trình Web': MAY, 'Trí tuệ nhân tạo': MAY, 'An toàn thông tin': MAY,
    'Typography': MAY, 'Photoshop': MAY, 'Illustrator': MAY, 'Thiết kế nhận diện thương hiệu': MAY,
    'Thiết kế UI/UX': MAY, 'Thiết kế bao bì': MAY, 'Motion graphics': MAY, 'Thiết kế đồ họa 2D/3D': MAY,
    'Báo chí đa phương tiện': MAY, 'Truyền thông kỹ thuật số': MAY, 'Quản trị website bán hàng': MAY,
    'SEO và quảng cáo trực tuyến': MAY, 'Phân tích dữ liệu kinh doanh': MAY, 'Marketing số': MAY,
    'Kế toán máy (MISA)': MAY, 'Hệ thống thông tin kế toán': MAY, 'Tin học đại cương': MAY,
    # Thực hành (phòng thí nghiệm, xưởng, mô phỏng, studio)
    'Cơ khí đại cương': TH, 'Kết cấu ô tô': TH, 'Điện ô tô': TH, 'Hệ thống truyền lực': TH, 'Hệ thống phanh và treo': TH,
    'Chẩn đoán và sửa chữa ô tô': TH, 'Ô tô điện và hybrid': TH, 'Điều khiển tự động trên ô tô': TH,
    'Nghe – Nói – Đọc – Viết': TH, 'Phiên dịch': TH, 'Nghe – Nói – Đọc – Viết tiếng Trung': TH,
    'Vẽ mỹ thuật cơ bản': TH, 'Nhiếp ảnh': TH, 'Quay phim và dựng phim': TH, 'Sản xuất podcast': TH,
    'Nhiếp ảnh báo chí': TH, 'Sản xuất chương trình truyền hình': TH, 'Tổ chức sự kiện': TH,
    'Giải phẫu học': TH, 'Dược liệu học': TH, 'Châm cứu': TH, 'Xoa bóp bấm huyệt': TH, 'Dưỡng sinh': TH,
    'Điều dưỡng cơ bản': TH, 'Giải phẫu – Sinh lý': TH, 'Chăm sóc người bệnh nội khoa': TH,
    'Chăm sóc người bệnh ngoại khoa': TH, 'Điều dưỡng nhi khoa': TH, 'Điều dưỡng sản phụ khoa': TH,
    'Kiểm soát nhiễm khuẩn': TH, 'Cấp cứu ban đầu': TH,
    'Hóa đại cương – vô cơ': TH, 'Hóa hữu cơ': TH, 'Hóa phân tích': TH, 'Hóa dược': TH,
    'Bào chế và sinh dược học': TH, 'Dược liệu': TH, 'Kiểm nghiệm thuốc': TH, 'Độc chất học': TH,
    # Hội trường (học ngoài trời / lớp lớn)
    'Giáo dục quốc phòng': HT, 'Giáo dục thể chất': HT,
}

# môn 2 tín chỉ (30 tiết); còn lại 3 tín chỉ (45 tiết)
HAI_TIN_CHI = {
    'Dưỡng sinh', 'Kết hợp Đông – Tây y', 'Đạo đức nghề nghiệp', 'Tiếng Trung du lịch', 'Hải quan',
    'Luật Thương mại điện tử', 'Sản xuất podcast', 'Lịch sử mỹ thuật', 'Pháp chế dược', 'Kiểm soát nhiễm khuẩn',
    'Cấp cứu ban đầu', 'Tư tưởng Hồ Chí Minh', 'Lịch sử Đảng Cộng sản Việt Nam', 'Chủ nghĩa xã hội khoa học',
    'Pháp luật đại cương', 'Giáo dục quốc phòng', 'Giáo dục thể chất', 'Kỹ năng mềm', 'Thuế',
}

MON_MAU_CU = ('CNPM', 'CSDL', 'LTJAVA', 'MANG', 'PYTHON', 'TOANCAO')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xoa-mau', action='store_true',
                    help='xóa 6 môn mẫu cũ (CNPM, CSDL, LTJAVA, MANG, PYTHON, TOANCAO) cùng phân công và tiết học của chúng')
    ap.add_argument('--khong-them-phong', action='store_true', help='không tự thêm phòng thực hành')
    args = ap.parse_args()

    if not os.path.exists(DB):
        raise SystemExit('Chưa có tkb_vhb.db. Hãy chạy `python app.py` một lần trước rồi thử lại.')
    db = sqlite3.connect(DB)
    db.execute('PRAGMA foreign_keys = ON')
    sql = (db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='mon_hoc'").fetchone() or [''])[0] or ''
    if 'UNIQUE' in sql.replace('UNIQUE (ma_mon, ten_mon)', ''):
        raise SystemExit('CSDL chưa nâng cấp (bảng môn học còn ràng buộc cũ). Hãy chạy `python app.py` bằng bản app.py '
                         'mới nhất rồi tắt đi, sau đó chạy lại script này.')

    if args.xoa_mau:
        ids = [r[0] for r in db.execute(
            f"SELECT id FROM mon_hoc WHERE ma_mon IN ({','.join('?' * len(MON_MAU_CU))})", MON_MAU_CU)]
        for i in ids:
            db.execute('DELETE FROM thoi_khoa_bieu WHERE phan_cong_id IN (SELECT id FROM phan_cong WHERE mon_hoc_id=?)', (i,))
            db.execute('DELETE FROM phan_cong WHERE mon_hoc_id=?', (i,))
            db.execute('DELETE FROM mon_hoc WHERE id=?', (i,))
        print(f'Đã xóa {len(ids)} môn mẫu cũ (và phân công, tiết học liên quan).')

    them, bo_qua = 0, 0
    dem_loai = {}
    for ma, (ten_nganh, mons) in NGANH.items():
        for ten in mons:
            tin_chi = 2 if ten in HAI_TIN_CHI else 3
            loai = LOAI_PHONG.get(ten, 'Thuong')
            cur = db.execute('INSERT OR IGNORE INTO mon_hoc (ma_mon, ten_mon, so_tin_chi, so_tiet, loai_phong) '
                             'VALUES (?,?,?,?,?)', (ma, ten, tin_chi, tin_chi * 15, loai))
            if cur.rowcount:
                them += 1
                dem_loai[loai] = dem_loai.get(loai, 0) + 1
            else:
                bo_qua += 1

    them_phong = 0
    if not args.khong_them_phong and not db.execute("SELECT 1 FROM phong_hoc WHERE loai_phong='Thuc hanh'").fetchone():
        for ma_p in ('TH101', 'TH102', 'TH103'):
            cur = db.execute("INSERT OR IGNORE INTO phong_hoc (ma_phong, ten_phong, suc_chua, loai_phong) VALUES (?,?,?,?)",
                             (ma_p, f'Phòng thực hành {ma_p}', 40, 'Thuc hanh'))
            them_phong += cur.rowcount
    db.commit()
    db.close()

    ten_loai = {'Thuong': 'phòng thường', 'May': 'phòng máy', 'Thuc hanh': 'thực hành', 'Hoi truong': 'hội trường'}
    print(f'Đã nhập {them} môn học' + (f' (bỏ qua {bo_qua} môn đã có)' if bo_qua else '') + ':')
    for ma, (ten_nganh, mons) in NGANH.items():
        print(f'  - {ma:6s} {ten_nganh}: {len(mons)} môn')
    print('Theo loại phòng: ' + ', '.join(f'{ten_loai[k]} {v}' for k, v in dem_loai.items()) + '.')
    if them_phong:
        print(f'Đã thêm {them_phong} phòng thực hành (TH101-TH103, sức chứa 40).')
    print('\nNhớ đổi Mã ngành của lớp Kế toán thành KTOAN (mục Lớp học) nếu chưa đổi.')


if __name__ == '__main__':
    main()

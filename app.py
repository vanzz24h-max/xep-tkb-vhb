from flask import (Flask, render_template, request, redirect, url_for,
                   jsonify, flash, g, abort, Response, session)
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
import io
import csv
import unicodedata
import re
import secrets
import hmac
import time
import threading
from datetime import datetime

from scheduler import generate_timetable_raw, generate_timetable, MAX_TIET_NGAY_GV

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'vhb-secret-2024')
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')

# ===================== HẰNG SỐ =====================

DEFAULT_HK = 'HK1-2024'
THU_LIST = [2, 3, 4, 5, 6, 7]
THU_NAME = {2: 'Thứ 2', 3: 'Thứ 3', 4: 'Thứ 4', 5: 'Thứ 5', 6: 'Thứ 6', 7: 'Thứ 7'}
SO_TIET_NGAY = 12
TIET_GIO = {1: '07:00', 2: '07:50', 3: '08:40', 4: '09:35', 5: '10:25', 6: '11:15',
            7: '13:00', 8: '13:50', 9: '14:40', 10: '15:35', 11: '16:25', 12: '17:15'}
LOAI_PHONG = {'Thuong': 'Phòng thường', 'May': 'Phòng máy', 'Thuc hanh': 'Thực hành', 'Hoi truong': 'Hội trường'}
LOAI_OPTS = list(LOAI_PHONG.items())

# Cấu hình các danh mục (dùng chung 1 bộ route + template cho CRUD)
ENTITIES = {
    'giang-vien': {
        'table': 'giang_vien', 'title': 'Giảng viên', 'singular': 'giảng viên',
        'icon': 'bi-person-badge', 'order': 'ma_gv',
        'fields': [
            {'name': 'ma_gv', 'label': 'Mã giảng viên', 'required': True, 'placeholder': 'VD: GV006'},
            {'name': 'ten_gv', 'label': 'Họ và tên', 'required': True},
            {'name': 'khoa', 'label': 'Khoa / Bộ môn'},
        ],
        'cols': [('ma_gv', 'Mã', 'code'), ('ten_gv', 'Họ và tên', None), ('khoa', 'Khoa', None)],
    },
    'phong-hoc': {
        'table': 'phong_hoc', 'title': 'Phòng học', 'singular': 'phòng học',
        'icon': 'bi-door-open', 'order': 'ma_phong',
        'fields': [
            {'name': 'ma_phong', 'label': 'Mã phòng', 'required': True, 'placeholder': 'VD: A103'},
            {'name': 'ten_phong', 'label': 'Tên phòng'},
            {'name': 'suc_chua', 'label': 'Sức chứa (người)', 'type': 'number', 'default': 50, 'min': 1},
            {'name': 'loai_phong', 'label': 'Loại phòng', 'type': 'select', 'opts': LOAI_OPTS},
        ],
        'cols': [('ma_phong', 'Mã', 'code'), ('ten_phong', 'Tên phòng', None),
                 ('suc_chua', 'Sức chứa', 'num'), ('loai_phong', 'Loại', 'badge')],
    },
    'mon-hoc': {
        'table': 'mon_hoc', 'title': 'Môn học', 'singular': 'môn học',
        'icon': 'bi-journal-bookmark', 'order': 'ma_mon',
        'fields': [
            {'name': 'ma_mon', 'label': 'Mã ngành', 'required': True, 'placeholder': 'VD: CNTT'},
            {'name': 'ten_mon', 'label': 'Tên môn', 'required': True},
            {'name': 'so_tin_chi', 'label': 'Số tín chỉ', 'type': 'number', 'default': 3, 'min': 1},
            {'name': 'so_tiet', 'label': 'Tổng số tiết', 'type': 'number', 'default': 45, 'min': 1},
            {'name': 'loai_phong', 'label': 'Loại phòng cần dùng', 'type': 'select', 'opts': LOAI_OPTS},
        ],
        'cols': [('ma_mon', 'Mã ngành', 'code'), ('ten_mon', 'Tên môn', None), ('so_tin_chi', 'Tín chỉ', 'num'),
                 ('so_tiet', 'Số tiết', 'num'), ('loai_phong', 'Phòng', 'badge')],
    },
    'lop-hoc': {
        'table': 'lop_hoc', 'title': 'Lớp học', 'singular': 'lớp học',
        'icon': 'bi-people', 'order': 'ma_nganh, ten_lop',
        'fields': [
            {'name': 'ma_lop', 'label': 'Tên ngành', 'required': True, 'placeholder': 'VD: Công nghệ thông tin'},
            {'name': 'ma_nganh', 'label': 'Mã ngành', 'required': True, 'placeholder': 'VD: CNTT'},
            {'name': 'ten_lop', 'label': 'Tên lớp', 'required': True, 'placeholder': 'VD: CNTT K3A'},
            {'name': 'si_so', 'label': 'Sĩ số', 'type': 'number', 'default': 40, 'min': 1},
            {'name': 'khoa_hoc', 'label': 'Khóa', 'placeholder': 'VD: 2024'},
        ],
        'cols': [('ma_nganh', 'Mã ngành', 'code'), ('ma_lop', 'Tên ngành', None), ('ten_lop', 'Tên lớp', None),
                 ('si_so', 'Sĩ số', 'num'), ('khoa_hoc', 'Khóa', None)],
    },
    'sinh-vien': {
        'table': 'sinh_vien', 'title': 'Sinh viên', 'singular': 'sinh viên',
        'icon': 'bi-mortarboard', 'order': 'ma_sv',
        'list_sql': """
            SELECT sv.id, sv.ma_sv, sv.ho_ten, l.ten_lop
            FROM sinh_vien sv LEFT JOIN lop_hoc l ON sv.lop_hoc_id = l.id
            ORDER BY l.ten_lop, sv.ma_sv""",
        'fields': [
            {'name': 'ma_sv', 'label': 'Mã sinh viên', 'required': True, 'placeholder': 'VD: SV0101'},
            {'name': 'ho_ten', 'label': 'Họ và tên', 'required': True},
            {'name': 'lop_hoc_id', 'label': 'Lớp', 'type': 'select', 'required': True,
             'opts_sql': "SELECT id, ten_lop FROM lop_hoc ORDER BY ten_lop"},
        ],
        'cols': [('ma_sv', 'Mã SV', 'code'), ('ho_ten', 'Họ và tên', None), ('ten_lop', 'Lớp', None)],
    },
    'phan-cong': {
        'table': 'phan_cong', 'title': 'Phân công giảng dạy', 'singular': 'phân công',
        'icon': 'bi-diagram-3', 'order': 'id',
        'list_sql': """
            SELECT pc.id, gv.ten_gv, m.ma_mon || ' - ' || m.ten_mon AS mon, l.ten_lop, pc.so_tiet_tuan,
                   (SELECT COALESCE(SUM(t.so_tiet), 0) FROM thoi_khoa_bieu t
                     WHERE t.phan_cong_id = pc.id AND t.hoc_ky = pc.hoc_ky) AS da_xep
            FROM phan_cong pc
            JOIN giang_vien gv ON pc.giang_vien_id = gv.id
            JOIN mon_hoc m ON pc.mon_hoc_id = m.id
            JOIN lop_hoc l ON pc.lop_hoc_id = l.id
            WHERE pc.hoc_ky = ?
            ORDER BY l.ten_lop, gv.ten_gv""",
        'fields': [
            {'name': 'giang_vien_id', 'label': 'Giảng viên', 'type': 'select', 'required': True,
             'opts_sql': "SELECT id, ma_gv || ' - ' || ten_gv FROM giang_vien ORDER BY ten_gv"},
            {'name': 'mon_hoc_id', 'label': 'Môn học', 'type': 'select', 'required': True,
             'opts_sql': "SELECT id, ma_mon || ' - ' || ten_mon FROM mon_hoc ORDER BY ten_mon"},
            {'name': 'lop_hoc_id', 'label': 'Lớp học', 'type': 'select', 'required': True,
             'opts_sql': "SELECT id, ten_lop FROM lop_hoc ORDER BY ten_lop"},
            {'name': 'so_tiet_tuan', 'label': 'Số tiết / tuần', 'type': 'number', 'default': 3, 'min': 1, 'max': 12},
        ],
        'cols': [('ten_gv', 'Giảng viên', None), ('mon', 'Môn học', None), ('ten_lop', 'Lớp', None),
                 ('so_tiet_tuan', 'Tiết / tuần', 'progress')],
    },
}

# ===================== DB HELPERS =====================

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db:
        db.close()

def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rv = cur.fetchall()
    return (rv[0] if rv else None) if one else rv

def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid

def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS giang_vien (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_gv TEXT UNIQUE NOT NULL,
            ten_gv TEXT NOT NULL,
            khoa TEXT
        );
        CREATE TABLE IF NOT EXISTS phong_hoc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_phong TEXT UNIQUE NOT NULL,
            ten_phong TEXT,
            suc_chua INTEGER DEFAULT 50,
            loai_phong TEXT DEFAULT 'Thuong'
        );
        CREATE TABLE IF NOT EXISTS mon_hoc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_mon TEXT NOT NULL,          -- hiển thị là "Mã ngành" (nhiều môn thuộc cùng một ngành)
            ten_mon TEXT NOT NULL,
            so_tin_chi INTEGER DEFAULT 3,
            so_tiet INTEGER DEFAULT 45,
            loai_phong TEXT DEFAULT 'Thuong',
            UNIQUE (ma_mon, ten_mon)
        );
        CREATE TABLE IF NOT EXISTS lop_hoc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_lop TEXT NOT NULL,          -- hiển thị là "Tên ngành" (nhiều lớp có thể cùng ngành)
            ma_nganh TEXT NOT NULL DEFAULT '',
            ten_lop TEXT NOT NULL,
            si_so INTEGER DEFAULT 40,
            khoa_hoc TEXT
        );
        CREATE TABLE IF NOT EXISTS phan_cong (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            giang_vien_id INTEGER REFERENCES giang_vien(id),
            mon_hoc_id INTEGER REFERENCES mon_hoc(id),
            lop_hoc_id INTEGER REFERENCES lop_hoc(id),
            so_tiet_tuan INTEGER DEFAULT 3,
            hoc_ky TEXT NOT NULL DEFAULT 'HK1-2024'
        );
        CREATE TABLE IF NOT EXISTS thoi_khoa_bieu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phan_cong_id INTEGER REFERENCES phan_cong(id),
            phong_hoc_id INTEGER REFERENCES phong_hoc(id),
            thu INTEGER NOT NULL,
            tiet_bat_dau INTEGER NOT NULL,
            so_tiet INTEGER DEFAULT 3,
            hoc_ky TEXT DEFAULT 'HK1-2024'
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'sinh_vien',
            ho_ten TEXT,
            giang_vien_id INTEGER REFERENCES giang_vien(id) ON DELETE CASCADE,
            lop_hoc_id INTEGER REFERENCES lop_hoc(id) ON DELETE CASCADE,
            sinh_vien_id INTEGER REFERENCES sinh_vien(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS sinh_vien (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_sv TEXT UNIQUE NOT NULL,
            ho_ten TEXT NOT NULL,
            lop_hoc_id INTEGER NOT NULL REFERENCES lop_hoc(id)
        );
        CREATE TABLE IF NOT EXISTS nhat_ky (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            thoi_gian TEXT NOT NULL,
            username TEXT,
            vai_tro TEXT,
            hanh_dong TEXT NOT NULL,
            chi_tiet TEXT,
            ip TEXT
        );
        CREATE TABLE IF NOT EXISTS xep_bao_cao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hoc_ky TEXT NOT NULL,
            loai TEXT NOT NULL,
            phan_cong_id INTEGER REFERENCES phan_cong(id) ON DELETE CASCADE,
            chi_tiet TEXT,
            thoi_gian TEXT
        );
    """)
    # Nâng cấp database cũ: thêm cột sinh_vien_id cho bảng users nếu chưa có
    if 'sinh_vien_id' not in [r[1] for r in db.execute("PRAGMA table_info(users)")]:
        db.execute("ALTER TABLE users ADD COLUMN sinh_vien_id INTEGER REFERENCES sinh_vien(id) ON DELETE CASCADE")
    db.commit()
    db.close()

def seed_data():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    if db.execute("SELECT COUNT(*) FROM giang_vien").fetchone()[0] > 0:
        db.close()
        return
    db.executescript("""
        INSERT INTO giang_vien (ma_gv, ten_gv, khoa) VALUES
            ('GV001', 'Nguyễn Văn An', 'Công nghệ thông tin'),
            ('GV002', 'Trần Thị Bình', 'Công nghệ thông tin'),
            ('GV003', 'Lê Minh Châu', 'Toán - Tin'),
            ('GV004', 'Phạm Thị Dung', 'Kinh tế'),
            ('GV005', 'Hoàng Văn Em', 'Công nghệ thông tin');

        INSERT INTO phong_hoc (ma_phong, ten_phong, suc_chua, loai_phong) VALUES
            ('A101', 'Phòng A101', 50, 'Thuong'),
            ('A102', 'Phòng A102', 50, 'Thuong'),
            ('B201', 'Phòng máy B201', 40, 'May'),
            ('B202', 'Phòng máy B202', 40, 'May'),
            ('C301', 'Hội trường C301', 100, 'Hoi truong');

        INSERT INTO mon_hoc (ma_mon, ten_mon, so_tin_chi, so_tiet, loai_phong) VALUES
            ('CNPM', 'Công nghệ phần mềm', 3, 45, 'Thuong'),
            ('CSDL', 'Cơ sở dữ liệu', 3, 45, 'Thuong'),
            ('LTJAVA', 'Lập trình Java', 3, 45, 'May'),
            ('MANG', 'Mạng máy tính', 3, 45, 'Thuong'),
            ('PYTHON', 'Lập trình Python', 2, 30, 'May'),
            ('TOANCAO', 'Toán cao cấp', 3, 45, 'Thuong');

        INSERT INTO lop_hoc (ma_lop, ma_nganh, ten_lop, si_so, khoa_hoc) VALUES
            ('Công nghệ thông tin', 'CNTT', 'CNTT K1A', 45, '2022'),
            ('Công nghệ thông tin', 'CNTT', 'CNTT K1B', 42, '2022'),
            ('Công nghệ thông tin', 'CNTT', 'CNTT K2A', 38, '2023'),
            ('Kinh tế', 'KT', 'Kinh tế K1', 50, '2022');
    """)
    db.commit()
    gvs = {r['ma_gv']: r['id'] for r in db.execute("SELECT id, ma_gv FROM giang_vien")}
    mons = {r['ma_mon']: r['id'] for r in db.execute("SELECT id, ma_mon FROM mon_hoc")}
    lops = {r['ten_lop']: r['id'] for r in db.execute("SELECT id, ten_lop FROM lop_hoc")}
    pcs = [
        (gvs['GV001'], mons['CNPM'], lops['CNTT K1A'], 3),
        (gvs['GV001'], mons['CSDL'], lops['CNTT K1B'], 3),
        (gvs['GV002'], mons['LTJAVA'], lops['CNTT K1A'], 3),
        (gvs['GV002'], mons['LTJAVA'], lops['CNTT K1B'], 3),
        (gvs['GV003'], mons['TOANCAO'], lops['CNTT K1A'], 3),
        (gvs['GV003'], mons['TOANCAO'], lops['CNTT K1B'], 3),
        (gvs['GV004'], mons['MANG'], lops['CNTT K2A'], 3),
        (gvs['GV005'], mons['PYTHON'], lops['CNTT K2A'], 2),
        (gvs['GV001'], mons['CNPM'], lops['Kinh tế K1'], 3),
    ]
    db.executemany("INSERT INTO phan_cong (giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan) VALUES (?,?,?,?)", pcs)
    db.commit()
    db.close()
    print("Đã tạo dữ liệu mẫu!")

SAMPLE_SV = ['Nguyễn Hoàng Anh', 'Trần Minh Quân', 'Lê Thu Hà', 'Phạm Gia Bảo', 'Hoàng Ngọc Mai',
             'Vũ Đức Huy', 'Đặng Thảo Nguyên', 'Bùi Quang Vinh', 'Ngô Phương Linh', 'Đỗ Tuấn Kiệt',
             'Phan Khánh Vy', 'Lý Hải Đăng']


def seed_sinh_vien():
    """Tạo sinh viên mẫu 1 lần duy nhất (đánh dấu bằng PRAGMA user_version) để demo."""
    db = sqlite3.connect(DATABASE)
    if db.execute("PRAGMA user_version").fetchone()[0] < 1:
        n = 0
        for (lop_id,) in db.execute("SELECT id FROM lop_hoc ORDER BY id").fetchall():
            for k in range(3):
                db.execute("INSERT OR IGNORE INTO sinh_vien (ma_sv, ho_ten, lop_hoc_id) VALUES (?,?,?)",
                           (f"SV{lop_id:02d}{k + 1:02d}", SAMPLE_SV[n % len(SAMPLE_SV)], lop_id))
                n += 1
        db.execute("PRAGMA user_version = 1")
        db.commit()
    db.close()


def migrate_loai_phong():
    """Chuyển dữ liệu cũ (Lý thuyết / Thực hành) sang 4 loại phòng mới. Chạy một lần (user_version < 2)."""
    db = sqlite3.connect(DATABASE)
    if db.execute("PRAGMA user_version").fetchone()[0] < 2:
        db.execute("UPDATE phong_hoc SET loai_phong='May' WHERE loai_phong='Thuc hanh' AND lower(ten_phong) LIKE '%máy%'")
        db.execute("UPDATE phong_hoc SET loai_phong='Hoi truong' WHERE loai_phong='Ly thuyet' AND lower(ten_phong) LIKE '%hội trường%'")
        db.execute("UPDATE phong_hoc SET loai_phong='Thuong' WHERE loai_phong='Ly thuyet' OR loai_phong IS NULL")
        db.execute("UPDATE mon_hoc SET loai_phong='May' WHERE loai_phong='Thuc hanh'")
        db.execute("UPDATE mon_hoc SET loai_phong='Thuong' WHERE loai_phong='Ly thuyet' OR loai_phong IS NULL")
        db.execute("PRAGMA user_version = 2")
        db.commit()
    db.close()


def migrate_mon_hoc():
    """Bỏ ràng buộc UNIQUE của ma_mon (nay là "Mã ngành", nhiều môn dùng chung); chỉ không cho trùng (mã ngành, tên môn)."""
    db = sqlite3.connect(DATABASE)
    sql = (db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='mon_hoc'").fetchone() or [''])[0] or ''
    if re.search(r'ma_mon\s+TEXT\s+UNIQUE', sql):
        db.execute("PRAGMA foreign_keys = OFF")
        db.executescript("""
            CREATE TABLE mon_hoc_moi (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ma_mon TEXT NOT NULL,
                ten_mon TEXT NOT NULL,
                so_tin_chi INTEGER DEFAULT 3,
                so_tiet INTEGER DEFAULT 45,
                loai_phong TEXT DEFAULT 'Thuong',
                UNIQUE (ma_mon, ten_mon)
            );
            INSERT INTO mon_hoc_moi (id, ma_mon, ten_mon, so_tin_chi, so_tiet, loai_phong)
                SELECT id, ma_mon, ten_mon, so_tin_chi, so_tiet, loai_phong FROM mon_hoc;
            DROP TABLE mon_hoc;
            ALTER TABLE mon_hoc_moi RENAME TO mon_hoc;
        """)
        db.execute("PRAGMA foreign_keys = ON")
        db.commit()
    db.close()


def migrate_lop_hoc():
    """Thêm cột ma_nganh và bỏ ràng buộc UNIQUE của ma_lop (cột này nay là "Tên ngành", nhiều lớp có thể trùng)."""
    db = sqlite3.connect(DATABASE)
    if 'ma_nganh' not in [r[1] for r in db.execute("PRAGMA table_info(lop_hoc)")]:
        ten_nganh = {'CNTT': 'Công nghệ thông tin', 'KT': 'Kinh tế'}
        rows = db.execute("SELECT id, ma_lop, ten_lop, si_so, khoa_hoc FROM lop_hoc").fetchall()
        db.execute("PRAGMA foreign_keys = OFF")
        db.executescript("""
            CREATE TABLE lop_hoc_moi (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ma_lop TEXT NOT NULL,
                ma_nganh TEXT NOT NULL DEFAULT '',
                ten_lop TEXT NOT NULL,
                si_so INTEGER DEFAULT 40,
                khoa_hoc TEXT
            );
        """)
        for id_, ma_lop, ten_lop, si_so, khoa in rows:
            ma_nganh = re.sub(r'\d+$', '', ma_lop or '').upper()
            db.execute("INSERT INTO lop_hoc_moi (id, ma_lop, ma_nganh, ten_lop, si_so, khoa_hoc) VALUES (?,?,?,?,?,?)",
                       (id_, ten_nganh.get(ma_nganh, ma_lop), ma_nganh, ten_lop, si_so, khoa))
        db.executescript("DROP TABLE lop_hoc; ALTER TABLE lop_hoc_moi RENAME TO lop_hoc;")
        db.execute("PRAGMA foreign_keys = ON")
        db.commit()
    db.close()


def migrate_phan_cong_hoc_ky():
    """Phân công giảng dạy gắn theo học kỳ. Dữ liệu cũ thuộc HK1-2024; học kỳ khác đã có TKB thì nhân bản phân công."""
    db = sqlite3.connect(DATABASE)
    if 'hoc_ky' not in [r[1] for r in db.execute("PRAGMA table_info(phan_cong)")]:
        goc = [r[0] for r in db.execute("SELECT id FROM phan_cong")]
        db.execute(f"ALTER TABLE phan_cong ADD COLUMN hoc_ky TEXT NOT NULL DEFAULT '{DEFAULT_HK}'")
        for (h,) in db.execute("SELECT DISTINCT hoc_ky FROM thoi_khoa_bieu WHERE hoc_ky != ?", (DEFAULT_HK,)).fetchall():
            for old in goc:
                new = db.execute("""INSERT INTO phan_cong (giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan, hoc_ky)
                                    SELECT giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan, ? FROM phan_cong WHERE id=?""",
                                (h, old)).lastrowid
                db.execute("UPDATE thoi_khoa_bieu SET phan_cong_id=? WHERE hoc_ky=? AND phan_cong_id=?", (new, h, old))
                db.execute("UPDATE xep_bao_cao SET phan_cong_id=? WHERE hoc_ky=? AND phan_cong_id=?", (new, h, old))
        db.commit()
    db.close()


# ===================== ĐĂNG NHẬP / PHÂN QUYỀN =====================

ROLE_NAME = {'admin': 'Quản trị', 'giang_vien': 'Giảng viên', 'sinh_vien': 'Sinh viên'}
DEFAULT_PW = '123456'          # mật khẩu mặc định của giảng viên / sinh viên
ADMIN_DEFAULT_PW = 'admin123'  # mật khẩu mặc định của tài khoản admin
PW_METHOD = 'pbkdf2:sha256'
MIN_PW = 6

PUBLIC_ENDPOINTS = {'login', 'static'}
# Trang chỉ quản trị được vào (giảng viên / sinh viên chỉ xem thời khóa biểu của mình)
ADMIN_ONLY = {'index', 'crud_list', 'crud_form', 'crud_delete', 'xep_tkb', 'tkb_form',
              'tkb_delete', 'tkb_delete_all', 'sao_chep_tkb', 'xung_dot',
              'tai_khoan', 'tai_khoan_tao_thieu', 'tai_khoan_reset', 'tai_khoan_xoa', 'nhat_ky'}
UNSAFE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}

# ---- Giới hạn đăng nhập sai (lưu trong bộ nhớ, tắt server là xóa) ----
FAIL_LIMIT_USER = 5      # sai quá 5 lần cho 1 tên đăng nhập -> khóa
FAIL_LIMIT_IP = 20       # sai quá 20 lần từ 1 địa chỉ IP -> khóa
FAIL_WINDOW = 600        # đếm trong 10 phút gần nhất
LOCK_SECONDS = 300       # khóa 5 phút kể từ lần sai gần nhất
_fails = {}
_fails_lock = threading.Lock()


def _wait_seconds(key, limit):
    now = time.time()
    with _fails_lock:
        ts = [t for t in _fails.get(key, []) if now - t < FAIL_WINDOW]
        _fails[key] = ts
        if len(ts) >= limit:
            wait = ts[-1] + LOCK_SECONDS - now
            return int(wait) + 1 if wait > 0 else 0
    return 0


def _add_fail(key):
    now = time.time()
    with _fails_lock:
        if len(_fails) > 5000:  # dọn bớt để không phình bộ nhớ
            for k in [k for k, v in _fails.items() if not v or now - v[-1] > FAIL_WINDOW]:
                _fails.pop(k, None)
        _fails.setdefault(key, []).append(now)


def _clear_fails(key):
    with _fails_lock:
        _fails.pop(key, None)


# ---- CSRF ----
def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_hex(16)
    return session['_csrf']


app.jinja_env.globals['csrf_token'] = csrf_token


# ---- Nhật ký thay đổi ----
def client_ip():
    # Khi chạy qua Cloudflare Tunnel, IP thật nằm trong header CF-Connecting-IP
    return request.headers.get('CF-Connecting-IP') or request.remote_addr or ''


def summarize(d):
    return ', '.join(f"{k}={v}" for k, v in d.items())[:300]


def log_action(hanh_dong, chi_tiet='', username=None):
    """Ghi 1 dòng nhật ký. Lỗi ghi nhật ký không bao giờ làm hỏng thao tác chính."""
    try:
        u = current_user()
        name = username if username is not None else (u['username'] if u else '')
        role = u['role'] if (u and username is None) else ''
        execute("""INSERT INTO nhat_ky (thoi_gian, username, vai_tro, hanh_dong, chi_tiet, ip)
                   VALUES (?,?,?,?,?,?)""",
                (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), name, role, hanh_dong,
                 str(chi_tiet)[:500], client_ip()))
    except Exception:
        pass


# ---- Tài khoản ----
def sync_users(db):
    """Tạo tài khoản còn thiếu: admin, mỗi giảng viên 1 tài khoản, mỗi sinh viên 1 tài khoản."""
    n = 0
    default_hash = generate_password_hash(DEFAULT_PW, method=PW_METHOD)  # dùng chung để chạy nhanh
    if not db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        cur = db.execute("INSERT OR IGNORE INTO users (username, password_hash, role, ho_ten) VALUES (?,?,?,?)",
                         ('admin', generate_password_hash(ADMIN_DEFAULT_PW, method=PW_METHOD),
                          'admin', 'Quản trị viên'))
        n += cur.rowcount
    for r in db.execute("""SELECT id, ma_gv, ten_gv FROM giang_vien
                           WHERE id NOT IN (SELECT giang_vien_id FROM users WHERE giang_vien_id IS NOT NULL)""").fetchall():
        cur = db.execute("""INSERT OR IGNORE INTO users (username, password_hash, role, ho_ten, giang_vien_id)
                            VALUES (?,?,?,?,?)""", (r[1].strip().lower(), default_hash, 'giang_vien', r[2], r[0]))
        n += cur.rowcount
    for r in db.execute("""SELECT id, ma_sv, ho_ten FROM sinh_vien
                           WHERE id NOT IN (SELECT sinh_vien_id FROM users WHERE sinh_vien_id IS NOT NULL)""").fetchall():
        cur = db.execute("""INSERT OR IGNORE INTO users (username, password_hash, role, ho_ten, sinh_vien_id)
                            VALUES (?,?,?,?,?)""", (r[1].strip().lower(), default_hash, 'sinh_vien', r[2], r[0]))
        n += cur.rowcount
    db.commit()
    return n


def seed_users():
    db = sqlite3.connect(DATABASE)
    n = sync_users(db)
    db.close()
    if n:
        print(f"Đã tạo {n} tài khoản (admin / {ADMIN_DEFAULT_PW}; giảng viên, sinh viên / {DEFAULT_PW}).")


def current_user():
    if 'cu' in g:
        return g.cu
    u = None
    uid = session.get('uid')
    if uid:
        row = query("""SELECT u.id, u.username, u.role,
                              COALESCE(sv.ho_ten, gv.ten_gv, u.ho_ten) AS ho_ten,
                              u.giang_vien_id,
                              COALESCE(sv.lop_hoc_id, u.lop_hoc_id) AS lop_hoc_id
                       FROM users u
                       LEFT JOIN sinh_vien sv ON sv.id = u.sinh_vien_id
                       LEFT JOIN giang_vien gv ON gv.id = u.giang_vien_id
                       WHERE u.id = ?""", (uid,), one=True)
        u = dict(row) if row else None
        if not u:
            session.pop('uid', None)
    g.cu = u
    return u


def is_admin_user():
    u = current_user()
    return bool(u and u['role'] == 'admin')


def visible_slots(slots, u):
    """Giảng viên chỉ thấy tiết của mình, sinh viên chỉ thấy tiết của lớp mình."""
    if u and u['role'] == 'giang_vien':
        return [s for s in slots if s['gv_id'] == u['giang_vien_id']]
    if u and u['role'] == 'sinh_vien':
        return [s for s in slots if s['lop_id'] == u['lop_hoc_id']]
    return slots


def scope_view(u, xem, sel):
    """Ép giảng viên / sinh viên chỉ xem đúng lịch của mình."""
    if u and u['role'] == 'giang_vien':
        return 'gv', u['giang_vien_id'] or -1
    if u and u['role'] == 'sinh_vien':
        return 'lop', u['lop_hoc_id'] or -1
    return xem, sel


def safe_next(url):
    if url and url.startswith('/') and not url.startswith('//') and '\\' not in url:
        return url
    return url_for('index')


@app.before_request
def guard():
    ep = request.endpoint
    if ep is None or ep == 'static':
        return None
    # 1) Chống CSRF: mọi yêu cầu thay đổi dữ liệu phải kèm token đúng
    if request.method in UNSAFE_METHODS:
        sent = (request.form.get('csrf_token') or request.headers.get('X-CSRF-Token') or '').encode()
        good = session.get('_csrf', '').encode()
        if not good or not hmac.compare_digest(sent, good):
            flash('Phiên làm việc đã hết hạn hoặc yêu cầu không hợp lệ. Vui lòng thử lại.', 'danger')
            return redirect(url_for('index'))
    if ep in PUBLIC_ENDPOINTS:
        return None
    # 2) Phải đăng nhập
    u = current_user()
    if not u:
        nxt = request.full_path.rstrip('?') if request.method == 'GET' else ''
        return redirect(url_for('login', next=nxt))
    # 3) Phân quyền
    if ep in ADMIN_ONLY and u['role'] != 'admin':
        if ep != 'index':
            flash('Bạn không có quyền vào trang này.', 'danger')
        return redirect(url_for('thoi_khoa_bieu'))
    return None


@app.route('/dang-nhap', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('index'))
    nxt = request.values.get('next', '')
    if request.method == 'POST':
        username = request.form.get('username', '').strip().lower()
        pw = request.form.get('password', '')
        ip = client_ip()
        wait = max(_wait_seconds(('u', username), FAIL_LIMIT_USER),
                   _wait_seconds(('ip', ip), FAIL_LIMIT_IP))
        if wait:
            log_action('Đăng nhập bị khóa', f'{username} (còn {wait} giây)', username=username)
            flash(f'Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau {-(-wait // 60)} phút.', 'danger')
            return render_template('login.html', next=nxt), 429
        row = query("SELECT id, password_hash FROM users WHERE username=?", (username,), one=True)
        if row and check_password_hash(row['password_hash'], pw):
            _clear_fails(('u', username))
            session.clear()
            session['uid'] = row['id']
            log_action('Đăng nhập', '', username=username)
            return redirect(safe_next(nxt))
        _add_fail(('u', username))
        _add_fail(('ip', ip))
        log_action('Đăng nhập thất bại', username, username=username)
        flash('Sai tên đăng nhập hoặc mật khẩu.', 'danger')
    return render_template('login.html', next=nxt)


@app.route('/dang-xuat', methods=['POST'])
def logout():
    log_action('Đăng xuất')
    session.clear()
    return redirect(url_for('login'))


@app.route('/doi-mat-khau', methods=['GET', 'POST'])
def doi_mat_khau():
    u = current_user()
    errors = []
    if request.method == 'POST':
        cu = request.form.get('mat_khau_cu', '')
        moi = request.form.get('mat_khau_moi', '')
        lai = request.form.get('nhap_lai', '')
        row = query("SELECT password_hash FROM users WHERE id=?", (u['id'],), one=True)
        if not row or not check_password_hash(row['password_hash'], cu):
            errors.append('Mật khẩu hiện tại không đúng.')
        if len(moi) < MIN_PW:
            errors.append(f'Mật khẩu mới phải có ít nhất {MIN_PW} ký tự.')
        if moi != lai:
            errors.append('Hai lần nhập mật khẩu mới không khớp.')
        if not errors:
            execute("UPDATE users SET password_hash=? WHERE id=?",
                    (generate_password_hash(moi, method=PW_METHOD), u['id']))
            log_action('Đổi mật khẩu')
            flash('Đã đổi mật khẩu.', 'success')
            return redirect(url_for('thoi_khoa_bieu'))
    return render_template('doi_mat_khau.html', errors=errors)


@app.route('/tai-khoan')
def tai_khoan():
    rows = query("""SELECT u.id, u.username, u.role,
                           COALESCE(sv.ho_ten, gv.ten_gv, u.ho_ten) AS ho_ten, l.ten_lop
                    FROM users u
                    LEFT JOIN sinh_vien sv ON sv.id = u.sinh_vien_id
                    LEFT JOIN giang_vien gv ON gv.id = u.giang_vien_id
                    LEFT JOIN lop_hoc l ON l.id = COALESCE(sv.lop_hoc_id, u.lop_hoc_id)
                    ORDER BY CASE u.role WHEN 'admin' THEN 0 WHEN 'giang_vien' THEN 1 ELSE 2 END,
                             l.ten_lop, u.username""")
    return render_template('tai_khoan.html', rows=rows)


@app.route('/tai-khoan/tao-thieu', methods=['POST'])
def tai_khoan_tao_thieu():
    n = sync_users(get_db())
    if n:
        log_action('Tạo tài khoản', f'{n} tài khoản còn thiếu')
    flash(f'Đã tạo {n} tài khoản mới (mật khẩu mặc định {DEFAULT_PW}).' if n
          else 'Mọi giảng viên và sinh viên đều đã có tài khoản.', 'success' if n else 'warning')
    return redirect(url_for('tai_khoan'))


@app.route('/tai-khoan/<int:id>/dat-lai', methods=['POST'])
def tai_khoan_reset(id):
    row = query("SELECT username, role FROM users WHERE id=?", (id,), one=True)
    if not row:
        abort(404)
    if row['role'] == 'admin':
        flash('Tài khoản quản trị tự đổi mật khẩu ở mục "Đổi mật khẩu".', 'warning')
    else:
        execute("UPDATE users SET password_hash=? WHERE id=?",
                (generate_password_hash(DEFAULT_PW, method=PW_METHOD), id))
        _clear_fails(('u', row['username']))
        log_action('Đặt lại mật khẩu', row['username'])
        flash(f'Đã đặt lại mật khẩu của {row["username"]} về {DEFAULT_PW}.', 'success')
    return redirect(url_for('tai_khoan'))


@app.route('/tai-khoan/<int:id>/xoa', methods=['POST'])
def tai_khoan_xoa(id):
    row = query("SELECT username, role FROM users WHERE id=?", (id,), one=True)
    if not row:
        abort(404)
    if row['role'] == 'admin':
        flash('Không thể xóa tài khoản quản trị.', 'danger')
    else:
        execute("DELETE FROM users WHERE id=?", (id,))
        log_action('Xóa tài khoản', row['username'])
        flash(f'Đã xóa tài khoản {row["username"]}.', 'warning')
    return redirect(url_for('tai_khoan'))


@app.route('/nhat-ky')
def nhat_ky():
    q = request.args.get('q', '').strip()
    sql, args = "SELECT * FROM nhat_ky", []
    if q:
        sql += " WHERE username LIKE ? OR hanh_dong LIKE ? OR chi_tiet LIKE ?"
        args = [f'%{q}%'] * 3
    rows = query(sql + " ORDER BY id DESC LIMIT 300", args)
    return render_template('nhat_ky.html', rows=rows, q=q)


@app.route('/tkb/sao-chep', methods=['POST'])
def sao_chep_tkb():
    nguon = request.form.get('nguon', '').strip()
    dich = request.form.get('dich', '').strip()
    back = nguon or DEFAULT_HK
    if not nguon or not dich or len(dich) > 30:
        flash('Vui lòng nhập đủ học kỳ nguồn và học kỳ đích.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=back))
    if nguon == dich:
        flash('Học kỳ nguồn và học kỳ đích phải khác nhau.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=back))
    pcs = query("SELECT id, giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan FROM phan_cong WHERE hoc_ky=?", (nguon,))
    if not pcs:
        flash(f'Học kỳ {nguon} chưa có phân công để sao chép.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=back))
    rows = query("""SELECT phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet
                    FROM thoi_khoa_bieu WHERE hoc_ky=?""", (nguon,))
    db = get_db()
    # Xóa phân công và thời khóa biểu cũ của học kỳ đích, rồi nhân bản từ học kỳ nguồn
    db.execute("DELETE FROM thoi_khoa_bieu WHERE hoc_ky=?", (dich,))
    db.execute("DELETE FROM thoi_khoa_bieu WHERE phan_cong_id IN (SELECT id FROM phan_cong WHERE hoc_ky=?)", (dich,))
    db.execute("DELETE FROM xep_bao_cao WHERE hoc_ky=?", (dich,))
    db.execute("DELETE FROM phan_cong WHERE hoc_ky=?", (dich,))
    anh_xa = {}
    for p in pcs:
        anh_xa[p['id']] = db.execute(
            "INSERT INTO phan_cong (giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan, hoc_ky) VALUES (?,?,?,?,?)",
            (p['giang_vien_id'], p['mon_hoc_id'], p['lop_hoc_id'], p['so_tiet_tuan'], dich)).lastrowid
    db.executemany("""INSERT INTO thoi_khoa_bieu (phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet, hoc_ky)
                      VALUES (?,?,?,?,?,?)""",
                   [(anh_xa[r['phan_cong_id']], r['phong_hoc_id'], r['thu'], r['tiet_bat_dau'], r['so_tiet'], dich)
                    for r in rows if r['phan_cong_id'] in anh_xa])
    db.commit()
    log_action('Sao chép TKB', f'{nguon} → {dich}: {len(pcs)} phân công, {len(rows)} buổi học')
    flash(f'Đã sao chép {len(pcs)} phân công và {len(rows)} buổi học từ {nguon} sang {dich}.', 'success')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=dich))

# ===================== TIỆN ÍCH =====================

def current_hk():
    """Học kỳ đang xem, dùng chung cho mọi trang. Chọn ở trang Tổng quan (hk + nam) hoặc ?hoc_ky=...,
    được nhớ trong phiên đăng nhập nên Thời khóa biểu và Phân công tự đổi theo."""
    hk, nam = request.values.get('hk', '').strip(), request.values.get('nam', '').strip()
    if re.fullmatch(r'HK[1-3]', hk) and re.fullmatch(r'\d{4}', nam):
        v = f'{hk}-{nam}'
    else:
        v = (request.values.get('hoc_ky') or session.get('hoc_ky') or DEFAULT_HK).strip()[:30] or DEFAULT_HK
    session['hoc_ky'] = v
    return v


def norm(s):
    """Bỏ dấu + hạ chữ thường để tìm kiếm tiếng Việt."""
    s = str(s or '').lower().replace('đ', 'd')
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

@app.template_filter('loai')
def loai_filter(v):
    return LOAI_PHONG.get(v, v or '')

@app.context_processor
def inject_globals():
    n_conf = 0
    if is_admin_user():
        try:
            n_conf = len(find_conflicts(current_hk()))
        except Exception:
            n_conf = 0
    return dict(me=current_user(), is_admin=is_admin_user(), ROLE_NAME=ROLE_NAME,
                NAV_ENTITIES=ENTITIES, THU_LIST=THU_LIST, THU_NAME=THU_NAME,
                TIET_GIO=TIET_GIO, SO_TIET_NGAY=SO_TIET_NGAY, DEFAULT_HK=DEFAULT_HK, CUR_HK=current_hk(),
                LOAI_PHONG=LOAI_PHONG, nav_conflicts=n_conf)

def all_hoc_ky():
    rows = query("SELECT hoc_ky FROM thoi_khoa_bieu UNION SELECT hoc_ky FROM phan_cong")
    return sorted({DEFAULT_HK} | {r['hoc_ky'] for r in rows})

SLOT_SQL = """
    SELECT tkb.id, tkb.thu, tkb.tiet_bat_dau, tkb.so_tiet, tkb.phan_cong_id, tkb.phong_hoc_id,
           m.id AS mon_id, m.ten_mon, m.ma_mon,
           gv.id AS gv_id, gv.ten_gv,
           l.id AS lop_id, l.ten_lop, l.ma_lop, l.si_so,
           ph.ma_phong, ph.suc_chua, ph.loai_phong AS phong_loai, m.loai_phong AS mon_loai
    FROM thoi_khoa_bieu tkb
    JOIN phan_cong pc ON tkb.phan_cong_id = pc.id
    JOIN mon_hoc m ON pc.mon_hoc_id = m.id
    JOIN giang_vien gv ON pc.giang_vien_id = gv.id
    JOIN lop_hoc l ON pc.lop_hoc_id = l.id
    JOIN phong_hoc ph ON tkb.phong_hoc_id = ph.id
    WHERE tkb.hoc_ky = ?
    ORDER BY tkb.thu, tkb.tiet_bat_dau
"""

def get_slots(hoc_ky):
    return [dict(r) for r in query(SLOT_SQL, (hoc_ky,))]

def overlap(s1, n1, s2, n2):
    return s1 <= s2 + n2 - 1 and s2 <= s1 + n1 - 1

def phong_hop_loai(mon_loai, phong_loai):
    """Phòng thường và hội trường dùng thay nhau được; phòng máy / thực hành phải đúng loại."""
    nhom = ('Thuong', 'Hoi truong')
    return mon_loai == phong_loai or (mon_loai in nhom and phong_loai in nhom)


def find_conflicts(hoc_ky):
    """Tìm các xung đột trong 1 học kỳ: trùng giảng viên / lớp / phòng, phòng nhỏ hơn sĩ số,
    sai loại phòng, tiết vắt qua cả sáng và chiều. Xếp tay được phép lưu, nhưng mọi xung đột đều báo đỏ ở đây."""
    slots = get_slots(hoc_ky)
    out = []
    for i in range(len(slots)):
        for j in range(i + 1, len(slots)):
            a, b = slots[i], slots[j]
            if a['thu'] != b['thu'] or not overlap(a['tiet_bat_dau'], a['so_tiet'], b['tiet_bat_dau'], b['so_tiet']):
                continue
            for kind, key, label in (('Giảng viên', 'gv_id', 'ten_gv'),
                                     ('Lớp', 'lop_id', 'ten_lop'),
                                     ('Phòng', 'phong_hoc_id', 'ma_phong')):
                if a[key] == b[key]:
                    out.append({'loai': kind, 'ten': a[label], 'thu': a['thu'], 'a': a, 'b': b})
    for s_ in slots:
        end = s_['tiet_bat_dau'] + s_['so_tiet'] - 1
        if (s_['suc_chua'] or 0) < (s_['si_so'] or 0):
            out.append({'loai': 'Quá sĩ số', 'ten': s_['ten_lop'], 'thu': s_['thu'], 'a': s_, 'b': None,
                        'chi_tiet': f"phòng {s_['ma_phong']} chứa {s_['suc_chua']} người, lớp có {s_['si_so']} sinh viên"})
        if not phong_hop_loai(s_['mon_loai'], s_['phong_loai']):
            out.append({'loai': 'Sai loại phòng', 'ten': s_['ma_phong'], 'thu': s_['thu'], 'a': s_, 'b': None,
                        'chi_tiet': f"môn cần {LOAI_PHONG.get(s_['mon_loai'], '')}, phòng {s_['ma_phong']} là {LOAI_PHONG.get(s_['phong_loai'], '')}"})
        if s_['tiet_bat_dau'] <= 6 < end:
            out.append({'loai': 'Vắt qua sáng và chiều', 'ten': s_['ten_mon'], 'thu': s_['thu'], 'a': s_, 'b': None,
                        'chi_tiet': f"tiết {s_['tiet_bat_dau']}–{end} kéo dài qua cả buổi sáng và buổi chiều"})
    return out

def check_slot(hoc_ky, pc_id, phong_id, thu, start, n, exclude=None):
    """Kiểm tra 1 tiết học thủ công. Trả về (lỗi chặn lưu, cảnh báo xung đột).
    Chỉ chặn khi dữ liệu không hợp lệ; trùng lịch, quá sĩ số... vẫn lưu được và báo đỏ ở mục Xung đột."""
    errors, warns = [], []
    pc = query("""SELECT pc.giang_vien_id, pc.lop_hoc_id, pc.hoc_ky, l.si_so, m.loai_phong
                  FROM phan_cong pc JOIN lop_hoc l ON pc.lop_hoc_id = l.id
                  JOIN mon_hoc m ON pc.mon_hoc_id = m.id WHERE pc.id = ?""", (pc_id,), one=True)
    room = query("SELECT * FROM phong_hoc WHERE id = ?", (phong_id,), one=True)
    if not pc or not room:
        return ['Phân công hoặc phòng học không tồn tại.'], []
    end = start + n - 1
    if pc['hoc_ky'] != hoc_ky:
        errors.append(f"Phân công này thuộc học kỳ {pc['hoc_ky']}, không phải {hoc_ky}.")
    if start < 1 or n < 1 or end > SO_TIET_NGAY:
        errors.append(f'Tiết học phải nằm trong khoảng tiết 1 – {SO_TIET_NGAY}.')
    for s in get_slots(hoc_ky):
        if s['id'] == exclude or s['thu'] != thu:
            continue
        if not overlap(start, n, s['tiet_bat_dau'], s['so_tiet']):
            continue
        t = f"tiết {s['tiet_bat_dau']}–{s['tiet_bat_dau'] + s['so_tiet'] - 1}"
        if s['gv_id'] == pc['giang_vien_id']:
            warns.append(f"Xung đột: giảng viên {s['ten_gv']} đã dạy lớp {s['ten_lop']} ({t}).")
        if s['lop_id'] == pc['lop_hoc_id']:
            warns.append(f"Xung đột: lớp {s['ten_lop']} đã học môn {s['ten_mon']} ({t}).")
        if s['phong_hoc_id'] == phong_id:
            warns.append(f"Xung đột: phòng {s['ma_phong']} đã có lớp {s['ten_lop']} ({t}).")
    if room['suc_chua'] < pc['si_so']:
        warns.append(f"Xung đột: phòng {room['ma_phong']} chứa {room['suc_chua']} người, nhỏ hơn sĩ số {pc['si_so']}.")
    if not phong_hop_loai(pc['loai_phong'], room['loai_phong']):
        warns.append(f"Xung đột: môn này cần phòng {LOAI_PHONG.get(pc['loai_phong'], '')}, nhưng {room['ma_phong']} là phòng {LOAI_PHONG.get(room['loai_phong'], '')}.")
    if start <= 6 < end:
        warns.append('Xung đột: tiết học kéo dài qua cả buổi sáng và buổi chiều.')
    return errors, warns

# ===================== TỔNG QUAN =====================

HK_LIST = [('HK1', 'Học kỳ 1'), ('HK2', 'Học kỳ 2'), ('HK3', 'Học kỳ hè')]
HK_RE = re.compile(r'HK(\d)-(\d{4})')


def hoc_ky_options(hoc_ky):
    """Dữ liệu cho bộ chọn năm học / học kỳ ở trang Tổng quan (nhiều năm).
    Mã học kỳ có dạng HK1-2024 (học kỳ 1 của năm học 2024 - 2025)."""
    m = HK_RE.fullmatch(hoc_ky)
    cur_hk, cur_nam = (f'HK{m.group(1)}', int(m.group(2))) if m else (None, None)
    co_du_lieu = {r['hoc_ky']: r['n'] for r in query(
        "SELECT hoc_ky, COUNT(*) AS n FROM thoi_khoa_bieu GROUP BY hoc_ky")}
    nam_default = int(HK_RE.fullmatch(DEFAULT_HK).group(2))
    nam_nay = datetime.now().year
    nams = set(range(min(nam_default, nam_nay) - 2, max(nam_default, nam_nay) + 4))
    co_pc = {r['hoc_ky'] for r in query("SELECT DISTINCT hoc_ky FROM phan_cong")}
    nams |= {int(HK_RE.fullmatch(k).group(2)) for k in set(co_du_lieu) | co_pc if HK_RE.fullmatch(k)}
    if cur_nam:
        nams.add(cur_nam)
    ds = sorted(set(co_du_lieu) | co_pc | {DEFAULT_HK, hoc_ky},
                key=lambda k: ((int(HK_RE.fullmatch(k).group(2)), HK_RE.fullmatch(k).group(1)) if HK_RE.fullmatch(k) else (0, k)),
                reverse=True)
    return {
        'nam_hoc_list': [(n, f'{n} – {n + 1}') for n in sorted(nams)],
        'hk_list': HK_LIST,
        'cur_hk': cur_hk, 'cur_nam': cur_nam,
        'hoc_ky_da_co': [(k, co_du_lieu.get(k, 0)) for k in ds],
    }


@app.route('/')
def index():
    hoc_ky = current_hk()
    stats = [
        ('Giảng viên', 'giang_vien', 'bi-person-badge', 'giang-vien'),
        ('Phòng học', 'phong_hoc', 'bi-door-open', 'phong-hoc'),
        ('Môn học', 'mon_hoc', 'bi-journal-bookmark', 'mon-hoc'),
        ('Lớp học', 'lop_hoc', 'bi-people', 'lop-hoc'),
        ('Phân công', 'phan_cong', 'bi-diagram-3', 'phan-cong'),
    ]
    stat_cards = [(label,
                   query(f"SELECT COUNT(*) AS c FROM {t}" + (" WHERE hoc_ky=?" if t == 'phan_cong' else ""),
                         (hoc_ky,) if t == 'phan_cong' else (), one=True)['c'],
                   icon, slug)
                  for label, t, icon, slug in stats]
    n_tkb = query("SELECT COUNT(*) AS c FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,), one=True)['c']

    load = query("""SELECT gv.ten_gv, COALESCE(SUM(pc.so_tiet_tuan), 0) AS tong
                    FROM giang_vien gv LEFT JOIN phan_cong pc ON pc.giang_vien_id = gv.id AND pc.hoc_ky = ?
                    GROUP BY gv.id ORDER BY tong DESC, gv.ten_gv""", (hoc_ky,))
    max_load = max([r['tong'] for r in load] + [1])

    cap = len(THU_LIST) * SO_TIET_NGAY
    rooms = query("""SELECT ph.ma_phong, COALESCE(SUM(t.so_tiet), 0) AS used
                     FROM phong_hoc ph LEFT JOIN thoi_khoa_bieu t
                          ON t.phong_hoc_id = ph.id AND t.hoc_ky = ?
                     GROUP BY ph.id ORDER BY used DESC, ph.ma_phong""", (hoc_ky,))
    rooms = [{'ma': r['ma_phong'], 'used': r['used'], 'pct': min(100, round(r['used'] * 100 / cap))} for r in rooms]

    unscheduled = query("""
        SELECT pc.id, gv.ten_gv, m.ten_mon, l.ten_lop, pc.so_tiet_tuan,
               COALESCE((SELECT SUM(t.so_tiet) FROM thoi_khoa_bieu t
                          WHERE t.phan_cong_id = pc.id AND t.hoc_ky = pc.hoc_ky), 0) AS da_xep
        FROM phan_cong pc
        JOIN giang_vien gv ON pc.giang_vien_id = gv.id
        JOIN mon_hoc m ON pc.mon_hoc_id = m.id
        JOIN lop_hoc l ON pc.lop_hoc_id = l.id
        WHERE pc.hoc_ky = ? AND da_xep < pc.so_tiet_tuan
        ORDER BY l.ten_lop""", (hoc_ky,))

    reasons = {r['phan_cong_id']: r['chi_tiet'] for r in query(
        "SELECT phan_cong_id, chi_tiet FROM xep_bao_cao WHERE hoc_ky=? AND loai='thieu'", (hoc_ky,))}
    unscheduled = [dict(r, ly_do=reasons.get(r['id'])) for r in unscheduled]
    ghi_chu = query("""
        SELECT b.loai, b.chi_tiet, gv.ten_gv, m.ten_mon, l.ten_lop
        FROM xep_bao_cao b
        JOIN phan_cong pc ON b.phan_cong_id = pc.id
        JOIN giang_vien gv ON pc.giang_vien_id = gv.id
        JOIN mon_hoc m ON pc.mon_hoc_id = m.id
        JOIN lop_hoc l ON pc.lop_hoc_id = l.id
        WHERE b.hoc_ky = ? AND b.loai != 'thieu'
        ORDER BY l.ten_lop, m.ten_mon""", (hoc_ky,))

    return render_template('index.html', stat_cards=stat_cards, n_tkb=n_tkb, hoc_ky=hoc_ky,
                           load=load, max_load=max_load, rooms=rooms, ghi_chu=ghi_chu,
                           unscheduled=unscheduled, conflicts=find_conflicts(hoc_ky),
                           **hoc_ky_options(hoc_ky))

# ===================== CRUD DÙNG CHUNG =====================

def get_ent(slug):
    ent = ENTITIES.get(slug)
    if not ent:
        abort(404)
    return ent

def resolve_fields(ent):
    fields = []
    for f in ent['fields']:
        f = dict(f)
        if 'opts_sql' in f:
            f['opts'] = [(str(r[0]), r[1]) for r in query(f['opts_sql'])]
        fields.append(f)
    return fields

@app.route('/danh-muc/<slug>')
def crud_list(slug):
    ent = get_ent(slug)
    sql = ent.get('list_sql') or f"SELECT * FROM {ent['table']} ORDER BY {ent['order']}"
    hk = current_hk()
    rows = query(sql, (hk,) if slug == 'phan-cong' else ())
    if slug == 'phan-cong':
        ent = dict(ent, title=f"{ent['title']} · {hk}")
    q = request.args.get('q', '').strip()
    if q:
        nq = norm(q)
        rows = [r for r in rows if any(nq in norm(r[c[0]]) for c in ent['cols'])]
    return render_template('list.html', slug=slug, ent=ent, rows=rows, q=q, hoc_ky=hk)

@app.route('/danh-muc/<slug>/them', methods=['GET', 'POST'], defaults={'id': None})
@app.route('/danh-muc/<slug>/sua/<int:id>', methods=['GET', 'POST'])
def crud_form(slug, id):
    ent = get_ent(slug)
    fields = resolve_fields(ent)
    errors = []
    if request.method == 'POST':
        vals = {f['name']: request.form.get(f['name'], '').strip() for f in fields}
        for f in fields:
            v = vals[f['name']]
            if f.get('required') and not v:
                errors.append(f"Vui lòng nhập {f['label'].lower()}.")
            elif f.get('type') == 'number' and v:
                try:
                    n = int(v)
                    if n < f.get('min', 0) or ('max' in f and n > f['max']):
                        raise ValueError
                except ValueError:
                    errors.append(f"{f['label']} không hợp lệ.")
        if not errors:
            cols = [f['name'] for f in fields]
            try:
                if id is None:
                    ins_cols, ins_vals = list(cols), [vals[c] for c in cols]
                    if slug == 'phan-cong':          # phân công mới thuộc học kỳ đang xem
                        ins_cols.append('hoc_ky')
                        ins_vals.append(current_hk())
                    execute(f"INSERT INTO {ent['table']} ({','.join(ins_cols)}) VALUES ({','.join('?' * len(ins_cols))})",
                            ins_vals)
                    log_action('Thêm ' + ent['singular'], summarize(vals))
                    flash(f"Đã thêm {ent['singular']}.", 'success')
                    if slug in ('giang-vien', 'sinh-vien'):
                        sync_users(get_db())
                        flash(f"Đã tạo tài khoản đăng nhập '{vals[cols[0]].strip().lower()}' (mật khẩu {DEFAULT_PW}).", 'success')
                else:
                    execute(f"UPDATE {ent['table']} SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                            [vals[c] for c in cols] + [id])
                    log_action('Sửa ' + ent['singular'], f'#{id}: ' + summarize(vals))
                    flash(f"Đã cập nhật {ent['singular']}.", 'success')
                return redirect(url_for('crud_list', slug=slug))
            except sqlite3.IntegrityError:
                errors.append('Mã này đã tồn tại. Hãy dùng mã khác.')
    elif id is not None:
        row = query(f"SELECT * FROM {ent['table']} WHERE id=?", (id,), one=True)
        if not row:
            abort(404)
        vals = dict(row)
    else:
        vals = {f['name']: f.get('default', '') for f in fields}
    if slug == 'phan-cong':
        ent = dict(ent, title=f"{ent['title']} · {current_hk()}")
    return render_template('form.html', slug=slug, ent=ent, fields=fields, vals=vals,
                           errors=errors, editing=id is not None)

@app.route('/danh-muc/<slug>/xoa/<int:id>', methods=['POST'])
def crud_delete(slug, id):
    ent = get_ent(slug)
    row = query(f"SELECT * FROM {ent['table']} WHERE id=?", (id,), one=True)
    detail = ' | '.join(str(row[k]) for k in row.keys() if k != 'id')[:200] if row else f'#{id}'
    try:
        if slug == 'phan-cong':
            execute("DELETE FROM thoi_khoa_bieu WHERE phan_cong_id=?", (id,))
        execute(f"DELETE FROM {ent['table']} WHERE id=?", (id,))
        log_action('Xóa ' + ent['singular'], detail)
        flash(f"Đã xóa {ent['singular']}.", 'warning')
    except sqlite3.IntegrityError:
        flash(f"Không thể xóa: {ent['singular']} này đang được dùng ở nơi khác (phân công, sinh viên...). Hãy xóa các mục liên quan trước.", 'danger')
    return redirect(url_for('crud_list', slug=slug))

# ===================== THỜI KHÓA BIỂU =====================

@app.route('/thoi-khoa-bieu')
def thoi_khoa_bieu():
    hoc_ky = current_hk()
    xem = request.args.get('xem', 'lop')
    if xem not in ('lop', 'gv', 'phong'):
        xem = 'lop'
    sel = request.args.get('doi_tuong', type=int)
    u = current_user()
    xem, sel = scope_view(u, xem, sel)

    cfg = {
        'lop': ("SELECT id, ten_lop AS name FROM lop_hoc ORDER BY ten_lop", 'lop_id', 'Lớp'),
        'gv': ("SELECT id, ten_gv AS name FROM giang_vien ORDER BY ten_gv", 'gv_id', 'Giảng viên'),
        'phong': ("SELECT id, ma_phong AS name FROM phong_hoc ORDER BY ma_phong", 'phong_hoc_id', 'Phòng'),
    }
    ent_sql, key, xem_label = cfg[xem]
    ents = [dict(r) for r in query(ent_sql)]
    if u['role'] != 'admin':
        ents = [e for e in ents if e['id'] == sel]
    slots = visible_slots(get_slots(hoc_ky), u)

    grids = []
    for e in ents:
        if sel and e['id'] != sel:
            continue
        mine = [s for s in slots if s[key] == e['id']]
        if not mine and not sel:
            continue
        cells = {t: [None] * len(THU_LIST) for t in range(1, SO_TIET_NGAY + 1)}
        for s in mine:
            col = s['thu'] - 2
            t0 = s['tiet_bat_dau']
            if not (0 <= col < len(THU_LIST)) or not (1 <= t0 <= SO_TIET_NGAY) or cells[t0][col] is not None:
                continue
            span = min(s['so_tiet'], SO_TIET_NGAY + 1 - t0)
            s['rowspan'] = span
            s['color'] = s['mon_id'] % 8
            cells[t0][col] = s
            for t in range(t0 + 1, t0 + span):
                if cells[t][col] is None:
                    cells[t][col] = 'skip'
        grids.append({'id': e['id'], 'name': e['name'], 'cells': cells,
                      'tong': sum(s['so_tiet'] for s in mine)})

    return render_template('tkb.html', grids=grids, ents=ents, xem=xem, xem_label=xem_label,
                           sel=sel, hoc_ky=hoc_ky, hoc_ky_list=all_hoc_ky(),
                           tong_tiet=len(slots),
                           n_conflicts=len(find_conflicts(hoc_ky)) if u['role'] == 'admin' else 0)

@app.route('/xep-tkb', methods=['POST'])
def xep_tkb():
    hoc_ky = current_hk()
    phan_congs = query("""
        SELECT pc.id, pc.giang_vien_id, pc.mon_hoc_id, pc.lop_hoc_id, pc.so_tiet_tuan,
               l.si_so, m.loai_phong as mon_loai_phong
        FROM phan_cong pc
        JOIN lop_hoc l ON pc.lop_hoc_id = l.id
        JOIN mon_hoc m ON pc.mon_hoc_id = m.id
        WHERE pc.hoc_ky = ?
    """, (hoc_ky,))
    phong_hocs = query("SELECT * FROM phong_hoc")

    if not phan_congs:
        flash(f'Học kỳ {hoc_ky} chưa có phân công nào. Hãy thêm phân công (mục Phân công) trước khi xếp thời khóa biểu.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))
    if not phong_hocs:
        flash('Chưa có phòng học nào. Hãy thêm phòng học trước.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

    max_gv = request.form.get('max_tiet_gv', type=int)
    if not max_gv or not 1 <= max_gv <= SO_TIET_NGAY:
        max_gv = MAX_TIET_NGAY_GV
    ket = generate_timetable([dict(r) for r in phan_congs], [dict(r) for r in phong_hocs],
                             max_tiet_ngay=max_gv)
    results = ket['ket_qua']

    execute("DELETE FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,))
    db = get_db()
    for r in results:
        db.execute("INSERT INTO thoi_khoa_bieu (phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet, hoc_ky) "
                   "VALUES (?,?,?,?,?,?)",
                   (r['phan_cong_id'], r['phong_hoc_id'], r['thu'], r['tiet_bat_dau'], r['so_tiet'], hoc_ky))
    # Lưu báo cáo lần xếp này (nguyên nhân thiếu tiết, lưu ý về phòng) để hiển thị ở Tổng quan
    db.execute("DELETE FROM xep_bao_cao WHERE hoc_ky=?", (hoc_ky,))
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for t in ket['thieu']:
        db.execute("INSERT INTO xep_bao_cao (hoc_ky, loai, phan_cong_id, chi_tiet, thoi_gian) VALUES (?,?,?,?,?)",
                   (hoc_ky, 'thieu', t['phan_cong_id'], f"Thiếu {t['so_tiet_thieu']} tiết. {t['giai_thich']}", now))
    for c in ket['canh_bao']:
        db.execute("INSERT INTO xep_bao_cao (hoc_ky, loai, phan_cong_id, chi_tiet, thoi_gian) VALUES (?,?,?,?,?)",
                   (hoc_ky, c['loai'], c['phan_cong_id'], c['chi_tiet'], now))
    db.commit()

    placed = {}
    for r in results:
        placed[r['phan_cong_id']] = placed.get(r['phan_cong_id'], 0) + r['so_tiet']
    thieu = [p for p in phan_congs if placed.get(p['id'], 0) < p['so_tiet_tuan']]
    log_action('Xếp tự động', f'{hoc_ky}: {len(results)} buổi học, {len(thieu)} phân công chưa đủ tiết, tối đa {max_gv} tiết/ngày/giảng viên, {len(ket["canh_bao"])} lưu ý')
    flash(f'Đã xếp xong {len(results)} buổi học cho {hoc_ky} (mỗi giảng viên tối đa {max_gv} tiết/ngày).', 'success')
    if thieu:
        flash(f'Có {len(thieu)} phân công chưa xếp đủ tiết. Xem nguyên nhân và gợi ý ở mục "Tổng quan", '
              f'hoặc thêm tiết thủ công.', 'warning')
    n_cb = len(ket['canh_bao'])
    if n_cb:
        flash(f'Có {n_cb} lưu ý về phòng học và cách chia buổi (xem mục "Tổng quan").', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

@app.route('/tkb/them', methods=['GET', 'POST'], defaults={'id': None})
@app.route('/tkb/sua/<int:id>', methods=['GET', 'POST'])
def tkb_form(id):
    errors, warns = [], []
    hk_form = current_hk()
    if id is not None and request.method == 'GET':
        r0 = query("SELECT hoc_ky FROM thoi_khoa_bieu WHERE id=?", (id,), one=True)
        if r0:
            hk_form = r0['hoc_ky']
    pcs = query("""SELECT pc.id, gv.ten_gv, m.ten_mon, l.ten_lop, pc.so_tiet_tuan
                   FROM phan_cong pc
                   JOIN giang_vien gv ON pc.giang_vien_id = gv.id
                   JOIN mon_hoc m ON pc.mon_hoc_id = m.id
                   JOIN lop_hoc l ON pc.lop_hoc_id = l.id
                   WHERE pc.hoc_ky = ?
                   ORDER BY l.ten_lop, m.ten_mon""", (hk_form,))
    rooms = query("SELECT * FROM phong_hoc ORDER BY ma_phong")

    if request.method == 'POST':
        try:
            vals = {'hoc_ky': current_hk(),
                    'phan_cong_id': int(request.form['phan_cong_id']),
                    'phong_hoc_id': int(request.form['phong_hoc_id']),
                    'thu': int(request.form['thu']),
                    'tiet_bat_dau': int(request.form['tiet_bat_dau']),
                    'so_tiet': int(request.form['so_tiet'])}
        except (KeyError, ValueError):
            vals = {'hoc_ky': DEFAULT_HK, 'thu': 2, 'tiet_bat_dau': 1, 'so_tiet': 3}
            errors.append('Vui lòng điền đầy đủ và đúng định dạng các trường.')
        if not errors:
            errors, warns = check_slot(vals['hoc_ky'], vals['phan_cong_id'], vals['phong_hoc_id'],
                                       vals['thu'], vals['tiet_bat_dau'], vals['so_tiet'], exclude=id)
        if not errors:
            if id is None:
                execute("INSERT INTO thoi_khoa_bieu (phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet, hoc_ky) "
                        "VALUES (?,?,?,?,?,?)",
                        (vals['phan_cong_id'], vals['phong_hoc_id'], vals['thu'],
                         vals['tiet_bat_dau'], vals['so_tiet'], vals['hoc_ky']))
                log_action('Thêm tiết', summarize(vals))
                flash('Đã thêm tiết học.', 'success')
            else:
                execute("UPDATE thoi_khoa_bieu SET phan_cong_id=?, phong_hoc_id=?, thu=?, tiet_bat_dau=?, so_tiet=?, hoc_ky=? WHERE id=?",
                        (vals['phan_cong_id'], vals['phong_hoc_id'], vals['thu'],
                         vals['tiet_bat_dau'], vals['so_tiet'], vals['hoc_ky'], id))
                log_action('Sửa tiết', f'#{id}: ' + summarize(vals))
                flash('Đã cập nhật tiết học.', 'success')
            for w in warns:
                flash(w, 'danger' if w.startswith('Xung đột') else 'warning')
            if any(w.startswith('Xung đột') for w in warns):
                flash('Tiết học đã được lưu nhưng đang có xung đột (báo đỏ). Hãy vào mục "Xung đột" để xem và đổi lại.', 'danger')
            return redirect(url_for('thoi_khoa_bieu', hoc_ky=vals['hoc_ky']))
    elif id is not None:
        row = query("SELECT * FROM thoi_khoa_bieu WHERE id=?", (id,), one=True)
        if not row:
            abort(404)
        vals = dict(row)
    else:
        vals = {'hoc_ky': current_hk(),
                'thu': request.args.get('thu', 2, type=int),
                'tiet_bat_dau': request.args.get('tiet', 1, type=int),
                'so_tiet': 3}
    return render_template('tkb_form.html', vals=vals, pcs=pcs, rooms=rooms,
                           errors=errors, editing=id is not None, hoc_ky_list=all_hoc_ky())

@app.route('/tkb/xoa/<int:id>', methods=['POST'])
def tkb_delete(id):
    row = query("SELECT hoc_ky FROM thoi_khoa_bieu WHERE id=?", (id,), one=True)
    execute("DELETE FROM thoi_khoa_bieu WHERE id=?", (id,))
    log_action('Xóa tiết', f'#{id}' + (f" ({row['hoc_ky']})" if row else ''))
    flash('Đã xóa tiết học.', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=row['hoc_ky'] if row else DEFAULT_HK))

@app.route('/tkb/xoa-het', methods=['POST'])
def tkb_delete_all():
    hoc_ky = current_hk()
    execute("DELETE FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,))
    execute("DELETE FROM xep_bao_cao WHERE hoc_ky=?", (hoc_ky,))
    log_action('Xóa toàn bộ TKB', hoc_ky)
    flash(f'Đã xóa toàn bộ thời khóa biểu {hoc_ky}.', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

@app.route('/xung-dot')
def xung_dot():
    hoc_ky = current_hk()
    return render_template('xung_dot.html', hoc_ky=hoc_ky, conflicts=find_conflicts(hoc_ky),
                           hoc_ky_list=all_hoc_ky())

# ===================== XUẤT DỮ LIỆU / API =====================

@app.route('/xuat-csv')
def xuat_csv():
    hoc_ky = current_hk()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['Thứ', 'Tiết bắt đầu', 'Giờ bắt đầu', 'Số tiết', 'Mã ngành', 'Môn học', 'Lớp', 'Giảng viên', 'Phòng'])
    for s in visible_slots(get_slots(hoc_ky), current_user()):
        w.writerow([THU_NAME.get(s['thu'], s['thu']), s['tiet_bat_dau'], TIET_GIO.get(s['tiet_bat_dau'], ''),
                    s['so_tiet'], s['ma_mon'], s['ten_mon'], s['ten_lop'], s['ten_gv'], s['ma_phong']])
    data = '\ufeff' + buf.getvalue()  # BOM để Excel hiển thị đúng tiếng Việt
    return Response(data, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename=tkb_{hoc_ky}.csv'})

@app.route('/xuat-excel')
def xuat_excel():
    """Xuất Excel: 1 sheet danh sách + mỗi lớp / giảng viên / phòng 1 sheet dạng lưới."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        flash('Chưa cài thư viện openpyxl. Mở terminal và chạy: pip install openpyxl', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=current_hk()))

    hoc_ky = current_hk()
    xem = request.args.get('xem', 'lop')
    if xem not in ('lop', 'gv', 'phong'):
        xem = 'lop'
    sel = request.args.get('doi_tuong', type=int)
    xem, sel = scope_view(current_user(), xem, sel)
    cfg = {
        'lop': ("SELECT id, ten_lop AS name FROM lop_hoc ORDER BY ten_lop", 'lop_id', 'Lớp'),
        'gv': ("SELECT id, ten_gv AS name FROM giang_vien ORDER BY ten_gv", 'gv_id', 'Giảng viên'),
        'phong': ("SELECT id, ma_phong AS name FROM phong_hoc ORDER BY ma_phong", 'phong_hoc_id', 'Phòng'),
    }
    ent_sql, key, xem_label = cfg[xem]
    slots = visible_slots(get_slots(hoc_ky), current_user())

    thin = Side(style='thin', color='B8C2CC')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill('solid', fgColor='0F766E')
    head_font = Font(bold=True, color='FFFFFF')
    pastel = ['DBEAFE', 'DCFCE7', 'FEF3C7', 'FCE7F3', 'E0E7FF', 'CCFBF1', 'FFEDD5', 'EDE9FE']
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)

    wb = Workbook()

    # ---- Sheet danh sách ----
    ws = wb.active
    ws.title = 'Danh sách'
    header = ['Thứ', 'Tiết bắt đầu', 'Giờ bắt đầu', 'Số tiết', 'Mã ngành', 'Môn học', 'Lớp', 'Giảng viên', 'Phòng']
    ws.append(header)
    for c in ws[1]:
        c.fill, c.font, c.alignment, c.border = head_fill, head_font, center, border
    for s in slots:
        ws.append([THU_NAME.get(s['thu'], s['thu']), s['tiet_bat_dau'], TIET_GIO.get(s['tiet_bat_dau'], ''),
                   s['so_tiet'], s['ma_mon'], s['ten_mon'], s['ten_lop'], s['ten_gv'], s['ma_phong']])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = border
    for i, w in enumerate([10, 13, 13, 9, 12, 28, 14, 22, 10], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'A2'

    # ---- Mỗi đối tượng 1 sheet lưới ----
    used_names = {'Danh sách'}
    for e in query(ent_sql):
        if sel and e['id'] != sel:
            continue
        mine = [s for s in slots if s[key] == e['id']]
        if not mine and not sel:
            continue
        base = re.sub(r'[\\/*?:\[\]]', '', f"{xem_label} {e['name']}")[:31]
        name, k = base, 2
        while name in used_names:
            name = f"{base[:28]}_{k}"
            k += 1
        used_names.add(name)
        g_ = wb.create_sheet(name)

        g_.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(THU_LIST) + 1)
        g_['A1'] = f"THỜI KHÓA BIỂU {hoc_ky.upper()} - {xem_label.upper()} {e['name']}"
        g_['A1'].font = Font(bold=True, size=14)
        g_['A1'].alignment = center
        g_.row_dimensions[1].height = 28

        g_.cell(row=3, column=1, value='Tiết / Giờ')
        for j, t in enumerate(THU_LIST, 2):
            g_.cell(row=3, column=j, value=THU_NAME[t])
        for c in g_[3]:
            c.fill, c.font, c.alignment, c.border = head_fill, head_font, center, border

        for t in range(1, SO_TIET_NGAY + 1):
            r = 3 + t
            g_.cell(row=r, column=1, value=f"Tiết {t}\n{TIET_GIO[t]}")
            g_.row_dimensions[r].height = 34
            for j in range(1, len(THU_LIST) + 2):
                c = g_.cell(row=r, column=j)
                c.border = border
                c.alignment = center
            g_.cell(row=r, column=1).font = Font(bold=True)
            g_.cell(row=r, column=1).fill = PatternFill('solid', fgColor='F1F5F9')

        for s in mine:
            col = s['thu'] - 2 + 2
            t0 = s['tiet_bat_dau']
            if not (2 <= col <= len(THU_LIST) + 1) or not (1 <= t0 <= SO_TIET_NGAY):
                continue
            t1 = min(t0 + s['so_tiet'] - 1, SO_TIET_NGAY)
            if xem == 'lop':
                line2 = s['ten_gv']
            elif xem == 'gv':
                line2 = s['ten_lop']
            else:
                line2 = f"{s['ten_lop']} - {s['ten_gv']}"
            text = f"{s['ten_mon']}\n{line2}"
            if xem != 'phong':
                text += f"\nPhòng {s['ma_phong']}"
            if t1 > t0:
                g_.merge_cells(start_row=3 + t0, start_column=col, end_row=3 + t1, end_column=col)
            cell = g_.cell(row=3 + t0, column=col, value=text)
            fill = PatternFill('solid', fgColor=pastel[s['mon_id'] % 8])
            for rr in range(3 + t0, 3 + t1 + 1):
                g_.cell(row=rr, column=col).fill = fill
                g_.cell(row=rr, column=col).border = border

        g_.column_dimensions['A'].width = 12
        for j in range(2, len(THU_LIST) + 2):
            g_.column_dimensions[get_column_letter(j)].width = 24
        g_.page_setup.orientation = 'landscape'
        g_.page_setup.fitToWidth = 1
        g_.page_setup.fitToHeight = 1
        g_.sheet_properties.pageSetUpPr.fitToPage = True

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(buf.getvalue(),
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename=tkb_{hoc_ky}.xlsx'})

@app.route('/api/tkb-json')
def api_tkb_json():
    hoc_ky = current_hk()
    return jsonify([{k: s[k] for k in ('thu', 'tiet_bat_dau', 'so_tiet', 'ten_mon', 'ten_gv', 'ten_lop', 'ma_phong')}
                    for s in visible_slots(get_slots(hoc_ky), current_user())])

init_db()
seed_data()
seed_sinh_vien()
migrate_loai_phong()
migrate_mon_hoc()
migrate_lop_hoc()
migrate_phan_cong_hoc_ky()
seed_users()

if __name__ == '__main__':
  port = int(os.environ.get('PORT', 5000))
  app.run(host='0.0.0.0', port=port, debug=False)
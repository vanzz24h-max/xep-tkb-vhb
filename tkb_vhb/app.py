from flask import (Flask, render_template, request, redirect, url_for,
                   jsonify, flash, g, abort, Response)
import sqlite3
import os
import io
import csv
import unicodedata

from scheduler import generate_timetable_raw

app = Flask(__name__)
app.config['SECRET_KEY'] = 'vhb-secret-2024'
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tkb_vhb.db')

# ===================== HẰNG SỐ =====================

DEFAULT_HK = 'HK1-2024'
THU_LIST = [2, 3, 4, 5, 6, 7]
THU_NAME = {2: 'Thứ 2', 3: 'Thứ 3', 4: 'Thứ 4', 5: 'Thứ 5', 6: 'Thứ 6', 7: 'Thứ 7'}
SO_TIET_NGAY = 12
TIET_GIO = {1: '07:00', 2: '07:50', 3: '08:40', 4: '09:35', 5: '10:25', 6: '11:15',
            7: '13:00', 8: '13:50', 9: '14:40', 10: '15:35', 11: '16:25', 12: '17:15'}
LOAI_PHONG = {'Ly thuyet': 'Lý thuyết', 'Thuc hanh': 'Thực hành'}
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
            {'name': 'ma_mon', 'label': 'Mã môn', 'required': True, 'placeholder': 'VD: CSDL'},
            {'name': 'ten_mon', 'label': 'Tên môn', 'required': True},
            {'name': 'so_tin_chi', 'label': 'Số tín chỉ', 'type': 'number', 'default': 3, 'min': 1},
            {'name': 'so_tiet', 'label': 'Tổng số tiết', 'type': 'number', 'default': 45, 'min': 1},
            {'name': 'loai_phong', 'label': 'Loại phòng cần dùng', 'type': 'select', 'opts': LOAI_OPTS},
        ],
        'cols': [('ma_mon', 'Mã', 'code'), ('ten_mon', 'Tên môn', None), ('so_tin_chi', 'Tín chỉ', 'num'),
                 ('so_tiet', 'Số tiết', 'num'), ('loai_phong', 'Phòng', 'badge')],
    },
    'lop-hoc': {
        'table': 'lop_hoc', 'title': 'Lớp học', 'singular': 'lớp học',
        'icon': 'bi-people', 'order': 'ma_lop',
        'fields': [
            {'name': 'ma_lop', 'label': 'Mã lớp', 'required': True, 'placeholder': 'VD: CNTT4'},
            {'name': 'ten_lop', 'label': 'Tên lớp', 'required': True},
            {'name': 'si_so', 'label': 'Sĩ số', 'type': 'number', 'default': 40, 'min': 1},
            {'name': 'khoa_hoc', 'label': 'Khóa', 'placeholder': 'VD: 2024'},
        ],
        'cols': [('ma_lop', 'Mã', 'code'), ('ten_lop', 'Tên lớp', None),
                 ('si_so', 'Sĩ số', 'num'), ('khoa_hoc', 'Khóa', None)],
    },
    'phan-cong': {
        'table': 'phan_cong', 'title': 'Phân công giảng dạy', 'singular': 'phân công',
        'icon': 'bi-diagram-3', 'order': 'id',
        'list_sql': f"""
            SELECT pc.id, gv.ten_gv, m.ma_mon || ' - ' || m.ten_mon AS mon, l.ten_lop, pc.so_tiet_tuan,
                   (SELECT COALESCE(SUM(t.so_tiet), 0) FROM thoi_khoa_bieu t
                     WHERE t.phan_cong_id = pc.id AND t.hoc_ky = '{DEFAULT_HK}') AS da_xep
            FROM phan_cong pc
            JOIN giang_vien gv ON pc.giang_vien_id = gv.id
            JOIN mon_hoc m ON pc.mon_hoc_id = m.id
            JOIN lop_hoc l ON pc.lop_hoc_id = l.id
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
            loai_phong TEXT DEFAULT 'Ly thuyet'
        );
        CREATE TABLE IF NOT EXISTS mon_hoc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_mon TEXT UNIQUE NOT NULL,
            ten_mon TEXT NOT NULL,
            so_tin_chi INTEGER DEFAULT 3,
            so_tiet INTEGER DEFAULT 45,
            loai_phong TEXT DEFAULT 'Ly thuyet'
        );
        CREATE TABLE IF NOT EXISTS lop_hoc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_lop TEXT UNIQUE NOT NULL,
            ten_lop TEXT NOT NULL,
            si_so INTEGER DEFAULT 40,
            khoa_hoc TEXT
        );
        CREATE TABLE IF NOT EXISTS phan_cong (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            giang_vien_id INTEGER REFERENCES giang_vien(id),
            mon_hoc_id INTEGER REFERENCES mon_hoc(id),
            lop_hoc_id INTEGER REFERENCES lop_hoc(id),
            so_tiet_tuan INTEGER DEFAULT 3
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
    """)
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
            ('A101', 'Phòng A101', 50, 'Ly thuyet'),
            ('A102', 'Phòng A102', 50, 'Ly thuyet'),
            ('B201', 'Phòng máy B201', 40, 'Thuc hanh'),
            ('B202', 'Phòng máy B202', 40, 'Thuc hanh'),
            ('C301', 'Hội trường C301', 100, 'Ly thuyet');

        INSERT INTO mon_hoc (ma_mon, ten_mon, so_tin_chi, so_tiet, loai_phong) VALUES
            ('CNPM', 'Công nghệ phần mềm', 3, 45, 'Ly thuyet'),
            ('CSDL', 'Cơ sở dữ liệu', 3, 45, 'Ly thuyet'),
            ('LTJAVA', 'Lập trình Java', 3, 45, 'Thuc hanh'),
            ('MANG', 'Mạng máy tính', 3, 45, 'Ly thuyet'),
            ('PYTHON', 'Lập trình Python', 2, 30, 'Thuc hanh'),
            ('TOANCAO', 'Toán cao cấp', 3, 45, 'Ly thuyet');

        INSERT INTO lop_hoc (ma_lop, ten_lop, si_so, khoa_hoc) VALUES
            ('CNTT1', 'CNTT K1A', 45, '2022'),
            ('CNTT2', 'CNTT K1B', 42, '2022'),
            ('CNTT3', 'CNTT K2A', 38, '2023'),
            ('KT1', 'Kinh tế K1', 50, '2022');
    """)
    db.commit()
    gvs = {r['ma_gv']: r['id'] for r in db.execute("SELECT id, ma_gv FROM giang_vien")}
    mons = {r['ma_mon']: r['id'] for r in db.execute("SELECT id, ma_mon FROM mon_hoc")}
    lops = {r['ma_lop']: r['id'] for r in db.execute("SELECT id, ma_lop FROM lop_hoc")}
    pcs = [
        (gvs['GV001'], mons['CNPM'], lops['CNTT1'], 3),
        (gvs['GV001'], mons['CSDL'], lops['CNTT2'], 3),
        (gvs['GV002'], mons['LTJAVA'], lops['CNTT1'], 3),
        (gvs['GV002'], mons['LTJAVA'], lops['CNTT2'], 3),
        (gvs['GV003'], mons['TOANCAO'], lops['CNTT1'], 3),
        (gvs['GV003'], mons['TOANCAO'], lops['CNTT2'], 3),
        (gvs['GV004'], mons['MANG'], lops['CNTT3'], 3),
        (gvs['GV005'], mons['PYTHON'], lops['CNTT3'], 2),
        (gvs['GV001'], mons['CNPM'], lops['KT1'], 3),
    ]
    db.executemany("INSERT INTO phan_cong (giang_vien_id, mon_hoc_id, lop_hoc_id, so_tiet_tuan) VALUES (?,?,?,?)", pcs)
    db.commit()
    db.close()
    print("Đã tạo dữ liệu mẫu!")

# ===================== TIỆN ÍCH =====================

def norm(s):
    """Bỏ dấu + hạ chữ thường để tìm kiếm tiếng Việt."""
    s = str(s or '').lower().replace('đ', 'd')
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

@app.template_filter('loai')
def loai_filter(v):
    return LOAI_PHONG.get(v, v or '')

@app.context_processor
def inject_globals():
    try:
        n_conf = len(find_conflicts(request.args.get('hoc_ky', DEFAULT_HK)))
    except Exception:
        n_conf = 0
    return dict(NAV_ENTITIES=ENTITIES, THU_LIST=THU_LIST, THU_NAME=THU_NAME,
                TIET_GIO=TIET_GIO, SO_TIET_NGAY=SO_TIET_NGAY, DEFAULT_HK=DEFAULT_HK,
                LOAI_PHONG=LOAI_PHONG, nav_conflicts=n_conf)

def all_hoc_ky():
    rows = query("SELECT DISTINCT hoc_ky FROM thoi_khoa_bieu ORDER BY hoc_ky")
    return sorted({DEFAULT_HK} | {r['hoc_ky'] for r in rows})

SLOT_SQL = """
    SELECT tkb.id, tkb.thu, tkb.tiet_bat_dau, tkb.so_tiet, tkb.phan_cong_id, tkb.phong_hoc_id,
           m.id AS mon_id, m.ten_mon, m.ma_mon,
           gv.id AS gv_id, gv.ten_gv,
           l.id AS lop_id, l.ten_lop, l.ma_lop,
           ph.ma_phong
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

def find_conflicts(hoc_ky):
    """Tìm các tiết trùng giảng viên / lớp / phòng trong cùng 1 học kỳ."""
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
    return out

def check_slot(hoc_ky, pc_id, phong_id, thu, start, n, exclude=None):
    """Kiểm tra 1 tiết học thủ công. Trả về (lỗi chặn lưu, cảnh báo)."""
    errors, warns = [], []
    pc = query("""SELECT pc.giang_vien_id, pc.lop_hoc_id, l.si_so, m.loai_phong
                  FROM phan_cong pc JOIN lop_hoc l ON pc.lop_hoc_id = l.id
                  JOIN mon_hoc m ON pc.mon_hoc_id = m.id WHERE pc.id = ?""", (pc_id,), one=True)
    room = query("SELECT * FROM phong_hoc WHERE id = ?", (phong_id,), one=True)
    if not pc or not room:
        return ['Phân công hoặc phòng học không tồn tại.'], []
    end = start + n - 1
    if start < 1 or n < 1 or end > SO_TIET_NGAY:
        errors.append(f'Tiết học phải nằm trong khoảng tiết 1 – {SO_TIET_NGAY}.')
    for s in get_slots(hoc_ky):
        if s['id'] == exclude or s['thu'] != thu:
            continue
        if not overlap(start, n, s['tiet_bat_dau'], s['so_tiet']):
            continue
        t = f"tiết {s['tiet_bat_dau']}–{s['tiet_bat_dau'] + s['so_tiet'] - 1}"
        if s['gv_id'] == pc['giang_vien_id']:
            errors.append(f"Giảng viên {s['ten_gv']} đã dạy lớp {s['ten_lop']} ({t}).")
        if s['lop_id'] == pc['lop_hoc_id']:
            errors.append(f"Lớp {s['ten_lop']} đã học môn {s['ten_mon']} ({t}).")
        if s['phong_hoc_id'] == phong_id:
            errors.append(f"Phòng {s['ma_phong']} đã có lớp {s['ten_lop']} ({t}).")
    if room['suc_chua'] < pc['si_so']:
        warns.append(f"Phòng {room['ma_phong']} chứa {room['suc_chua']} người, nhỏ hơn sĩ số {pc['si_so']}.")
    if room['loai_phong'] != pc['loai_phong']:
        warns.append(f"Môn này cần phòng {LOAI_PHONG.get(pc['loai_phong'], '')}, nhưng {room['ma_phong']} là phòng {LOAI_PHONG.get(room['loai_phong'], '')}.")
    if start <= 6 < end:
        warns.append('Tiết học kéo dài qua cả buổi sáng và buổi chiều.')
    return errors, warns

# ===================== TỔNG QUAN =====================

@app.route('/')
def index():
    hoc_ky = request.args.get('hoc_ky', DEFAULT_HK)
    stats = [
        ('Giảng viên', 'giang_vien', 'bi-person-badge', 'giang-vien'),
        ('Phòng học', 'phong_hoc', 'bi-door-open', 'phong-hoc'),
        ('Môn học', 'mon_hoc', 'bi-journal-bookmark', 'mon-hoc'),
        ('Lớp học', 'lop_hoc', 'bi-people', 'lop-hoc'),
        ('Phân công', 'phan_cong', 'bi-diagram-3', 'phan-cong'),
    ]
    stat_cards = [(label, query(f"SELECT COUNT(*) AS c FROM {t}", one=True)['c'], icon, slug)
                  for label, t, icon, slug in stats]
    n_tkb = query("SELECT COUNT(*) AS c FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,), one=True)['c']

    load = query("""SELECT gv.ten_gv, COALESCE(SUM(pc.so_tiet_tuan), 0) AS tong
                    FROM giang_vien gv LEFT JOIN phan_cong pc ON pc.giang_vien_id = gv.id
                    GROUP BY gv.id ORDER BY tong DESC, gv.ten_gv""")
    max_load = max([r['tong'] for r in load] + [1])

    cap = len(THU_LIST) * SO_TIET_NGAY
    rooms = query("""SELECT ph.ma_phong, COALESCE(SUM(t.so_tiet), 0) AS used
                     FROM phong_hoc ph LEFT JOIN thoi_khoa_bieu t
                          ON t.phong_hoc_id = ph.id AND t.hoc_ky = ?
                     GROUP BY ph.id ORDER BY used DESC, ph.ma_phong""", (hoc_ky,))
    rooms = [{'ma': r['ma_phong'], 'used': r['used'], 'pct': min(100, round(r['used'] * 100 / cap))} for r in rooms]

    unscheduled = query("""
        SELECT gv.ten_gv, m.ten_mon, l.ten_lop, pc.so_tiet_tuan,
               COALESCE((SELECT SUM(t.so_tiet) FROM thoi_khoa_bieu t
                          WHERE t.phan_cong_id = pc.id AND t.hoc_ky = ?), 0) AS da_xep
        FROM phan_cong pc
        JOIN giang_vien gv ON pc.giang_vien_id = gv.id
        JOIN mon_hoc m ON pc.mon_hoc_id = m.id
        JOIN lop_hoc l ON pc.lop_hoc_id = l.id
        WHERE da_xep < pc.so_tiet_tuan
        ORDER BY l.ten_lop""", (hoc_ky,))

    return render_template('index.html', stat_cards=stat_cards, n_tkb=n_tkb, hoc_ky=hoc_ky,
                           load=load, max_load=max_load, rooms=rooms,
                           unscheduled=unscheduled, conflicts=find_conflicts(hoc_ky))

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
    rows = query(sql)
    q = request.args.get('q', '').strip()
    if q:
        nq = norm(q)
        rows = [r for r in rows if any(nq in norm(r[c[0]]) for c in ent['cols'])]
    return render_template('list.html', slug=slug, ent=ent, rows=rows, q=q)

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
                    execute(f"INSERT INTO {ent['table']} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                            [vals[c] for c in cols])
                    flash(f"Đã thêm {ent['singular']}.", 'success')
                else:
                    execute(f"UPDATE {ent['table']} SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                            [vals[c] for c in cols] + [id])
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
    return render_template('form.html', slug=slug, ent=ent, fields=fields, vals=vals,
                           errors=errors, editing=id is not None)

@app.route('/danh-muc/<slug>/xoa/<int:id>', methods=['POST'])
def crud_delete(slug, id):
    ent = get_ent(slug)
    try:
        if slug == 'phan-cong':
            execute("DELETE FROM thoi_khoa_bieu WHERE phan_cong_id=?", (id,))
        execute(f"DELETE FROM {ent['table']} WHERE id=?", (id,))
        flash(f"Đã xóa {ent['singular']}.", 'warning')
    except sqlite3.IntegrityError:
        flash(f"Không thể xóa: {ent['singular']} này đang được dùng trong phân công. Hãy xóa phân công liên quan trước.", 'danger')
    return redirect(url_for('crud_list', slug=slug))

# ===================== THỜI KHÓA BIỂU =====================

@app.route('/thoi-khoa-bieu')
def thoi_khoa_bieu():
    hoc_ky = request.args.get('hoc_ky', DEFAULT_HK).strip() or DEFAULT_HK
    xem = request.args.get('xem', 'lop')
    if xem not in ('lop', 'gv', 'phong'):
        xem = 'lop'
    sel = request.args.get('doi_tuong', type=int)

    cfg = {
        'lop': ("SELECT id, ten_lop AS name FROM lop_hoc ORDER BY ten_lop", 'lop_id', 'Lớp'),
        'gv': ("SELECT id, ten_gv AS name FROM giang_vien ORDER BY ten_gv", 'gv_id', 'Giảng viên'),
        'phong': ("SELECT id, ma_phong AS name FROM phong_hoc ORDER BY ma_phong", 'phong_hoc_id', 'Phòng'),
    }
    ent_sql, key, xem_label = cfg[xem]
    ents = [dict(r) for r in query(ent_sql)]
    slots = get_slots(hoc_ky)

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
                           tong_tiet=len(slots), n_conflicts=len(find_conflicts(hoc_ky)))

@app.route('/xep-tkb', methods=['POST'])
def xep_tkb():
    hoc_ky = request.form.get('hoc_ky', DEFAULT_HK).strip() or DEFAULT_HK
    phan_congs = query("""
        SELECT pc.id, pc.giang_vien_id, pc.mon_hoc_id, pc.lop_hoc_id, pc.so_tiet_tuan,
               l.si_so, m.loai_phong as mon_loai_phong
        FROM phan_cong pc
        JOIN lop_hoc l ON pc.lop_hoc_id = l.id
        JOIN mon_hoc m ON pc.mon_hoc_id = m.id
    """)
    phong_hocs = query("SELECT * FROM phong_hoc")

    if not phan_congs:
        flash('Chưa có phân công nào. Hãy thêm phân công trước khi xếp thời khóa biểu.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))
    if not phong_hocs:
        flash('Chưa có phòng học nào. Hãy thêm phòng học trước.', 'danger')
        return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

    results = generate_timetable_raw([dict(r) for r in phan_congs],
                                     [dict(r) for r in phong_hocs])

    execute("DELETE FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,))
    db = get_db()
    for r in results:
        db.execute("INSERT INTO thoi_khoa_bieu (phan_cong_id, phong_hoc_id, thu, tiet_bat_dau, so_tiet, hoc_ky) "
                   "VALUES (?,?,?,?,?,?)",
                   (r['phan_cong_id'], r['phong_hoc_id'], r['thu'], r['tiet_bat_dau'], r['so_tiet'], hoc_ky))
    db.commit()

    placed = {}
    for r in results:
        placed[r['phan_cong_id']] = placed.get(r['phan_cong_id'], 0) + r['so_tiet']
    thieu = [p for p in phan_congs if placed.get(p['id'], 0) < p['so_tiet_tuan']]
    flash(f'Đã xếp xong {len(results)} buổi học cho {hoc_ky}.', 'success')
    if thieu:
        flash(f'Có {len(thieu)} phân công chưa xếp đủ tiết (thiếu phòng hoặc trùng lịch). '
              f'Xem mục "Tổng quan" để biết chi tiết, hoặc thêm tiết thủ công.', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

@app.route('/tkb/them', methods=['GET', 'POST'], defaults={'id': None})
@app.route('/tkb/sua/<int:id>', methods=['GET', 'POST'])
def tkb_form(id):
    errors, warns = [], []
    pcs = query("""SELECT pc.id, gv.ten_gv, m.ten_mon, l.ten_lop, pc.so_tiet_tuan
                   FROM phan_cong pc
                   JOIN giang_vien gv ON pc.giang_vien_id = gv.id
                   JOIN mon_hoc m ON pc.mon_hoc_id = m.id
                   JOIN lop_hoc l ON pc.lop_hoc_id = l.id
                   ORDER BY l.ten_lop, m.ten_mon""")
    rooms = query("SELECT * FROM phong_hoc ORDER BY ma_phong")

    if request.method == 'POST':
        try:
            vals = {'hoc_ky': request.form.get('hoc_ky', DEFAULT_HK).strip() or DEFAULT_HK,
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
                flash('Đã thêm tiết học.', 'success')
            else:
                execute("UPDATE thoi_khoa_bieu SET phan_cong_id=?, phong_hoc_id=?, thu=?, tiet_bat_dau=?, so_tiet=?, hoc_ky=? WHERE id=?",
                        (vals['phan_cong_id'], vals['phong_hoc_id'], vals['thu'],
                         vals['tiet_bat_dau'], vals['so_tiet'], vals['hoc_ky'], id))
                flash('Đã cập nhật tiết học.', 'success')
            for w in warns:
                flash(w, 'warning')
            return redirect(url_for('thoi_khoa_bieu', hoc_ky=vals['hoc_ky']))
    elif id is not None:
        row = query("SELECT * FROM thoi_khoa_bieu WHERE id=?", (id,), one=True)
        if not row:
            abort(404)
        vals = dict(row)
    else:
        vals = {'hoc_ky': request.args.get('hoc_ky', DEFAULT_HK),
                'thu': request.args.get('thu', 2, type=int),
                'tiet_bat_dau': request.args.get('tiet', 1, type=int),
                'so_tiet': 3}
    return render_template('tkb_form.html', vals=vals, pcs=pcs, rooms=rooms,
                           errors=errors, editing=id is not None, hoc_ky_list=all_hoc_ky())

@app.route('/tkb/xoa/<int:id>', methods=['POST'])
def tkb_delete(id):
    row = query("SELECT hoc_ky FROM thoi_khoa_bieu WHERE id=?", (id,), one=True)
    execute("DELETE FROM thoi_khoa_bieu WHERE id=?", (id,))
    flash('Đã xóa tiết học.', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=row['hoc_ky'] if row else DEFAULT_HK))

@app.route('/tkb/xoa-het', methods=['POST'])
def tkb_delete_all():
    hoc_ky = request.form.get('hoc_ky', DEFAULT_HK)
    execute("DELETE FROM thoi_khoa_bieu WHERE hoc_ky=?", (hoc_ky,))
    flash(f'Đã xóa toàn bộ thời khóa biểu {hoc_ky}.', 'warning')
    return redirect(url_for('thoi_khoa_bieu', hoc_ky=hoc_ky))

@app.route('/xung-dot')
def xung_dot():
    hoc_ky = request.args.get('hoc_ky', DEFAULT_HK)
    return render_template('xung_dot.html', hoc_ky=hoc_ky, conflicts=find_conflicts(hoc_ky),
                           hoc_ky_list=all_hoc_ky())

# ===================== XUẤT DỮ LIỆU / API =====================

@app.route('/xuat-csv')
def xuat_csv():
    hoc_ky = request.args.get('hoc_ky', DEFAULT_HK)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['Thứ', 'Tiết bắt đầu', 'Giờ bắt đầu', 'Số tiết', 'Mã môn', 'Môn học', 'Lớp', 'Giảng viên', 'Phòng'])
    for s in get_slots(hoc_ky):
        w.writerow([THU_NAME.get(s['thu'], s['thu']), s['tiet_bat_dau'], TIET_GIO.get(s['tiet_bat_dau'], ''),
                    s['so_tiet'], s['ma_mon'], s['ten_mon'], s['ten_lop'], s['ten_gv'], s['ma_phong']])
    data = '\ufeff' + buf.getvalue()  # BOM để Excel hiển thị đúng tiếng Việt
    return Response(data, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename=tkb_{hoc_ky}.csv'})

@app.route('/api/tkb-json')
def api_tkb_json():
    hoc_ky = request.args.get('hoc_ky', DEFAULT_HK)
    return jsonify([{k: s[k] for k in ('thu', 'tiet_bat_dau', 'so_tiet', 'ten_mon', 'ten_gv', 'ten_lop', 'ma_phong')}
                    for s in get_slots(hoc_ky)])

if __name__ == '__main__':
    init_db()
    seed_data()
    app.run(debug=True, port=5000)

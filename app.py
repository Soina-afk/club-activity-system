# -*- coding: utf-8 -*-
"""
校园社团活动管理系统 —— Flask + MySQL 后端
==================================================
运行前：
    1. pip install -r requirements.txt
    2. 配置数据库连接（环境变量或直接改 DB_CONFIG）
    3. python init_db.py     # 建库、建表、写入演示数据
    4. python app.py         # 启动，访问 http://127.0.0.1:5000

演示账号：
    admin  / 123456   管理员
    stu001 / 123456   普通成员
"""
import os
import re
import sqlite3
from functools import wraps
from datetime import datetime

try:
    import pymysql
    import pymysql.cursors
    HAS_PYMYSQL = True
except ImportError:                      # 未安装 PyMySQL 时自动进入内置演示模式
    pymysql = None
    HAS_PYMYSQL = False

from flask import (Flask, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "club-system-demo-secret-2026")

# ---------------- 数据库连接配置（按需修改） ----------------
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "272727"),
    "database": os.environ.get("DB_NAME", "club_db"),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor if HAS_PYMYSQL else None,
}

STATUS_LIST = ("报名中", "已结束", "已取消")
REG_STATUS = ("待审批", "已通过", "已拒绝")
CLUB_CATEGORIES = ("文艺", "体育", "科技", "公益")
GENDER_LIST = ("男", "女")
GRADE_LIST = ("2028", "2027", "2026", "2025", "2024", "2023", "2022")

# =============================================================
# 数据库后端：优先连接 MySQL；连不上或没装 PyMySQL 时，自动改用
# 同目录下的 SQLite 演示库（首次启动自动建表并写入演示数据）。
# 因此在没有 MySQL 的电脑上也能直接双击启动、登录、增删改查。
# 可用环境变量 CLUB_DB=mysql / sqlite 强制指定后端。
# =============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.environ.get("CLUB_DB_PATH", os.path.join(BASE_DIR, "club_demo.db"))
DB_BACKEND = os.environ.get("CLUB_DB", "").strip().lower()

# 演示账号统一密码：123456（pbkdf2 哈希，salt 固定，便于跨机器复现）
PWD_HASH = ("pbkdf2:sha256:1000000$iouUs7aceV1NWETb$9f4ef25a55fb7668ae314df4a1583d34019e130f27410a81015445de787d90f7")

def _sqlite_dt(raw):
    """把 SQLite 中 DATE / DATETIME 列转成 date / datetime，保持与 MySQL 一致"""
    if raw is None:
        return None
    text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
    text = text.strip().replace("T", " ")
    if not text:
        return None
    if len(text) > 10:
        return datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    return datetime.strptime(text[:10], "%Y-%m-%d").date()


for _t in ("DATE", "DATETIME", "TIMESTAMP", "date", "datetime", "timestamp"):
    sqlite3.register_converter(_t, _sqlite_dt)

SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS `user` (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT NOT NULL UNIQUE,
    password    TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('admin', 'member')),
    name        TEXT NOT NULL,
    student_no  TEXT,
    gender      TEXT CHECK (gender IS NULL OR gender IN ('男', '女')),
    grade       TEXT,
    class_name  TEXT,
    phone       TEXT,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS club (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    club_name      TEXT NOT NULL UNIQUE,
    category       TEXT NOT NULL,
    leader         TEXT NOT NULL,
    establish_date DATE NOT NULL,
    description    TEXT
);
CREATE TABLE IF NOT EXISTS activity (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id  INTEGER NOT NULL REFERENCES club (id),
    title    TEXT NOT NULL,
    act_date DATE NOT NULL,
    location TEXT NOT NULL,
    max_num  INTEGER NOT NULL CHECK (max_num > 0),
    status   TEXT NOT NULL DEFAULT '报名中' CHECK (status IN ('报名中', '已结束', '已取消')),
    detail   TEXT
);
CREATE TABLE IF NOT EXISTS registration (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    act_id   INTEGER NOT NULL REFERENCES activity (id),
    user_id  INTEGER NOT NULL REFERENCES `user` (id),
    reg_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    remark   TEXT,
    status     TEXT NOT NULL DEFAULT '待审批'
               CHECK (status IN ('待审批', '已通过', '已拒绝')),
    audit_time DATETIME,
    UNIQUE (act_id, user_id)
);
"""


def _sqlite_connect():
    conn = sqlite3.connect(SQLITE_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate_sqlite(conn):
    """旧版数据库文件缺字段时自动补列"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(registration)").fetchall()]
    if "status" not in cols:
        conn.execute("ALTER TABLE registration ADD COLUMN status TEXT NOT NULL DEFAULT '待审批'")
        conn.execute("ALTER TABLE registration ADD COLUMN audit_time DATETIME")
        conn.execute("UPDATE registration SET status = '已通过', "
                     "audit_time = reg_time WHERE status = '待审批'")
    elif "audit_time" not in cols:
        conn.execute("ALTER TABLE registration ADD COLUMN audit_time DATETIME")

    # 学生档案字段（性别 / 年级 / 班级）
    ucols = [r[1] for r in conn.execute("PRAGMA table_info(`user`)").fetchall()]
    for col, decl in (("gender", "TEXT"), ("grade", "TEXT"), ("class_name", "TEXT")):
        if col not in ucols:
            conn.execute("ALTER TABLE `user` ADD COLUMN %s %s" % (col, decl))


def _init_sqlite():
    conn = _sqlite_connect()
    try:
        conn.executescript(SQLITE_DDL)
        _migrate_sqlite(conn)
        if conn.execute("SELECT COUNT(*) FROM `user`").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO `user` (username, password, role, name, student_no, "
                "gender, grade, class_name, phone) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [("admin", PWD_HASH, "admin", "系统管理员", None, None, None, None, "13800000000"),
                 ("stu001", PWD_HASH, "member", "李诗雨", "20241514110", "女", "2024", "计科241", "13800001111"),
                 ("stu002", PWD_HASH, "member", "王浩然", "20241514111", "男", "2024", "计科241", "13800002222"),
                 ("stu003", PWD_HASH, "member", "赵雨桐", "20241514112", "女", "2024", "计科242", "13800003333")],
            )
            conn.executemany(
                "INSERT INTO club (club_name, category, leader, establish_date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                [("舞蹈协会", "文艺", "李诗雨", "2022-09-10", "负责校园舞蹈排练与舞台演出活动"),
                 ("编程技术社", "科技", "王浩然", "2021-10-05", "组织编程竞赛、技术分享与项目实践"),
                 ("青年志愿者", "公益", "赵雨桐", "2020-03-12", "开展社区服务、义务维修与公益宣传")],
            )
            conn.executemany(
                "INSERT INTO activity (club_id, title, act_date, location, max_num, status, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(1, "迎新舞蹈专场", "2026-12-28", "大学生活动中心礼堂", 200, "报名中", "年末迎新舞蹈汇报演出"),
                 (1, "街舞体验公开课", "2027-01-08", "形体训练房 302", 60, "报名中", "面向零基础同学的街舞体验课"),
                 (2, "蓝桥杯赛前集训", "2027-01-12", "实验楼 A401", 40, "报名中", "算法题型讲解与模拟训练"),
                 (3, "公益义务维修日", "2026-12-25", "食堂门前广场", 100, "已结束", "免费维修同学们的小家电与自行车"),
                 (2, "程序设计沙龙", "2026-11-20", "图书馆报告厅", 80, "已结束", "优秀项目经验分享与交流")],
            )
            conn.executemany(
                "INSERT INTO registration (act_id, user_id, remark, status, audit_time) "
                "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
                [(1, 2, "希望参加开场舞", "已通过"), (1, 3, None, "已通过"),
                 (2, 4, "无舞蹈基础", "待审批"),
                 (3, 3, "准备参加省赛", "已通过"), (3, 4, None, "已拒绝"),
                 (4, 2, "负责现场登记", "已通过")],
            )
        conn.commit()
    finally:
        conn.close()


_SQLITE_READY = False


def _detect_backend():
    """首次访问时确定后端，之后缓存结果"""
    global DB_BACKEND, _SQLITE_READY
    if DB_BACKEND == "sqlite":
        if not _SQLITE_READY:
            _init_sqlite()
            _SQLITE_READY = True
            print("[DB] SQLite 演示库：%s" % SQLITE_PATH)
        return DB_BACKEND
    if DB_BACKEND == "mysql":
        return DB_BACKEND
    if HAS_PYMYSQL:
        try:
            probe_cfg = dict(DB_CONFIG)
            probe_cfg["connect_timeout"] = 2
            pymysql.connect(**probe_cfg).close()
            DB_BACKEND = "mysql"
            print("[DB] 已连接 MySQL：%s/%s" % (DB_CONFIG["host"], DB_CONFIG["database"]))
            return DB_BACKEND
        except Exception as exc:
            print("[DB] MySQL 连接失败（%s），改用内置 SQLite 演示库" % exc)
    else:
        print("[DB] 未安装 PyMySQL，使用内置 SQLite 演示库（功能一致，无需安装数据库）")
    DB_BACKEND = "sqlite"
    _init_sqlite()
    _SQLITE_READY = True
    print("[DB] SQLite 演示库：%s" % SQLITE_PATH)
    return DB_BACKEND


def _to_sqlite(sql):
    return sql.replace("%s", "?")


def get_conn():
    if _detect_backend() == "mysql":
        return pymysql.connect(**DB_CONFIG)
    return _sqlite_connect()


def query_all(sql, params=None):
    if _detect_backend() == "mysql":
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params or ())
                return cur.fetchall()
        finally:
            conn.close()
    conn = get_conn()
    try:
        rows = conn.execute(_to_sqlite(sql), params or ()).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_one(sql, params=None):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=None):
    """执行写操作，返回受影响行数或自增主键"""
    if _detect_backend() == "mysql":
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params or ())
                conn.commit()
                return cur.lastrowid or cur.rowcount
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    conn = get_conn()
    try:
        cur = conn.execute(_to_sqlite(sql), params or ())
        conn.commit()
        return cur.lastrowid or cur.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# 同时捕获 SQLite 与 PyMySQL 的完整性约束异常，避免回退到 SQLite 时漏捕导致 500
IntegrityError = (
    (sqlite3.IntegrityError, pymysql.err.IntegrityError)
    if HAS_PYMYSQL
    else (sqlite3.IntegrityError,)
)


def _auth_stats():
    """登录/注册页左侧展示的实时库内概览数据"""
    try:
        clubs = query_one("SELECT COUNT(*) AS c FROM club")["c"]
        open_acts = query_one(
            "SELECT COUNT(*) AS c FROM activity WHERE status = '报名中'"
        )["c"]
        members = query_one(
            "SELECT COUNT(*) AS c FROM `user` WHERE role = 'member'"
        )["c"]
        return {"clubs": clubs, "open_acts": open_acts, "members": members}
    except Exception:
        return {"clubs": 0, "open_acts": 0, "members": 0}


def _safe_next_url(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


# ---------------- 权限装饰器 ----------------
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            flash("请先登录", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            flash("请先登录", "warning")
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "admin":
            flash("无权限：该功能仅管理员可用", "error")
            return redirect(url_for("activity_list"))
        return view(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_user():
    pending = 0
    if session.get("role") == "admin" and "uid" in session:
        try:
            row = query_one("SELECT COUNT(*) AS c FROM registration WHERE status = '待审批'")
            pending = row["c"] if row else 0
        except Exception:
            pending = 0
    return {
        "current_user": {
            "id": session.get("uid"),
            "name": session.get("uname"),
            "role": session.get("role"),
        },
        "status_list": STATUS_LIST,
        "reg_status_list": REG_STATUS,
        "pending_count": pending,
        "db_backend": _detect_backend(),
    }


# ---------------- 登录 / 退出 ----------------
@app.route("/")
def index():
    if "uid" in session:
        return redirect(url_for("activity_list"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "uid" in session:
        return redirect(url_for("activity_list"))

    next_url = request.values.get("next", "").strip()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("账号和密码都不能为空", "error")
            return render_template("login.html", username=username,
                                   next_url=next_url, auth_stats=_auth_stats())

        user = query_one(
            "SELECT id, username, password, role, name FROM `user` WHERE username = %s",
            (username,),
        )
        if not user or not check_password_hash(user["password"], password):
            flash("账号或密码错误", "error")
            return render_template("login.html", username=username,
                                   next_url=next_url, auth_stats=_auth_stats())

        session.clear()
        session["uid"] = user["id"]
        session["uname"] = user["name"] or user["username"]
        session["role"] = user["role"]
        flash("登录成功，欢迎回来，%s" % session["uname"], "success")
        safe_next = _safe_next_url(next_url)
        return redirect(safe_next or url_for("activity_list"))

    return render_template("login.html", username="",
                           next_url=next_url, auth_stats=_auth_stats())


@app.route("/logout")
def logout():
    session.clear()
    flash("已安全退出登录", "info")
    return redirect(url_for("login"))


# ---------------- 用户注册（自助注册，角色固定为普通成员） ----------------
USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,19}$")
PHONE_RE = re.compile(r"^1\d{10}$")


def _validate_register(form, need_profile=True):
    """need_profile=True 用于学生注册（学号/性别/年级/班级必填）；
    False 用于管理员建号（管理员没有学生档案）"""
    errors = {}
    username = form.get("username", "").strip()
    password = form.get("password", "")
    password2 = form.get("password2", "")
    name = form.get("name", "").strip()
    student_no = form.get("student_no", "").strip()
    gender = form.get("gender", "").strip()
    grade = form.get("grade", "").strip()
    class_name = form.get("class_name", "").strip()
    phone = form.get("phone", "").strip()

    if not username:
        errors["username"] = "账号不能为空"
    elif not USERNAME_RE.match(username):
        errors["username"] = "账号需以字母开头，4-20 位字母、数字或下划线"
    elif query_one("SELECT id FROM `user` WHERE username = %s", (username,)):
        errors["username"] = "该账号已被注册，请换一个"

    if not password:
        errors["password"] = "密码不能为空"
    elif len(password) < 6:
        errors["password"] = "密码至少 6 位"

    if password2 != password:
        errors["password2"] = "两次输入的密码不一致"

    if not name:
        errors["name"] = "真实姓名不能为空"
    elif len(name) > 20:
        errors["name"] = "姓名不能超过 20 个字符"

    if student_no:
        if not student_no.isdigit() or len(student_no) > 20:
            errors["student_no"] = "学号只能是数字，且不超过 20 位"
        elif len(student_no) < 6:
            errors["student_no"] = "学号至少 6 位"
    elif need_profile:
        errors["student_no"] = "学号不能为空"

    if need_profile:
        if not gender:
            errors["gender"] = "请选择性别"
        elif gender not in ("男", "女"):
            errors["gender"] = "性别只能是男或女"

        if not grade:
            errors["grade"] = "请选择年级"
        elif not re.match(r"^(19|20)\d{2}$", grade):
            errors["grade"] = "年级格式如 2024"

        if not class_name:
            errors["class_name"] = "班级不能为空"
        elif len(class_name) > 30:
            errors["class_name"] = "班级不能超过 30 个字符"

    if phone and not PHONE_RE.match(phone):
        errors["phone"] = "手机号须为 11 位数字且以 1 开头"

    return errors, {
        "username": username, "name": name, "student_no": student_no,
        "gender": gender, "grade": grade, "class_name": class_name, "phone": phone,
    }


@app.route("/register", methods=["GET", "POST"])
def register():
    if "uid" in session:
        return redirect(url_for("activity_list"))
    if request.method == "POST":
        errors, data = _validate_register(request.form)
        if errors:
            return render_template("register.html", data=data, errors=errors,
                                   grades=GRADE_LIST, gender_list=GENDER_LIST,
                                   auth_stats=_auth_stats())
        try:
            execute(
                "INSERT INTO `user` (username, password, role, name, student_no, "
                "gender, grade, class_name, phone) "
                "VALUES (%s, %s, 'member', %s, %s, %s, %s, %s, %s)",
                (data["username"],
                 generate_password_hash(request.form.get("password", "")),
                 data["name"], data["student_no"] or None, data["gender"] or None,
                 data["grade"] or None, data["class_name"] or None,
                 data["phone"] or None),
            )
        except IntegrityError:
            errors["username"] = "该账号已被注册，请换一个"
            return render_template("register.html", data=data, errors=errors,
                                   grades=GRADE_LIST, gender_list=GENDER_LIST,
                                   auth_stats=_auth_stats())
        flash("注册成功，请使用新账号登录", "success")
        return redirect(url_for("login"))
    return render_template("register.html", data={}, errors={},
                           grades=GRADE_LIST, gender_list=GENDER_LIST,
                           auth_stats=_auth_stats())


# ---------------- 活动列表（多表连接 + 多条件筛选） ----------------
@app.route("/activities")
@login_required
def activity_list():
    keyword = request.args.get("keyword", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()

    sql = """
        SELECT a.id, a.title, a.act_date, a.location, a.max_num, a.status, a.detail,
               c.club_name, c.category, c.leader,
               (SELECT COUNT(*) FROM registration r
                 WHERE r.act_id = a.id AND r.status = '已通过') AS approved_count,
               (SELECT COUNT(*) FROM registration r
                 WHERE r.act_id = a.id AND r.status = '待审批') AS wait_count
        FROM activity a
        INNER JOIN club c ON a.club_id = c.id
        WHERE 1 = 1
    """
    params = []
    if keyword:
        sql += " AND (a.title LIKE %s OR c.club_name LIKE %s OR a.location LIKE %s)"
        kw = "%%%s%%" % keyword
        params += [kw, kw, kw]
    if category:
        sql += " AND c.category = %s"
        params.append(category)
    if status:
        sql += " AND a.status = %s"
        params.append(status)
    sql += " ORDER BY CASE a.status WHEN '报名中' THEN 0 WHEN '已结束' THEN 1 ELSE 2 END, a.act_date DESC, a.id DESC"

    activities = query_all(sql, params)
    categories = query_all("SELECT DISTINCT category FROM club ORDER BY category")
    kpi = {
        "open_acts": query_one("SELECT COUNT(*) AS c FROM activity WHERE status = '报名中'")["c"],
        "total_clubs": query_one("SELECT COUNT(*) AS c FROM club")["c"],
        "my_regs": query_one("SELECT COUNT(*) AS c FROM registration WHERE user_id = %s", (session["uid"],))["c"],
        "total_approved": query_one("SELECT COUNT(*) AS c FROM registration WHERE status = '已通过'")["c"],
        "pending": query_one("SELECT COUNT(*) AS c FROM registration WHERE status = '待审批'")["c"],
    }
    return render_template(
        "activities.html",
        activities=activities,
        categories=[c["category"] for c in categories],
        keyword=keyword,
        category=category,
        status=status,
        kpi=kpi,
    )


# ---------------- 活动详情 + 报名名单 ----------------
@app.route("/activities/<int:act_id>")
@login_required
def activity_detail(act_id):
    activity = query_one(
        """
        SELECT a.*, c.club_name, c.category, c.leader, c.description AS club_desc
        FROM activity a
        INNER JOIN club c ON a.club_id = c.id
        WHERE a.id = %s
        """,
        (act_id,),
    )
    if not activity:
        flash("活动不存在")
        return redirect(url_for("activity_list"))

    registrations = query_all(
        """
        SELECT r.id, r.reg_time, r.remark, r.status, r.audit_time,
               u.name AS user_name, u.username, u.student_no
        FROM registration r
        INNER JOIN `user` u ON r.user_id = u.id
        WHERE r.act_id = %s
        ORDER BY CASE r.status WHEN '待审批' THEN 0 WHEN '已通过' THEN 1 ELSE 2 END,
                 r.reg_time
        """,
        (act_id,),
    )
    mine = query_one(
        "SELECT id, status FROM registration WHERE act_id = %s AND user_id = %s",
        (act_id, session["uid"]),
    )
    approved = sum(1 for r in registrations if r["status"] == "已通过")
    waiting = sum(1 for r in registrations if r["status"] == "待审批")
    is_full = (approved + waiting) >= activity["max_num"]
    return render_template(
        "detail.html",
        activity=activity,
        registrations=registrations,
        mine=mine,
        is_full=is_full,
        approved=approved,
        waiting=waiting,
    )


# ---------------- 新增活动 ----------------
def _validate_activity(form, min_max_num=1):
    errors = {}
    title = form.get("title", "").strip()
    if not title:
        errors["title"] = "活动名称不能为空"
    elif len(title) > 60:
        errors["title"] = "活动名称不能超过 60 个字符"

    club_id = form.get("club_id", "").strip()
    if not club_id.isdigit():
        errors["club_id"] = "请选择所属社团"
    elif not query_one("SELECT id FROM club WHERE id = %s", (int(club_id),)):
        errors["club_id"] = "所选社团不存在"

    act_date = form.get("act_date", "").strip()
    try:
        datetime.strptime(act_date, "%Y-%m-%d")
    except ValueError:
        errors["act_date"] = "请选择正确的活动日期"

    location = form.get("location", "").strip()
    if not location:
        errors["location"] = "活动地点不能为空"
    elif len(location) > 50:
        errors["location"] = "活动地点不能超过 50 个字符"

    max_num = form.get("max_num", "").strip()
    if not max_num.isdigit() or int(max_num) <= 0:
        errors["max_num"] = "人数上限须为大于 0 的整数"
    elif int(max_num) < min_max_num:
        errors["max_num"] = "人数上限不能小于已通过报名人数（%d 人）" % min_max_num

    status = form.get("status", "").strip() or "报名中"
    if status not in STATUS_LIST:
        errors["status"] = "活动状态不合法"

    detail = form.get("detail", "").strip()
    if len(detail) > 200:
        errors["detail"] = "活动说明不能超过 200 个字符"

    return errors, {
        "title": title,
        "club_id": club_id,
        "act_date": act_date,
        "location": location,
        "max_num": max_num,
        "status": status,
        "detail": detail,
    }


@app.route("/activities/new", methods=["GET", "POST"])
@admin_required
def activity_new():
    clubs = query_all("SELECT id, club_name FROM club ORDER BY id")
    if request.method == "POST":
        errors, data = _validate_activity(request.form)
        if errors:
            return render_template(
                "form.html", mode="new", clubs=clubs, data=data, errors=errors
            )
        execute(
            """
            INSERT INTO activity (club_id, title, act_date, location, max_num, status, detail)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (data["club_id"], data["title"], data["act_date"], data["location"],
             data["max_num"], data["status"], data["detail"]),
        )
        flash("活动新增成功", "success")
        return redirect(url_for("activity_list"))

    return render_template(
        "form.html", mode="new", clubs=clubs,
        data={"status": "报名中"}, errors={},
    )


# ---------------- 修改活动 ----------------
@app.route("/activities/<int:act_id>/edit", methods=["GET", "POST"])
@admin_required
def activity_edit(act_id):
    activity = query_one("SELECT * FROM activity WHERE id = %s", (act_id,))
    if not activity:
        flash("活动不存在")
        return redirect(url_for("activity_list"))

    clubs = query_all("SELECT id, club_name FROM club ORDER BY id")
    approved_cnt = query_one(
        "SELECT COUNT(*) AS c FROM registration WHERE act_id = %s AND status = '已通过'",
        (act_id,),
    )["c"]
    if request.method == "POST":
        errors, data = _validate_activity(request.form, min_max_num=max(1, approved_cnt))
        if errors:
            return render_template(
                "form.html", mode="edit", act_id=act_id,
                clubs=clubs, data=data, errors=errors,
            )
        execute(
            """
            UPDATE activity
               SET club_id = %s, title = %s, act_date = %s, location = %s,
                   max_num = %s, status = %s, detail = %s
             WHERE id = %s
            """,
            (data["club_id"], data["title"], data["act_date"], data["location"],
             data["max_num"], data["status"], data["detail"], act_id),
        )
        flash("活动修改成功", "success")
        return redirect(url_for("activity_detail", act_id=act_id))

    return render_template(
        "form.html", mode="edit", act_id=act_id, clubs=clubs,
        data={
            "title": activity["title"],
            "club_id": activity["club_id"],
            "act_date": activity["act_date"].strftime("%Y-%m-%d"),
            "location": activity["location"],
            "max_num": activity["max_num"],
            "status": activity["status"],
            "detail": activity["detail"] or "",
        },
        errors={},
    )


# ---------------- 删除活动（带主键条件） ----------------
@app.route("/activities/<int:act_id>/delete", methods=["POST"])
@admin_required
def activity_delete(act_id):
    execute("DELETE FROM registration WHERE act_id = %s", (act_id,))
    execute("DELETE FROM activity WHERE id = %s", (act_id,))
    flash("活动已删除", "success")
    return redirect(url_for("activity_list"))


# ---------------- 活动报名 ----------------
@app.route("/activities/<int:act_id>/register", methods=["POST"])
@login_required
def activity_register(act_id):
    activity = query_one(
        "SELECT id, title, max_num, status FROM activity WHERE id = %s", (act_id,)
    )
    if not activity:
        flash("活动不存在")
        return redirect(url_for("activity_list"))
    if activity["status"] != "报名中":
        flash("该活动当前不可报名")
        return redirect(url_for("activity_detail", act_id=act_id))

    exists = query_one(
        "SELECT id, status FROM registration WHERE act_id = %s AND user_id = %s",
        (act_id, session["uid"]),
    )
    if exists and exists["status"] != "已拒绝":
        flash("你已报名该活动（当前状态：%s），请勿重复报名" % exists["status"])
        return redirect(url_for("activity_detail", act_id=act_id))

    count = query_one(
        "SELECT COUNT(*) AS c FROM registration WHERE act_id = %s AND status <> '已拒绝'",
        (act_id,),
    )["c"]
    if count >= activity["max_num"]:
        flash("该活动报名人数已满")
        return redirect(url_for("activity_detail", act_id=act_id))

    remark = request.form.get("remark", "").strip()
    if len(remark) > 200:
        flash("备注不能超过 200 个字符")
        return redirect(url_for("activity_detail", act_id=act_id))

    try:
        if exists:      # 上次被拒绝，重新提交为待审批
            execute(
                "UPDATE registration SET status = '待审批', audit_time = NULL, "
                "reg_time = CURRENT_TIMESTAMP, remark = %s WHERE id = %s",
                (remark or None, exists["id"]),
            )
            flash("已重新提交报名，等待管理员审批", "success")
        else:
            execute(
                "INSERT INTO registration (act_id, user_id, remark, status) "
                "VALUES (%s, %s, %s, '待审批')",
                (act_id, session["uid"], remark or None),
            )
            flash("报名提交成功，等待管理员审批", "success")
    except IntegrityError:
        flash("你已报名该活动，请勿重复报名", "warning")
    return redirect(url_for("activity_detail", act_id=act_id))


# ---------------- 取消报名 / 管理员删除报名记录 ----------------
@app.route("/registrations/<int:reg_id>/delete", methods=["POST"])
@login_required
def registration_delete(reg_id):
    back = request.form.get("back", "")
    reg = query_one(
        """
        SELECT r.id, r.act_id, r.user_id, r.status AS reg_status, a.status AS act_status
        FROM registration r
        INNER JOIN activity a ON r.act_id = a.id
        WHERE r.id = %s
        """,
        (reg_id,),
    )
    if not reg:
        flash("报名记录不存在", "error")
        return redirect(url_for("activity_list"))
    if session.get("role") != "admin" and reg["user_id"] != session["uid"]:
        flash("无权限删除他人的报名记录", "error")
        return redirect(url_for("activity_detail", act_id=reg["act_id"]))
    if session.get("role") != "admin" and reg["act_status"] != "报名中":
        flash("该活动状态为「%s」，已不可撤销报名" % reg["act_status"], "warning")
        return redirect(url_for("my_registrations"))

    execute("DELETE FROM registration WHERE id = %s", (reg_id,))
    flash("报名记录已删除", "success")
    if session.get("role") == "admin":
        if back == "reviews":
            return redirect(url_for("review_list"))
        return redirect(url_for("activity_detail", act_id=reg["act_id"]))
    return redirect(url_for("my_registrations"))


# ---------------- 管理员审批报名（通过 / 拒绝） ----------------
def _audit_back(back, act_id):
    if back == "reviews":
        return redirect(url_for("review_list"))
    return redirect(url_for("activity_detail", act_id=act_id))


@app.route("/registrations/<int:reg_id>/audit", methods=["POST"])
@admin_required
def registration_audit(reg_id):
    action = request.form.get("action", "")
    back = request.form.get("back", "detail")

    reg = query_one(
        """
        SELECT r.id, r.act_id, r.status, a.title, a.max_num, u.name AS user_name
        FROM registration r
        INNER JOIN activity a ON r.act_id = a.id
        INNER JOIN `user` u ON r.user_id = u.id
        WHERE r.id = %s
        """,
        (reg_id,),
    )
    if not reg:
        flash("报名记录不存在")
        return redirect(url_for("review_list"))
    if action not in ("pass", "reject"):
        flash("非法的审批操作")
        return _audit_back(back, reg["act_id"])

    if reg["status"] != "待审批":
        flash("该报名已审批过（当前状态：%s），请勿重复操作" % reg["status"])
        return _audit_back(back, reg["act_id"])

    if action == "pass":
        approved = query_one(
            "SELECT COUNT(*) AS c FROM registration "
            "WHERE act_id = %s AND status = '已通过'",
            (reg["act_id"],),
        )["c"]
        if approved >= reg["max_num"]:
            flash("「%s」已通过人数已达上限 %d 人，无法再通过"
                  % (reg["title"], reg["max_num"]), "warning")
            return _audit_back(back, reg["act_id"])

    new_status = "已通过" if action == "pass" else "已拒绝"
    execute(
        "UPDATE registration SET status = %s, audit_time = CURRENT_TIMESTAMP "
        "WHERE id = %s AND status = '待审批'",
        (new_status, reg_id),
    )
    flash("%s 的报名已%s" % (reg["user_name"], "通过" if action == "pass" else "拒绝"), "success")
    return _audit_back(back, reg["act_id"])


@app.route("/admin/reviews")
@admin_required
def review_list():
    status = request.args.get("status", "待审批").strip()
    if status not in REG_STATUS:
        status = "待审批"

    rows = query_all(
        """
        SELECT r.id, r.reg_time, r.remark, r.status, r.audit_time,
               a.id AS act_id, a.title, a.act_date, a.location, a.max_num,
               c.club_name, u.name AS user_name, u.username, u.student_no,
               u.gender, u.grade, u.class_name
        FROM registration r
        INNER JOIN activity a ON r.act_id = a.id
        INNER JOIN club c     ON a.club_id = c.id
        INNER JOIN `user` u   ON r.user_id = u.id
        WHERE r.status = %s
        ORDER BY r.reg_time
        """,
        (status,),
    )
    counts = {}
    for s in REG_STATUS:
        counts[s] = query_one(
            "SELECT COUNT(*) AS c FROM registration WHERE status = %s", (s,)
        )["c"]
    return render_template("reviews.html", rows=rows, status=status, counts=counts)


# ---------------- 管理员一键通过全部待审批（先到先得，名额用完即停） ----------------
@app.route("/admin/reviews/approve-all", methods=["POST"])
@admin_required
def review_approve_all():
    pending = query_all(
        """
        SELECT r.id, r.act_id, a.title, a.max_num
        FROM registration r
        INNER JOIN activity a ON r.act_id = a.id
        WHERE r.status = '待审批'
        ORDER BY r.reg_time, r.id
        """
    )
    if not pending:
        flash("当前没有待审批的报名记录")
        return redirect(url_for("review_list"))

    passed, skipped, quota_used = 0, 0, {}
    for reg in pending:
        aid = reg["act_id"]
        if aid not in quota_used:
            quota_used[aid] = query_one(
                "SELECT COUNT(*) AS c FROM registration WHERE act_id = %s AND status = '已通过'",
                (aid,),
            )["c"]
        if quota_used[aid] >= reg["max_num"]:
            skipped += 1
            continue
        execute(
            "UPDATE registration SET status = '已通过', audit_time = CURRENT_TIMESTAMP "
            "WHERE id = %s AND status = '待审批'",
            (reg["id"],),
        )
        quota_used[aid] += 1
        passed += 1

    if skipped:
        flash("已通过 %d 条；%d 条因活动名额已满被跳过，请单独处理或拒绝" % (passed, skipped))
    else:
        flash("已一键通过 %d 条报名" % passed)
    return redirect(url_for("review_list"))


# ---------------- 用户管理（新增 / 删除管理员，删除成员账号） ----------------
def _user_page(data=None, errors=None):
    admins = query_all(
        """
        SELECT u.id, u.username, u.name, u.phone, u.create_time,
               (SELECT COUNT(*) FROM registration r WHERE r.user_id = u.id) AS reg_count
        FROM `user` u
        WHERE u.role = 'admin'
        ORDER BY u.id
        """
    )
    members = query_all(
        """
        SELECT u.id, u.username, u.name, u.student_no, u.gender, u.grade,
               u.class_name, u.phone, u.create_time,
               (SELECT COUNT(*) FROM registration r WHERE r.user_id = u.id) AS reg_count
        FROM `user` u
        WHERE u.role = 'member'
        ORDER BY u.id
        """
    )
    return render_template("users.html", admins=admins, members=members,
                           data=data or {}, errors=errors or {})


@app.route("/admin/users")
@admin_required
def user_admin():
    return _user_page()


@app.route("/admin/admins/new", methods=["POST"])
@admin_required
def admin_new():
    errors, data = _validate_register(request.form, need_profile=False)
    if errors:
        flash("新增管理员失败，请检查表单", "error")
        return _user_page(data=data, errors=errors)
    try:
        execute(
            "INSERT INTO `user` (username, password, role, name, student_no, phone) "
            "VALUES (%s, %s, 'admin', %s, NULL, %s)",
            (data["username"],
             generate_password_hash(request.form.get("password", "")),
             data["name"], data["phone"] or None),
        )
    except IntegrityError:
        errors["username"] = "该账号已存在，请换一个"
        return _user_page(data=data, errors=errors)
    flash("管理员 %s 已创建" % data["name"], "success")
    return redirect(url_for("user_admin"))


@app.route("/admin/users/<int:uid>/delete", methods=["POST"])
@admin_required
def user_delete(uid):
    user = query_one("SELECT id, username, role, name FROM `user` WHERE id = %s", (uid,))
    if not user:
        flash("账号不存在", "error")
        return redirect(url_for("user_admin"))
    if user["id"] == session["uid"]:
        flash("不能删除当前登录的账号", "warning")
        return redirect(url_for("user_admin"))
    if user["role"] == "admin":
        total = query_one("SELECT COUNT(*) AS c FROM `user` WHERE role = 'admin'")["c"]
        if total <= 1:
            flash("系统至少要保留一个管理员账号，无法删除", "warning")
            return redirect(url_for("user_admin"))
    execute("DELETE FROM registration WHERE user_id = %s", (uid,))
    execute("DELETE FROM `user` WHERE id = %s", (uid,))
    flash("账号 %s（%s）已删除" % (user["name"], user["username"]), "success")
    return redirect(url_for("user_admin"))


# ---------------- 社团管理（新增 / 删除） ----------------
def _validate_club(form):
    errors = {}
    club_name = form.get("club_name", "").strip()
    if not club_name:
        errors["club_name"] = "社团名称不能为空"
    elif len(club_name) > 50:
        errors["club_name"] = "社团名称不能超过 50 个字符"

    category = form.get("category", "").strip()
    if category not in CLUB_CATEGORIES:
        errors["category"] = "请选择社团类别"

    leader = form.get("leader", "").strip()
    if not leader:
        errors["leader"] = "负责人不能为空"
    elif len(leader) > 20:
        errors["leader"] = "负责人姓名不能超过 20 个字符"

    establish_date = form.get("establish_date", "").strip()
    try:
        datetime.strptime(establish_date, "%Y-%m-%d")
    except ValueError:
        errors["establish_date"] = "请选择正确的成立日期"

    description = form.get("description", "").strip()
    if len(description) > 200:
        errors["description"] = "社团简介不能超过 200 个字符"

    return errors, {
        "club_name": club_name,
        "category": category,
        "leader": leader,
        "establish_date": establish_date,
        "description": description,
    }


def _club_page(data=None, errors=None):
    clubs = query_all(
        """
        SELECT c.id, c.club_name, c.category, c.leader, c.establish_date, c.description,
               (SELECT COUNT(*) FROM activity a WHERE a.club_id = c.id) AS act_count,
               (SELECT COUNT(*) FROM registration r
                  INNER JOIN activity a2 ON r.act_id = a2.id
                 WHERE a2.club_id = c.id AND r.status = '已通过') AS reg_count
        FROM club c
        ORDER BY c.id
        """
    )
    return render_template("clubs.html", clubs=clubs, categories=CLUB_CATEGORIES,
                           data=data or {}, errors=errors or {})


@app.route("/admin/clubs")
@admin_required
def club_admin():
    return _club_page()


@app.route("/admin/clubs/new", methods=["POST"])
@admin_required
def club_new():
    errors, data = _validate_club(request.form)
    if errors:
        flash("新增社团失败，请检查表单", "error")
        return _club_page(data=data, errors=errors)
    try:
        execute(
            "INSERT INTO club (club_name, category, leader, establish_date, description) "
            "VALUES (%s, %s, %s, %s, %s)",
            (data["club_name"], data["category"], data["leader"],
             data["establish_date"], data["description"] or None),
        )
    except IntegrityError:
        errors["club_name"] = "该社团名称已存在，请换一个"
        return _club_page(data=data, errors=errors)
    flash("社团「%s」已创建" % data["club_name"], "success")
    return redirect(url_for("club_admin"))


@app.route("/admin/clubs/<int:club_id>/edit", methods=["POST"])
@admin_required
def club_edit(club_id):
    club = query_one("SELECT id, club_name FROM club WHERE id = %s", (club_id,))
    if not club:
        flash("社团不存在", "error")
        return redirect(url_for("club_admin"))

    errors, data = _validate_club(request.form)
    if errors:
        flash("修改社团失败：" + "；".join(errors.values()), "error")
        return redirect(url_for("club_admin"))
    try:
        execute(
            "UPDATE club SET club_name = %s, category = %s, leader = %s, "
            "establish_date = %s, description = %s WHERE id = %s",
            (data["club_name"], data["category"], data["leader"],
             data["establish_date"], data["description"] or None, club_id),
        )
    except IntegrityError:
        flash("修改失败：社团名称「%s」已存在" % data["club_name"], "error")
        return redirect(url_for("club_admin"))
    flash("社团「%s」信息已更新" % data["club_name"], "success")
    return redirect(url_for("club_admin"))


@app.route("/admin/clubs/<int:club_id>/delete", methods=["POST"])
@admin_required
def club_delete(club_id):
    club = query_one("SELECT id, club_name FROM club WHERE id = %s", (club_id,))
    if not club:
        flash("社团不存在", "error")
        return redirect(url_for("club_admin"))

    act_count = query_one(
        "SELECT COUNT(*) AS c FROM activity WHERE club_id = %s", (club_id,)
    )["c"]
    if act_count:
        flash("删除失败：社团「%s」下还有 %d 个活动，"
              "请先删除或在编辑活动中改挂到其他社团" % (club["club_name"], act_count), "error")
        return redirect(url_for("club_admin"))

    execute("DELETE FROM club WHERE id = %s", (club_id,))
    flash("社团「%s」已删除" % club["club_name"], "success")
    return redirect(url_for("club_admin"))


# ---------------- 个人资料（学号 / 性别 / 年级 / 班级） ----------------
def _validate_profile(form):
    """个人资料修改：字段可留空，但填了就要合法"""
    errors = {}
    student_no = form.get("student_no", "").strip()
    gender = form.get("gender", "").strip()
    grade = form.get("grade", "").strip()
    class_name = form.get("class_name", "").strip()
    phone = form.get("phone", "").strip()

    if student_no and (not student_no.isdigit() or not 6 <= len(student_no) <= 20):
        errors["student_no"] = "学号只能是 6-20 位数字"
    if gender and gender not in GENDER_LIST:
        errors["gender"] = "性别只能是男或女"
    if grade and not re.match(r"^(19|20)\d{2}$", grade):
        errors["grade"] = "年级格式如 2024"
    if len(class_name) > 30:
        errors["class_name"] = "班级不能超过 30 个字符"
    if phone and not PHONE_RE.match(phone):
        errors["phone"] = "手机号须为 11 位数字且以 1 开头"

    return errors, {
        "student_no": student_no, "gender": gender, "grade": grade,
        "class_name": class_name, "phone": phone,
    }


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    me = query_one(
        "SELECT id, username, name, student_no, gender, grade, class_name, phone "
        "FROM `user` WHERE id = %s", (session["uid"],)
    )
    if not me:
        flash("账号不存在，请重新登录")
        return redirect(url_for("logout"))

    if request.method == "POST":
        errors, data = _validate_profile(request.form)
        if errors:
            flash("保存失败，请检查表单")
            return render_template("profile.html", me=me, data=data, errors=errors,
                                   grades=GRADE_LIST, gender_list=GENDER_LIST)
        execute(
            "UPDATE `user` SET student_no = %s, gender = %s, grade = %s, "
            "class_name = %s, phone = %s WHERE id = %s",
            (data["student_no"] or None, data["gender"] or None,
             data["grade"] or None, data["class_name"] or None,
             data["phone"] or None, session["uid"]),
        )
        flash("个人资料已更新", "success")
        return redirect(url_for("profile"))

    return render_template("profile.html", me=me, data=me, errors={},
                           grades=GRADE_LIST, gender_list=GENDER_LIST)


@app.route("/profile/password", methods=["POST"])
@login_required
def profile_password():
    old_pwd = request.form.get("old_password", "")
    new_pwd = request.form.get("new_password", "")
    new_pwd2 = request.form.get("new_password2", "")

    me = query_one("SELECT id, password FROM `user` WHERE id = %s", (session["uid"],))
    if not me or not check_password_hash(me["password"], old_pwd):
        flash("原密码不正确", "error")
        return redirect(url_for("profile"))
    if len(new_pwd) < 6:
        flash("新密码至少 6 位", "error")
        return redirect(url_for("profile"))
    if new_pwd != new_pwd2:
        flash("两次输入的新密码不一致", "error")
        return redirect(url_for("profile"))
    if new_pwd == old_pwd:
        flash("新密码不能与原密码相同", "warning")
        return redirect(url_for("profile"))

    execute(
        "UPDATE `user` SET password = %s WHERE id = %s",
        (generate_password_hash(new_pwd), session["uid"]),
    )
    flash("密码修改成功，下次登录请使用新密码", "success")
    return redirect(url_for("profile"))


# ---------------- 我的报名 ----------------
@app.route("/my")
@login_required
def my_registrations():
    rows = query_all(
        """
        SELECT r.id AS reg_id, r.reg_time, r.remark, r.status AS reg_status,
               a.id AS act_id, a.title, a.act_date, a.status,
               c.club_name
        FROM registration r
        INNER JOIN activity a ON r.act_id = a.id
        INNER JOIN club c ON a.club_id = c.id
        WHERE r.user_id = %s
        ORDER BY r.reg_time DESC
        """,
        (session["uid"],),
    )
    return render_template("my.html", rows=rows)


# ---------------- 报名统计（分组聚合） ----------------
@app.route("/stat")
@login_required
def stat():
    by_club = query_all(
        """
        SELECT c.club_name, c.category,
               COUNT(DISTINCT a.id) AS act_count,
               COUNT(CASE WHEN r.status = '已通过' THEN 1 END) AS reg_count,
               COUNT(CASE WHEN r.status = '待审批' THEN 1 END) AS wait_count
        FROM club c
        LEFT JOIN activity a ON c.id = a.club_id
        LEFT JOIN registration r ON a.id = r.act_id
        GROUP BY c.id, c.club_name, c.category
        ORDER BY reg_count DESC, c.id
        """
    )
    by_activity = query_all(
        """
        SELECT a.id, a.title, a.max_num, a.status,
               COUNT(CASE WHEN r.status = '已通过' THEN 1 END) AS reg_count,
               COUNT(CASE WHEN r.status = '待审批' THEN 1 END) AS wait_count,
               ROUND(COUNT(CASE WHEN r.status = '已通过' THEN 1 END) * 100.0
                     / a.max_num, 1) AS rate
        FROM activity a
        LEFT JOIN registration r ON a.id = r.act_id
        GROUP BY a.id, a.title, a.max_num, a.status
        ORDER BY reg_count DESC, a.id
        """
    )
    total_act = query_one("SELECT COUNT(*) AS c FROM activity")["c"]
    total_reg = query_one(
        "SELECT COUNT(*) AS c FROM registration WHERE status = '已通过'")["c"]
    total_club = query_one("SELECT COUNT(*) AS c FROM club")["c"]
    total_wait = query_one(
        "SELECT COUNT(*) AS c FROM registration WHERE status = '待审批'")["c"]
    return render_template(
        "stat.html",
        by_club=by_club,
        by_activity=by_activity,
        total_act=total_act,
        total_reg=total_reg,
        total_club=total_club,
        total_wait=total_wait,
    )


def _lan_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    _ip = _lan_ip()
    _port = int(os.environ.get("PORT", "5000"))
    print("=" * 60)
    print(" Local : http://127.0.0.1:%d" % _port)
    print(" LAN   : http://%s:%d   <-- send this to others" % (_ip, _port))
    print(" Keep this window open; closing it stops the service.")
    print("=" * 60)
    app.run(host="0.0.0.0", port=_port, debug=False)
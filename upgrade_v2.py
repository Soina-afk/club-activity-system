# -*- coding: utf-8 -*-
"""
把已存在的数据库升级到 v2（保留原有数据，不清库）
=================================================
v2 新增：registration 表的审批字段 status / audit_time
用法：
    python upgrade_v2.py            # 同时升级 MySQL 与同目录 club_demo.db（存在则升级）
说明：
    - 原有报名记录一律视为「已通过」，不会丢数据；
    - 全新安装不需要运行本脚本，直接 python init_db.py 即可。
"""
import os
import sqlite3
import sys

DB_NAME = os.environ.get("DB_NAME", "club_db")
CONN_ARGS = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "272727"),
    "charset": "utf8mb4",
}


def upgrade_mysql():
    try:
        import pymysql
    except ImportError:
        print("[MySQL] 未安装 PyMySQL，跳过")
        return
    try:
        conn = pymysql.connect(database=DB_NAME, **CONN_ARGS)
    except Exception as exc:
        print("[MySQL] 连接失败，跳过：%s" % exc)
        return

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'registration'",
                (DB_NAME,),
            )
            cols = [r[0] for r in cur.fetchall()]
            if not cols:
                print("[MySQL] 没有 registration 表，请先运行 init_db.py")
                return

            if "status" not in cols:
                cur.execute(
                    "ALTER TABLE registration ADD COLUMN status VARCHAR(10) "
                    "NOT NULL DEFAULT '待审批' COMMENT '审批状态：待审批/已通过/已拒绝' "
                    "AFTER remark"
                )
                cur.execute("UPDATE registration SET status = '已通过'")
                print("[MySQL] 已新增 status 字段，原有 %d 条报名标记为已通过"
                      % cur.rowcount)
            else:
                print("[MySQL] status 字段已存在")

            if "audit_time" not in cols:
                cur.execute(
                    "ALTER TABLE registration ADD COLUMN audit_time DATETIME "
                    "DEFAULT NULL COMMENT '审批时间' AFTER status"
                )
                cur.execute(
                    "UPDATE registration SET audit_time = reg_time "
                    "WHERE status = '已通过' AND audit_time IS NULL"
                )
                print("[MySQL] 已新增 audit_time 字段")
            else:
                print("[MySQL] audit_time 字段已存在")

            cur.execute(
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'registration' "
                "AND CONSTRAINT_TYPE = 'CHECK'",
                (DB_NAME,),
            )
            names = [r[0] for r in cur.fetchall()]
            if "chk_reg_status" not in names:
                cur.execute(
                    "ALTER TABLE registration ADD CONSTRAINT chk_reg_status "
                    "CHECK (status IN ('待审批', '已通过', '已拒绝'))"
                )
                print("[MySQL] 已新增 CHECK 约束 chk_reg_status")

            cur.execute("SELECT COUNT(*) FROM registration")
            total = cur.fetchone()[0]
            cur.execute("SELECT status, COUNT(*) FROM registration GROUP BY status")
            detail = ", ".join("%s %d" % (s, c) for s, c in cur.fetchall()) or "无数据"
        conn.commit()
        print("[MySQL] 升级完成，报名记录 %d 条（%s）" % (total, detail))
    except Exception as exc:
        conn.rollback()
        print("[MySQL] 升级失败：%s" % exc)
        sys.exit(1)
    finally:
        conn.close()


def upgrade_sqlite(path):
    if not os.path.exists(path):
        print("[SQLite] %s 不存在，跳过" % path)
        return
    conn = sqlite3.connect(path)
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(registration)").fetchall()]
        if not cols:
            print("[SQLite] 没有 registration 表，跳过")
            return
        if "status" not in cols:
            conn.execute("ALTER TABLE registration ADD COLUMN status TEXT NOT NULL "
                         "DEFAULT '待审批'")
            conn.execute("UPDATE registration SET status = '已通过'")
            print("[SQLite] 已补 status 字段，历史报名标记为已通过")
        if "audit_time" not in cols:
            conn.execute("ALTER TABLE registration ADD COLUMN audit_time DATETIME")
            conn.execute("UPDATE registration SET audit_time = reg_time "
                         "WHERE status = '已通过' AND audit_time IS NULL")
            print("[SQLite] 已补 audit_time 字段")
        conn.commit()
        rows = conn.execute("SELECT status, COUNT(*) FROM registration GROUP BY status").fetchall()
        print("[SQLite] 升级完成：%s" % (", ".join("%s %d" % (s, c) for s, c in rows) or "无数据"))
    except Exception as exc:
        conn.rollback()
        print("[SQLite] 升级失败：%s" % exc)
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    upgrade_mysql()
    upgrade_sqlite(os.path.join(base, "club_demo.db"))
    print("\n全部完成。启动系统后即可使用注册、报名审核、用户管理功能。")

# -*- coding: utf-8 -*-
"""
v3 升级脚本：给 user 表补学生档案字段（性别 / 年级 / 班级），保留所有已有数据
------------------------------------------------------------------------
用法：
    python upgrade_v3.py          # 升级 MySQL（club_db）
    python upgrade_v3.py          # 同时处理同目录的 club_demo.db（SQLite）
说明：
    老库跑这一个脚本即可，不要跑 init_db.py（会清库重建）。
"""
import os
import sqlite3
import sys

import pymysql

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE_DIR, "club_demo.db")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "272727"),
    "database": os.environ.get("DB_NAME", "club_db"),
    "charset": "utf8mb4",
}

NEW_COLUMNS = [
    ("gender", "VARCHAR(2) DEFAULT NULL COMMENT '性别：男/女'"),
    ("grade", "VARCHAR(10) DEFAULT NULL COMMENT '年级，如 2024'"),
    ("class_name", "VARCHAR(30) DEFAULT NULL COMMENT '班级，如 科241'"),
]


def upgrade_mysql():
    conn = pymysql.connect(**DB_CONFIG, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'user'",
                (DB_CONFIG["database"],),
            )
            have = {r["COLUMN_NAME"] for r in cur.fetchall()}
            for name, decl in NEW_COLUMNS:
                if name not in have:
                    cur.execute("ALTER TABLE `user` ADD COLUMN %s %s" % (name, decl))
                    print("MySQL  已添加列 %s" % name)
                else:
                    print("MySQL  列 %s 已存在" % name)

            # 有学号的老账号，按学号前 4 位补年级
            cur.execute(
                "UPDATE `user` SET grade = LEFT(student_no, 4) "
                "WHERE grade IS NULL AND student_no IS NOT NULL AND CHAR_LENGTH(student_no) >= 6"
            )
            print("MySQL  按学号补年级 %d 行" % cur.rowcount)
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT gender, grade, class_name FROM `user` LIMIT 1")
            print("MySQL  当前列：", [c[0] for c in cur.description])
    finally:
        conn.close()


def upgrade_sqlite():
    if not os.path.exists(SQLITE_PATH):
        print("SQLite 未找到 club_demo.db，跳过")
        return
    conn = sqlite3.connect(SQLITE_PATH)
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(`user`)").fetchall()]
        for name, _ in NEW_COLUMNS:
            if name not in cols:
                conn.execute("ALTER TABLE `user` ADD COLUMN %s TEXT" % name)
                print("SQLite 已添加列 %s" % name)
            else:
                print("SQLite 列 %s 已存在" % name)
        conn.execute(
            "UPDATE `user` SET grade = substr(student_no, 1, 4) "
            "WHERE grade IS NULL AND student_no IS NOT NULL AND length(student_no) >= 6"
        )
        conn.commit()
        print("SQLite 升级完成：", SQLITE_PATH)
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        upgrade_mysql()
    except Exception as exc:
        print("MySQL 升级失败：%s" % exc, file=sys.stderr)
    upgrade_sqlite()

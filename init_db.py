# -*- coding: utf-8 -*-
"""
初始化数据库：建库、建表、写入演示数据
=========================================
用法：python init_db.py
执行前先确认 app.py 里的数据库账号密码正确。
"""
import os
import sys

import pymysql

DB_NAME = os.environ.get("DB_NAME", "club_db")
CONN_ARGS = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "272727"),
    "charset": "utf8mb4",
}

# 演示账号密码统一为 123456（已用 werkzeug pbkdf2:sha256 哈希，可自行用 generate_password_hash 重新生成）
PWD_HASH = ("pbkdf2:sha256:1000000$KZHS7mKst4xXjY35$"
            "062aef00fd45b371949cc3f503c8411192463d917fc283ba9a6bfcd708cab8cb")

DDL = [
    # ---------- 用户表 ----------
    """
    CREATE TABLE IF NOT EXISTS `user` (
        id          INT          PRIMARY KEY AUTO_INCREMENT COMMENT '用户编号（主键）',
        username    VARCHAR(50)  NOT NULL UNIQUE            COMMENT '登录账号（唯一）',
        password    VARCHAR(200) NOT NULL                   COMMENT '密码（哈希存储）',
        role        VARCHAR(20)  NOT NULL                   COMMENT '角色：admin 管理员 / member 普通成员',
        name        VARCHAR(50)  NOT NULL                   COMMENT '真实姓名',
        student_no  VARCHAR(20)  DEFAULT NULL               COMMENT '学号',
        gender      VARCHAR(2)   DEFAULT NULL               COMMENT '性别：男/女',
        grade       VARCHAR(10)  DEFAULT NULL               COMMENT '年级，如 2024',
        class_name  VARCHAR(30)  DEFAULT NULL               COMMENT '班级，如 计科241',
        phone       VARCHAR(11)  DEFAULT NULL               COMMENT '联系电话',
        create_time DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
        CONSTRAINT chk_user_role CHECK (role IN ('admin', 'member')),
        CONSTRAINT chk_user_gender CHECK (gender IS NULL OR gender IN ('男', '女'))
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表'
    """,
    # ---------- 社团表 ----------
    """
    CREATE TABLE IF NOT EXISTS club (
        id             INT         PRIMARY KEY AUTO_INCREMENT COMMENT '社团编号（主键）',
        club_name      VARCHAR(50) NOT NULL UNIQUE            COMMENT '社团名称（唯一）',
        category       VARCHAR(30) NOT NULL                   COMMENT '社团类别：文艺/体育/科技/公益',
        leader         VARCHAR(20) NOT NULL                   COMMENT '负责人姓名',
        establish_date DATE        NOT NULL                   COMMENT '成立日期',
        description    VARCHAR(200) DEFAULT NULL              COMMENT '社团简介'
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='社团表'
    """,
    # ---------- 活动表（外键 1：club_id -> club.id） ----------
    """
    CREATE TABLE IF NOT EXISTS activity (
        id       INT          PRIMARY KEY AUTO_INCREMENT COMMENT '活动编号（主键）',
        club_id  INT          NOT NULL                   COMMENT '主办社团编号（外键）',
        title    VARCHAR(60)  NOT NULL                   COMMENT '活动名称',
        act_date DATE         NOT NULL                   COMMENT '活动日期',
        location VARCHAR(50)  NOT NULL                   COMMENT '活动地点',
        max_num  INT          NOT NULL                   COMMENT '人数上限',
        status   VARCHAR(10)  NOT NULL DEFAULT '报名中'  COMMENT '状态：报名中/已结束/已取消',
        detail   VARCHAR(200) DEFAULT NULL               COMMENT '活动说明',
        CONSTRAINT fk_activity_club FOREIGN KEY (club_id) REFERENCES club (id),
        CONSTRAINT chk_activity_max CHECK (max_num > 0),
        CONSTRAINT chk_activity_status CHECK (status IN ('报名中', '已结束', '已取消'))
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='活动表'
    """,
    # ---------- 报名记录表（外键 2、3） ----------
    """
    CREATE TABLE IF NOT EXISTS registration (
        id         INT          PRIMARY KEY AUTO_INCREMENT COMMENT '报名编号（主键）',
        act_id     INT          NOT NULL                   COMMENT '活动编号（外键）',
        user_id    INT          NOT NULL                   COMMENT '报名用户编号（外键）',
        reg_time   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '报名时间',
        remark     VARCHAR(200) DEFAULT NULL               COMMENT '备注',
        status     VARCHAR(10)  NOT NULL DEFAULT '待审批'  COMMENT '审批状态：待审批/已通过/已拒绝',
        audit_time DATETIME     DEFAULT NULL               COMMENT '审批时间',
        UNIQUE KEY uk_act_user (act_id, user_id),
        CONSTRAINT fk_reg_activity FOREIGN KEY (act_id)  REFERENCES activity (id),
        CONSTRAINT fk_reg_user     FOREIGN KEY (user_id) REFERENCES `user` (id),
        CONSTRAINT chk_reg_status  CHECK (status IN ('待审批', '已通过', '已拒绝'))
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='报名记录表'
    """,
]

DATA = [
    ("INSERT INTO `user` (username, password, role, name, student_no, gender, grade, class_name, phone) "
     "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
     [
         ("admin",  PWD_HASH, "admin",  "系统管理员", None,          None, None,   None,      "13800000000"),
         ("stu001", PWD_HASH, "member", "李诗雨",     "20241514110", "女", "2024", "计科241", "13800001111"),
         ("stu002", PWD_HASH, "member", "王浩然",     "20241514111", "男", "2024", "计科241", "13800002222"),
         ("stu003", PWD_HASH, "member", "赵雨桐",     "20241514112", "女", "2024", "计科242", "13800003333"),
     ]),
    ("INSERT INTO club (club_name, category, leader, establish_date, description) VALUES (%s,%s,%s,%s,%s)",
     [
         ("舞蹈协会",   "文艺", "李诗雨", "2022-09-10", "负责校园舞蹈排练与舞台演出活动"),
         ("编程技术社", "科技", "王浩然", "2021-10-05", "组织编程竞赛、技术分享与项目实践"),
         ("青年志愿者", "公益", "赵雨桐", "2020-03-12", "开展社区服务、义务维修与公益宣传"),
     ]),
    ("INSERT INTO activity (club_id, title, act_date, location, max_num, status, detail) VALUES (%s,%s,%s,%s,%s,%s,%s)",
     [
         (1, "迎新舞蹈专场",   "2026-12-28", "大学生活动中心礼堂", 200, "报名中", "年末迎新舞蹈汇报演出"),
         (1, "街舞体验公开课", "2027-01-08", "形体训练房 302",      60,  "报名中", "面向零基础同学的街舞体验课"),
         (2, "蓝桥杯赛前集训", "2027-01-12", "实验楼 A401",         40,  "报名中", "算法题型讲解与模拟训练"),
         (3, "公益义务维修日", "2026-12-25", "食堂门前广场",       100, "已结束", "免费维修同学们的小家电与自行车"),
         (2, "程序设计沙龙",   "2026-11-20", "图书馆报告厅",        80, "已结束", "优秀项目经验分享与交流"),
     ]),
    ("INSERT INTO registration (act_id, user_id, remark, status, audit_time) VALUES (%s,%s,%s,%s,%s)",
     [
         (1, 2, "希望参加开场舞", "已通过", "2026-12-20 09:00:00"),
         (1, 3, None,             "已通过", "2026-12-20 09:00:00"),
         (2, 4, "无舞蹈基础",     "待审批", None),
         (3, 3, "准备参加省赛",   "已通过", "2026-12-20 09:00:00"),
         (3, 4, None,             "已拒绝", "2026-12-20 09:00:00"),
         (4, 2, "负责现场登记",   "已通过", "2026-12-20 09:00:00"),
     ]),
]


def main():
    print("正在连接 MySQL ...")
    conn = pymysql.connect(**CONN_ARGS)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "CREATE DATABASE IF NOT EXISTS `%s` DEFAULT CHARACTER SET utf8mb4 "
                "COLLATE utf8mb4_general_ci" % DB_NAME
            )
            cur.execute("USE `%s`" % DB_NAME)

            # 按外键依赖顺序删除旧表
            for t in ("registration", "activity", "club", "`user`"):
                cur.execute("DROP TABLE IF EXISTS %s" % t)

            for sql in DDL:
                cur.execute(sql)
            print("建表完成：user / club / activity / registration")

            for sql, rows in DATA:
                cur.executemany(sql, rows)
            print("演示数据写入完成")

            cur.execute("SELECT COUNT(*) FROM `user`")
            print("用户数：", cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM activity")
            print("活动数：", cur.fetchone()[0])
        conn.commit()
    except Exception as exc:
        conn.rollback()
        print("初始化失败：", exc)
        sys.exit(1)
    finally:
        conn.close()

    print("\n初始化成功！演示账号（密码均为 123456）：")
    print("  管理员   admin  / 123456")
    print("  普通成员 stu001 / 123456")


if __name__ == "__main__":
    main()

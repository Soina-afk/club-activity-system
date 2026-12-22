-- =============================================================
-- 项目综合实训 2：校园社团活动管理系统
-- 数据库：MySQL 8.0    字符集：utf8mb4
-- 说明：本脚本用于提交材料 / 手动建库；也可直接运行 python init_db.py 自动初始化
-- 演示账号密码均为 123456（password 字段存的是 werkzeug pbkdf2 哈希）
-- =============================================================

CREATE DATABASE IF NOT EXISTS club_db
DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

USE club_db;

-- 按外键依赖顺序删除旧表
DROP TABLE IF EXISTS registration;
DROP TABLE IF EXISTS activity;
DROP TABLE IF EXISTS club;
DROP TABLE IF EXISTS `user`;

-- -------------------------------------------------------------
-- 表 1：user 用户表（管理员 / 普通成员）
-- -------------------------------------------------------------
CREATE TABLE `user` (
    id          INT          PRIMARY KEY AUTO_INCREMENT COMMENT '用户编号（主键）',
    username    VARCHAR(50)  NOT NULL UNIQUE            COMMENT '登录账号（唯一）',
    password    VARCHAR(200) NOT NULL                   COMMENT '密码（哈希存储）',
    role        VARCHAR(20)  NOT NULL                   COMMENT '角色：admin / member',
    name        VARCHAR(50)  NOT NULL                   COMMENT '真实姓名',
    student_no  VARCHAR(20)  DEFAULT NULL               COMMENT '学号',
    gender      VARCHAR(2)   DEFAULT NULL               COMMENT '性别：男/女',
    grade       VARCHAR(10)  DEFAULT NULL               COMMENT '年级，如 2024',
    class_name  VARCHAR(30)  DEFAULT NULL               COMMENT '班级，如 计科241',
    phone       VARCHAR(11)  DEFAULT NULL               COMMENT '联系电话',
    create_time DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
    CONSTRAINT chk_user_role CHECK (role IN ('admin', 'member')),
    CONSTRAINT chk_user_gender CHECK (gender IS NULL OR gender IN ('男', '女'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';

-- -------------------------------------------------------------
-- 表 2：club 社团表
-- -------------------------------------------------------------
CREATE TABLE club (
    id             INT         PRIMARY KEY AUTO_INCREMENT COMMENT '社团编号（主键）',
    club_name      VARCHAR(50) NOT NULL UNIQUE            COMMENT '社团名称（唯一）',
    category       VARCHAR(30) NOT NULL                   COMMENT '社团类别：文艺/体育/科技/公益',
    leader         VARCHAR(20) NOT NULL                   COMMENT '负责人姓名',
    establish_date DATE        NOT NULL                   COMMENT '成立日期',
    description    VARCHAR(200) DEFAULT NULL              COMMENT '社团简介'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='社团表';

-- -------------------------------------------------------------
-- 表 3：activity 活动表
-- 外键 1：club_id -> club.id
-- -------------------------------------------------------------
CREATE TABLE activity (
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='活动表';

-- -------------------------------------------------------------
-- 表 4：registration 报名记录表
-- 外键 2：act_id  -> activity.id
-- 外键 3：user_id -> user.id
-- 唯一约束：同一活动同一用户只能报名一次
-- -------------------------------------------------------------
CREATE TABLE registration (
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='报名记录表';

-- =============================================================
-- 演示数据
-- =============================================================
INSERT INTO `user` (username, password, role, name, student_no, gender, grade, class_name, phone) VALUES
('admin',  'pbkdf2:sha256:1000000$KZHS7mKst4xXjY35$062aef00fd45b371949cc3f503c8411192463d917fc283ba9a6bfcd708cab8cb', 'admin',  '系统管理员', NULL,          NULL, NULL,   NULL,      '13800000000'),
('stu001', 'pbkdf2:sha256:1000000$KZHS7mKst4xXjY35$062aef00fd45b371949cc3f503c8411192463d917fc283ba9a6bfcd708cab8cb', 'member', '李诗雨',     '20241514110', '女', '2024', '计科241', '13800001111'),
('stu002', 'pbkdf2:sha256:1000000$KZHS7mKst4xXjY35$062aef00fd45b371949cc3f503c8411192463d917fc283ba9a6bfcd708cab8cb', 'member', '王浩然',     '20241514111', '男', '2024', '计科241', '13800002222'),
('stu003', 'pbkdf2:sha256:1000000$KZHS7mKst4xXjY35$062aef00fd45b371949cc3f503c8411192463d917fc283ba9a6bfcd708cab8cb', 'member', '赵雨桐',     '20241514112', '女', '2024', '计科242', '13800003333');

INSERT INTO club (club_name, category, leader, establish_date, description) VALUES
('舞蹈协会',   '文艺', '李诗雨', '2022-09-10', '负责校园舞蹈排练与舞台演出活动'),
('编程技术社', '科技', '王浩然', '2021-10-05', '组织编程竞赛、技术分享与项目实践'),
('青年志愿者', '公益', '赵雨桐', '2020-03-12', '开展社区服务、义务维修与公益宣传');

INSERT INTO activity (club_id, title, act_date, location, max_num, status, detail) VALUES
(1, '迎新舞蹈专场',   '2026-12-28', '大学生活动中心礼堂', 200, '报名中', '年末迎新舞蹈汇报演出'),
(1, '街舞体验公开课', '2027-01-08', '形体训练房 302',      60,  '报名中', '面向零基础同学的街舞体验课'),
(2, '蓝桥杯赛前集训', '2027-01-12', '实验楼 A401',         40,  '报名中', '算法题型讲解与模拟训练'),
(3, '公益义务维修日', '2026-12-25', '食堂门前广场',       100, '已结束', '免费维修同学们的小家电与自行车'),
(2, '程序设计沙龙',   '2026-11-20', '图书馆报告厅',        80, '已结束', '优秀项目经验分享与交流');

INSERT INTO registration (act_id, user_id, remark, status, audit_time) VALUES
(1, 2, '希望参加开场舞', '已通过', NOW()),
(1, 3, NULL,             '已通过', NOW()),
(2, 4, '无舞蹈基础',     '待审批', NULL),
(3, 3, '准备参加省赛',   '已通过', NOW()),
(3, 4, NULL,             '已拒绝', NOW()),
(4, 2, '负责现场登记',   '已通过', NOW());

-- =============================================================
-- 验收用查询示例（可直接在 Navicat / 命令行执行）
-- =============================================================

-- 1. 多表连接：活动 + 社团
SELECT a.id, a.title, c.club_name, c.category, a.act_date, a.location, a.max_num, a.status
FROM activity a
INNER JOIN club c ON a.club_id = c.id;

-- 2. 三表连接：报名记录 + 活动 + 用户
SELECT r.id, u.name AS 报名人, u.student_no, a.title AS 活动, c.club_name AS 社团, r.reg_time
FROM registration r
INNER JOIN `user` u ON r.user_id = u.id
INNER JOIN activity a ON r.act_id = a.id
INNER JOIN club c ON a.club_id = c.id;

-- 3. 条件筛选：文艺类 + 报名中
SELECT a.title, c.club_name, a.act_date, a.location
FROM activity a
INNER JOIN club c ON a.club_id = c.id
WHERE c.category = '文艺' AND a.status = '报名中';

-- 4. 条件筛选：关键字模糊 + 日期范围
SELECT a.title, a.act_date, c.club_name
FROM activity a
INNER JOIN club c ON a.club_id = c.id
WHERE a.title LIKE '%集训%'
  AND a.act_date BETWEEN '2027-01-01' AND '2027-12-31';

-- 5. 聚合统计：按社团统计活动数与报名人数（只统计审批通过）
SELECT c.club_name, c.category,
       COUNT(DISTINCT a.id) AS 活动数,
       COUNT(CASE WHEN r.status = '已通过' THEN 1 END) AS 报名人数,
       COUNT(CASE WHEN r.status = '待审批' THEN 1 END) AS 待审批数
FROM club c
LEFT JOIN activity a     ON c.id = a.club_id
LEFT JOIN registration r ON a.id = r.act_id
GROUP BY c.id, c.club_name, c.category
ORDER BY 报名人数 DESC;

-- 6. 审批相关：查某活动的待审批报名（管理员审核页的数据来源）
SELECT r.id, u.name AS 报名人, u.student_no, a.title AS 活动, r.reg_time
FROM registration r
INNER JOIN `user` u   ON r.user_id = u.id
INNER JOIN activity a ON r.act_id = a.id
WHERE r.status = '待审批'
ORDER BY r.reg_time;

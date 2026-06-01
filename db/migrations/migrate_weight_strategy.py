# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : migrate_weight_strategy.py
# @Software: PyCharm

"""
数据库迁移脚本：添加 weight_strategy 字段
"""
import sys
from pathlib import Path
import pymysql

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.logger import get_logger

logger = get_logger(__name__)

# 数据库连接配置
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "XXX",
    "database": "perf_flow",
    "charset": "utf8mb4",
}


def migrate():
    """执行迁移"""
    connection = None
    try:
        logger.info("正在连接数据库...")
        connection = pymysql.connect(**DB_CONFIG)
        cursor = connection.cursor()

        # 检查字段是否已存在
        cursor.execute("""
            SELECT COUNT(*)
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = 'perf_flow'
            AND TABLE_NAME = 'test_runs'
            AND COLUMN_NAME = 'weight_strategy'
        """)
        exists = cursor.fetchone()[0] > 0

        if exists:
            logger.info("✅ weight_strategy 字段已存在，无需迁移")
            return True

        logger.info("正在添加 weight_strategy 字段...")

        # 添加字段
        cursor.execute("""
            ALTER TABLE test_runs
            ADD COLUMN weight_strategy VARCHAR(20) DEFAULT 'mixed'
            COMMENT '权重策略（uniform=统一权重, mixed=混合权重）'
            AFTER version_tag
        """)

        # 为已有数据设置默认值
        cursor.execute("""
            UPDATE test_runs
            SET weight_strategy = 'mixed'
            WHERE weight_strategy IS NULL
        """)

        # 添加索引
        cursor.execute("""
            ALTER TABLE test_runs
            ADD INDEX idx_weight_strategy (weight_strategy)
        """)

        connection.commit()
        logger.info("✅ 迁移完成：weight_strategy 字段已添加")
        return True

    except pymysql.Error as e:
        logger.error(f"迁移失败: {e}")
        if connection:
            connection.rollback()
        return False

    finally:
        if connection:
            connection.close()
            logger.info("数据库连接已关闭")


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("数据库迁移：添加 weight_strategy 字段")
    logger.info("=" * 60)

    if migrate():
        logger.info("=" * 60)
        logger.info("迁移成功！")
        logger.info("=" * 60)
    else:
        sys.exit(1)

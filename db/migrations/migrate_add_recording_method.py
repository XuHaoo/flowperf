# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : migrate_add_recording_method.py
# @Software: PyCharm

"""
数据库迁移：添加 recording_method 字段
"""
import sys
from pathlib import Path
import pymysql
from pymysql.cursors import DictCursor

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.logger import get_logger

logger = get_logger(__name__)

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "XXX",
    "database": "perf_flow",
    "charset": "utf8mb4",
}


def migrate():
    """添加 recording_method 字段"""
    connection = None
    try:
        logger.info("连接数据库...")
        connection = pymysql.connect(**DB_CONFIG, cursorclass=DictCursor)
        cursor = connection.cursor()

        # 检查字段是否已存在
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = 'perf_flow'
            AND TABLE_NAME = 'test_runs'
            AND COLUMN_NAME = 'recording_method'
        """)
        result = cursor.fetchone()

        if result['count'] > 0:
            logger.info("字段 recording_method 已存在，跳过迁移")
            return True

        # 添加字段
        logger.info("添加 recording_method 字段...")
        cursor.execute("""
            ALTER TABLE test_runs
            ADD COLUMN recording_method VARCHAR(20) COMMENT '录制方式（auto=自动登录录制, manual=手动录制）'
            AFTER weight_strategy
        """)

        # 添加索引
        logger.info("添加索引...")
        cursor.execute("""
            ALTER TABLE test_runs
            ADD INDEX idx_recording_method (recording_method)
        """)

        connection.commit()
        logger.info("✓ 迁移成功！")
        return True

    except pymysql.Error as e:
        logger.error(f"迁移失败: {e}")
        if connection:
            connection.rollback()
        return False

    finally:
        if connection:
            connection.close()


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("数据库迁移：添加 recording_method 字段")
    logger.info("=" * 60)

    if migrate():
        logger.info("=" * 60)
        logger.info("迁移完成！")
        logger.info("=" * 60)
    else:
        sys.exit(1)
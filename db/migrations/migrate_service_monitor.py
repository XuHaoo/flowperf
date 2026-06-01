# -*- coding: utf-8 -*-
# @Time    : 2026/05/12
# @Author  : xuhaoo
# @File    : migrate_service_monitor.py
# @Software: PyCharm

"""
数据库迁移脚本：添加服务监控指标表
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymysql

from utils.logger import get_logger

logger = get_logger(__name__)

# 数据库配置（与DBManager默认值保持一致）
DB_HOST = "localhost"
DB_PORT = 3306
DB_USER = "root"
DB_PASSWORD = "XXX"
DB_NAME = "perf_flow"

logger = get_logger(__name__)


def migrate():
    """执行数据库迁移"""
    try:
        connection = pymysql.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            charset="utf8mb4",
        )

        cursor = connection.cursor()

        # 创建服务监控指标表
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS service_monitor_metrics (
            id INT AUTO_INCREMENT PRIMARY KEY,
            run_id VARCHAR(50) COLLATE utf8mb4_unicode_ci NOT NULL,
            service_name VARCHAR(100) NOT NULL,
            metric_name VARCHAR(50) NOT NULL,
            timestamps TEXT NOT NULL COMMENT 'JSON array: timestamp list (milliseconds)',
            `values` TEXT NOT NULL COMMENT 'JSON array: metric value list',
            unit VARCHAR(20) DEFAULT '' COMMENT 'Unit (%, MB, KB/s, etc.)',
            namespace VARCHAR(100) DEFAULT NULL COMMENT 'K8s namespace',
            avg_value DECIMAL(10, 2) DEFAULT NULL COMMENT 'Average value',
            max_value DECIMAL(10, 2) DEFAULT NULL COMMENT 'Maximum value',
            min_value DECIMAL(10, 2) DEFAULT NULL COMMENT 'Minimum value',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_run_id (run_id),
            INDEX idx_service_name (service_name),
            INDEX idx_metric_name (metric_name),
            FOREIGN KEY (run_id) REFERENCES test_runs(run_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Service monitoring metrics table';
        """

        cursor.execute(create_table_sql)
        connection.commit()

        logger.info("Service monitoring metrics table created successfully")

        cursor.close()
        connection.close()

        return True

    except pymysql.Error as e:
        logger.error(f"Database migration failed: {e}")
        return False


if __name__ == "__main__":
    print("Starting database migration...")
    if migrate():
        print("Migration completed successfully")
    else:
        print("Migration failed")

# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : migrate_indexes.py
# @Software: PyCharm

"""
数据库索引迁移脚本
用途：为现有数据库添加性能优化索引
"""
import sys
from pathlib import Path
# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from db import DBManager
from utils.logger import get_logger

logger = get_logger(__name__)


def migrate_indexes():
    """执行索引迁移"""
    db = DBManager()

    logger.info("=" * 60)
    logger.info("开始执行数据库索引优化迁移")
    logger.info("=" * 60)

    # 读取 SQL 文件
    sql_file = Path(__file__).parent / "add_performance_indexes.sql"
    if not sql_file.exists():
        logger.error(f"SQL 文件不存在: {sql_file}")
        return False

    sql_content = sql_file.read_text(encoding="utf-8")

    # 分割 SQL 语句（按分号分割，忽略注释）
    statements = []
    for line in sql_content.split("\n"):
        line = line.strip()
        if line and not line.startswith("--"):
            statements.append(line)

    sql_text = " ".join(statements)
    sql_commands = [s.strip() for s in sql_text.split(";") if s.strip()]

    # 执行每条 SQL
    success_count = 0
    error_count = 0

    for i, sql in enumerate(sql_commands, 1):
        if not sql or sql.upper().startswith("USE"):
            continue

        try:
            logger.info(f"[{i}/{len(sql_commands)}] 执行: {sql[:80]}...")

            with db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(sql)

                # 如果是 SELECT 语句，显示结果
                if sql.strip().upper().startswith("SELECT"):
                    results = cursor.fetchall()
                    for row in results:
                        logger.info(f"  结果: {row}")

                # 如果是 SHOW 语句，显示索引信息
                if sql.strip().upper().startswith("SHOW"):
                    results = cursor.fetchall()
                    if results:
                        logger.info(f"  索引信息:")
                        for row in results:
                            logger.info(f"    {row}")

                conn.commit()
                success_count += 1
                logger.info(f"  ✅ 成功")

        except Exception as e:
            error_count += 1
            # 如果是索引已存在的错误，不算失败
            if "Duplicate key name" in str(e) or "already exists" in str(e):
                logger.info(f"  ⚠️  索引已存在，跳过")
                success_count += 1
                error_count -= 1
            else:
                logger.error(f"  ❌ 失败: {e}")

    logger.info("")
    logger.info("=" * 60)
    logger.info(f"迁移完成: 成功 {success_count} 条, 失败 {error_count} 条")
    logger.info("=" * 60)

    return error_count == 0


if __name__ == "__main__":
    try:
        success = migrate_indexes()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"迁移失败: {e}", exc_info=True)
        sys.exit(1)

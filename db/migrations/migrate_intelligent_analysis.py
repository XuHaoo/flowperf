# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : migrate_intelligent_analysis.py
# @Software: PyCharm

"""
智能分析功能数据库迁移脚本
添加性能基线、瓶颈检测和智能分析报告相关的表
"""
import sys
from pathlib import Path
# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from utils.file_utils import load_dotenv

load_dotenv()

from db import DBManager
from utils.logger import get_logger

logger = get_logger(__name__)


def migrate():
    """执行数据库迁移"""
    logger.info("开始执行智能分析功能数据库迁移...")

    db = DBManager()

    # 读取 SQL 文件
    sql_file = Path(__file__).parent / "migrate_intelligent_analysis.sql"
    if not sql_file.exists():
        logger.error(f"SQL 文件不存在: {sql_file}")
        return False

    with open(sql_file, "r", encoding="utf-8") as f:
        sql_content = f.read()

    # 分割 SQL 语句（按分号分割，但忽略注释中的分号）
    statements = []
    current_statement = []

    for line in sql_content.split("\n"):
        stripped = line.strip()

        # 跳过空行和注释
        if not stripped or stripped.startswith("--"):
            continue

        current_statement.append(line)

        # 如果行以分号结尾，表示一条语句结束
        if stripped.endswith(";"):
            statements.append("\n".join(current_statement))
            current_statement = []

    # 执行每条 SQL 语句
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()

            for i, statement in enumerate(statements, 1):
                if statement.strip():
                    try:
                        logger.info(f"执行语句 {i}/{len(statements)}...")
                        cursor.execute(statement)
                        conn.commit()
                    except Exception as e:
                        # 如果表已存在，忽略错误
                        if "already exists" in str(e).lower() or "duplicate" in str(e).lower():
                            logger.warning(f"表已存在，跳过: {e}")
                        else:
                            raise

        logger.info("")
        logger.info("=" * 60)
        logger.info("数据库迁移完成")
        logger.info("=" * 60)
        logger.info("")
        logger.info("已创建以下表:")
        logger.info("  - performance_baselines (性能基线表)")
        logger.info("  - bottleneck_detections (瓶颈检测结果表)")
        logger.info("  - intelligent_analysis_reports (智能分析报告表)")
        return True

    except Exception as e:
        logger.error(f"❌ 数据库迁移失败: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return False


if __name__ == "__main__":
    success = migrate()
    sys.exit(0 if success else 1)

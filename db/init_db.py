#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : init_db.py
# @Software: PyCharm

"""
数据库初始化脚本
执行此脚本将创建数据库和表结构
"""

import sys
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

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
    "charset": "utf8mb4",
}

DB_NAME = "perf_flow"


def init_database():
    """初始化数据库和表结构"""
    connection = None
    try:
        # 连接MySQL（不指定数据库）
        logger.info("正在连接MySQL服务器...")
        connection = pymysql.connect(
            host=DB_CONFIG["host"],
            port=DB_CONFIG["port"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            charset=DB_CONFIG["charset"],
            cursorclass=DictCursor,
        )

        cursor = connection.cursor()

        # 读取SQL脚本
        schema_file = Path(__file__).parent / "schema.sql"
        logger.info(f"读取SQL脚本: {schema_file}")

        with open(schema_file, "r", encoding="utf-8") as f:
            sql_script = f.read()

        # 分割并执行SQL语句（按分号分割，但要处理 USE 语句）
        statements = []
        current_statement = []

        for line in sql_script.split("\n"):
            line = line.strip()
            # 跳过注释和空行
            if not line or line.startswith("--"):
                continue

            current_statement.append(line)

            # 如果行以分号结尾，说明是一条完整语句
            if line.endswith(";"):
                stmt = " ".join(current_statement).strip()
                if stmt:
                    statements.append(stmt)
                current_statement = []

        # 处理最后可能没有分号的语句
        if current_statement:
            stmt = " ".join(current_statement).strip()
            if stmt:
                statements.append(stmt)

        # 执行SQL语句
        for statement in statements:
            if statement:
                try:
                    # 移除末尾的分号
                    statement = statement.rstrip(";")
                    cursor.execute(statement)
                    connection.commit()
                    logger.debug(f"执行SQL: {statement[:80]}...")
                except Exception as e:
                    logger.warning(f"SQL执行警告: {e}")
                    # 如果是 USE 语句失败，可能是数据库刚创建，重新连接
                    if "USE" in statement.upper():
                        connection.close()
                        connection = pymysql.connect(
                            host=DB_CONFIG["host"],
                            port=DB_CONFIG["port"],
                            user=DB_CONFIG["user"],
                            password=DB_CONFIG["password"],
                            database=DB_NAME,
                            charset=DB_CONFIG["charset"],
                            cursorclass=DictCursor,
                        )
                        cursor = connection.cursor()

        logger.info("数据库初始化成功！")

        # 验证表是否创建成功
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()

        logger.info(f"已创建的表: {[list(t.values())[0] for t in tables]}")

        return True

    except pymysql.Error as e:
        logger.error(f"数据库初始化失败: {e}")
        return False

    finally:
        if connection:
            connection.close()
            logger.info("数据库连接已关闭")


def check_connection():
    """检查数据库连接"""
    try:
        connection = pymysql.connect(
            host=DB_CONFIG["host"],
            port=DB_CONFIG["port"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            charset=DB_CONFIG["charset"],
        )
        connection.close()
        logger.info("数据库连接测试成功")
        return True
    except pymysql.Error as e:
        logger.error(f"数据库连接失败: {e}")
        return False


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("flowperf 数据库初始化工具")
    logger.info("=" * 60)

    # 检查连接
    if not check_connection():
        logger.error("请检查MySQL服务是否启动，以及连接配置是否正确")
        sys.exit(1)

    # 初始化数据库
    if init_database():
        logger.info("=" * 60)
        logger.info("数据库初始化完成！可以开始使用历史对比功能")
        logger.info("=" * 60)
    else:
        sys.exit(1)

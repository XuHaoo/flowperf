# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : logger.py
# @Software: PyCharm

"""
utils/logger.py

统一日志配置。
所有模块通过 get_logger(__name__) 获取 logger，
格式、级别统一在此控制。
"""

import logging
import sys
from pathlib import Path

# 日志文件路径（可选，设为 None 则只输出到控制台）
LOG_FILE: Path | None = None  # Path("perf_flow.log")

# 日志格式
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """
    获取统一格式的 Logger。

    Args:
        name:  模块名，建议传入 __name__
        level: 日志级别，默认 INFO

    Returns:
        logging.Logger
    """
    logger = logging.getLogger(name)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    logger.setLevel(level)
    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # 控制台输出（强制使用 UTF-8 编码以支持 emoji）
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    # 在 Windows 上强制使用 UTF-8 编码，避免 emoji 导致 UnicodeEncodeError
    if hasattr(console_handler.stream, 'reconfigure'):
        console_handler.stream.reconfigure(encoding='utf-8')
    logger.addHandler(console_handler)

    # 文件输出（可选）
    if LOG_FILE:
        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def logger():
    return None

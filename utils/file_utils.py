# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : file_utils.py
# @Software: PyCharm

"""
utils/file_utils.py

文件操作工具函数。
"""

import os
from datetime import datetime
from pathlib import Path


def ensure_dir(path: Path) -> Path:
    """确保目录存在，不存在则创建"""
    path.mkdir(parents=True, exist_ok=True)
    return path


def timestamped_filename(prefix: str, suffix: str) -> str:
    """
    生成带时间戳的文件名。

    示例：
        timestamped_filename("example", ".har")  →  "example_20240101_120000.har"
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{ts}{suffix}"


def latest_file(directory: Path, suffix: str) -> Path | None:
    """
    返回指定目录中最新修改的指定后缀文件。

    Args:
        directory: 查找目录
        suffix:    文件后缀，如 ".har"

    Returns:
        最新文件的 Path，不存在则返回 None
    """
    files = sorted(
        directory.glob(f"*{suffix}"),
        key=os.path.getmtime,
        reverse=True,
    )
    return files[0] if files else None


def load_dotenv(env_file: Path = Path(".env")) -> None:
    """
    简易 .env 加载器（不依赖 python-dotenv）。
    格式：KEY=VALUE，# 开头为注释，忽略空行。
    """
    if not env_file.exists():
        return
    with open(env_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)

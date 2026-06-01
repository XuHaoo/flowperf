# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : encoding_utils.py
# @Software: PyCharm

"""
utils/encoding_utils.py

文件编码自动探测工具。
Windows 下 Locust 生成的 CSV 可能是 GBK/GB2312，
Linux/Mac 通常是 UTF-8，统一在此探测避免硬编码。
"""

from pathlib import Path

from utils.logger import get_logger

logger = get_logger(__name__)

try:
    import chardet

    _HAS_CHARDET = True
except ImportError:
    _HAS_CHARDET = False


def detect_encoding(file_path: Path) -> str:
    """
    自动探测文件编码。
    优先用 chardet；不可用时按候选列表逐一尝试解码。

    Args:
        file_path: 要探测的文件路径

    Returns:
        编码名称字符串，如 'utf-8', 'gbk', 'latin-1'
    """
    raw = file_path.read_bytes()

    # 方式1：chardet 自动探测（最准确）
    if _HAS_CHARDET:
        result = chardet.detect(raw)
        enc = result.get("encoding") or "utf-8"
        conf = result.get("confidence", 0)
        logger.debug(f"chardet 探测: {file_path.name} → {enc}  置信度 {conf:.0%}")
        # 置信度太低时也继续用，兜底有 latin-1
        return enc

    # 方式2：候选列表逐一尝试
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb2312", "cp936", "latin-1"):
        try:
            raw.decode(enc)
            logger.debug(f"编码探测: {file_path.name} → {enc}")
            return enc
        except (UnicodeDecodeError, LookupError):
            continue

    return "latin-1"  # 永不报错的终极兜底


def read_text(file_path: Path) -> str:
    """
    自动探测编码后读取文本文件。
    errors='replace' 确保遇到无法解码的字节时不崩溃。
    """
    enc = detect_encoding(file_path)
    return file_path.read_text(encoding=enc, errors="replace")

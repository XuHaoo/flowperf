# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : __init__.py
# @Software: PyCharm

from utils.file_utils import ensure_dir, latest_file, load_dotenv, timestamped_filename
from utils.interactive_menu import InteractiveMenu, MenuResult
from utils.logger import get_logger

__all__ = [
    "get_logger",
    "ensure_dir",
    "timestamped_filename",
    "latest_file",
    "load_dotenv",
    "InteractiveMenu",
    "detect_encoding",
    "read_text_auto",
    "MenuResult",
]

from utils.encoding_utils import detect_encoding
from utils.encoding_utils import read_text as read_text_auto

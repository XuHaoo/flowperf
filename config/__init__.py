# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : __init__.py
# @Software: PyCharm

"""
config 包
对外暴露常用配置，方便其他模块一行导入。

示例：
    from config import settings
    from config.ignore_rules import should_ignore
"""

from config import settings
from config.ignore_rules import should_ignore

__all__ = ["settings", "should_ignore"]

# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : __init__.py
# @Software: PyCharm

"""Target 模块 - 目标网站抽象层"""
from recorder.targets.base_target import BaseTarget
from recorder.targets.backend_target import BackendTarget
from recorder.targets.portal_target import PortalTarget
__all__ = ["BaseTarget", "BackendTarget", "PortalTarget"]

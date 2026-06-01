# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : __init__.py
# @Software: PyCharm

# Auto-click module for automated navigation discovery and interaction
from recorder.auto_click.auto_click_engine import AutoClickEngine
from recorder.auto_click.selector_registry import SelectorRegistry
from recorder.auto_click.element_finder import ElementFinder
from recorder.auto_click.state_manager import StateManager, ClickableElement, ClickRecord
from recorder.auto_click.hover_handler import HoverHandler
from recorder.auto_click.click_tracker import ClickTracker
from recorder.auto_click.dfs_click_strategy import DFSClickStrategy
from recorder.auto_click.safety_checker import SafetyChecker

__all__ = [
    'AutoClickEngine',
    'SelectorRegistry',
    'ElementFinder',
    'StateManager',
    'ClickableElement',
    'ClickRecord',
    'HoverHandler',
    'ClickTracker',
    'DFSClickStrategy',
    'SafetyChecker',
]

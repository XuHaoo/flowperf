# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : element_finder.py
# @Software: PyCharm

"""Element Finder for Auto-Click Engine
Discovers clickable elements in specified regions (top_nav/left_menu/page_tab).
Uses multiple strategies with adaptive ranking.
"""
from playwright.async_api import Page
from typing import List
from pathlib import Path
from recorder.auto_click.selector_registry import SelectorRegistry
from recorder.auto_click.state_manager import ClickableElement
from recorder.auto_click.strategy_manager import StrategyManager
from recorder.auto_click.selector_strategy import SelectorStrategy
from recorder.auto_click.text_strategy import TextBasedStrategy
from recorder.auto_click.role_strategy import RoleBasedStrategy
from recorder.auto_click.generic_text_strategy import GenericTextStrategy
from utils.logger import get_logger

logger = get_logger(__name__)


class ElementFinder:
    """Discovers clickable elements using multiple adaptive strategies"""

    def __init__(self, page: Page, registry: SelectorRegistry, stats_file: Path = None, pattern_applier = None):
        """Initialize ElementFinder

        Args:
            page: Playwright Page object
            registry: SelectorRegistry for getting region selectors
            stats_file: Path to save/load strategy statistics (optional)
            pattern_applier: PatternApplier for applying learned patterns (optional)
        """
        self.page = page
        self.registry = registry
        self.pattern_applier = pattern_applier

        # Initialize strategies (order matters for initial attempts)
        strategies = [
            SelectorStrategy(registry),      # Try CSS selectors first (fastest)
            RoleBasedStrategy(),             # Then ARIA roles (semantic)
            TextBasedStrategy(),             # Known menu texts (reliable for main menus)
            GenericTextStrategy()            # Generic text search (catches everything)
        ]

        # Initialize strategy manager
        self.strategy_manager = StrategyManager(strategies, stats_file)

    async def find_elements_in_region(
        self,
        region: str
    ) -> List[ClickableElement]:
        """Find all clickable elements in specified region using multiple strategies

        Args:
            region: Region name (top_nav/left_menu/page_tab)

        Returns:
            List of ClickableElement objects
        """
        logger.info(f"🔍 开始扫描区域: [{region}]")

        # 如果有学习结果，添加增强选择器
        if self.pattern_applier:
            enhanced_selectors = self.pattern_applier.get_enhanced_selectors(region)
            if enhanced_selectors:
                logger.info(f"🎓 应用学习结果: 添加 {len(enhanced_selectors)} 个增强选择器")
                # 临时添加到registry（不修改原配置）
                for selector in enhanced_selectors:
                    self.registry.add_temp_selector(region, selector)

        # Use strategy manager to find elements
        elements = await self.strategy_manager.find_elements(self.page, region)

        logger.info(f"✅ 区域 [{region}] 扫描完成: 找到 {len(elements)} 个可点击元素")

        # Log strategy stats
        logger.debug(self.strategy_manager.get_stats_summary())

        return elements
# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : text_strategy.py
# @Software: PyCharm

"""Text-based strategy - finds elements by known menu text"""
from typing import List
from playwright.async_api import Page, Locator
from recorder.auto_click.strategy_base import FindStrategy
from recorder.auto_click.state_manager import ClickableElement
from recorder.auto_click.safety_checker import SafetyChecker
from recorder.auto_click.hover_handler import HoverHandler
from utils.logger import get_logger
logger = get_logger(__name__)


class TextBasedStrategy(FindStrategy):
    """Find elements by searching for known menu text"""

    # Known menu texts by region
    KNOWN_MENUS = {
        "top_nav": [
            "首页",
            "资源管理",
            "内容管理",
            "用户管理",
            "业务操作",
            "订单管理",
            "运营中心",
            "媒体中心",
            "数据分析",
            "系统设置",
            "个人中心"
        ],
        "left_menu": [
            "我的资源",
            "团队资源",
            "分类列表",
            "全部资源",
            "资源看板",
            "资源排名",
            "数据统计",
            "权限管理"
        ],
        "page_tab": [
            "每日任务",
            "统计数据",
            "业务机会",
            "模块D",
            "资源排名",
            "资源看板"
        ]
    }

    def __init__(self):
        super().__init__("文本搜索策略")
        self.hover_handler = HoverHandler()

    async def find_elements(
        self,
        page: Page,
        region: str,
        **kwargs
    ) -> List[ClickableElement]:
        """Find elements by searching for known menu text

        Args:
            page: Playwright Page object
            region: Region name
            **kwargs: Not used

        Returns:
            List of ClickableElement objects
        """
        known_texts = self.KNOWN_MENUS.get(region, [])

        if not known_texts:
            logger.debug(f"  [{self.name}] 区域 [{region}] 无已知菜单文本")
            return []

        logger.debug(f"  [{self.name}] 搜索 {len(known_texts)} 个已知菜单文本")

        all_elements = []
        found_texts = []

        for menu_text in known_texts:
            try:
                # Search for exact text match
                locator = page.locator(f"text={menu_text}").first

                if await locator.count() == 0:
                    continue

                # Check if visible
                if not await self._is_visible(locator):
                    continue

                # Extract element info
                element = await self._extract_element_info(
                    locator,
                    f"text={menu_text}",
                    region
                )

                # Filter blacklist
                if not SafetyChecker.is_safe_to_click(element):
                    continue

                all_elements.append(element)
                found_texts.append(menu_text)

            except Exception as e:
                logger.debug(f"  [{self.name}] 搜索 '{menu_text}' 失败: {e}")
                continue

        if found_texts:
            logger.debug(f"  [{self.name}] 找到 {len(all_elements)} 个元素: {', '.join(found_texts)}")
        else:
            logger.debug(f"  [{self.name}] 未找到任何已知菜单")

        return all_elements

    async def _is_visible(self, locator: Locator) -> bool:
        """Check if element is visible"""
        try:
            return await locator.is_visible()
        except Exception:
            return False

    async def _extract_element_info(
        self,
        locator: Locator,
        selector: str,
        region: str
    ) -> ClickableElement:
        """Extract element information"""
        text = await locator.text_content() or ""
        href = await locator.get_attribute('href') or ""
        aria_label = await locator.get_attribute('aria-label') or ""
        needs_hover = await self.hover_handler.needs_hover(locator)

        return ClickableElement(
            text=text,
            region=region,
            selector=selector,
            locator=locator,
            needs_hover=needs_hover,
            aria_label=aria_label,
            href=href
        )
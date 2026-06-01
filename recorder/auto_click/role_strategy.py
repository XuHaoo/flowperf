# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : role_strategy.py
# @Software: PyCharm

"""Role-based strategy - finds elements by ARIA roles and navigation attributes"""
from typing import List
from playwright.async_api import Page, Locator
from recorder.auto_click.strategy_base import FindStrategy
from recorder.auto_click.state_manager import ClickableElement
from recorder.auto_click.safety_checker import SafetyChecker
from recorder.auto_click.hover_handler import HoverHandler
from utils.logger import get_logger
logger = get_logger(__name__)


class RoleBasedStrategy(FindStrategy):
    """Find elements by ARIA roles and semantic HTML"""

    # Role selectors by region
    ROLE_SELECTORS = {
        "top_nav": [
            '[role="navigation"] a',
            '[role="menubar"] [role="menuitem"]',
            'nav[role="navigation"] a',
            'header nav a',
            '[aria-label*="导航"] a',
            '[aria-label*="菜单"] a'
        ],
        "left_menu": [
            '[role="menu"] [role="menuitem"]',
            'aside[role="complementary"] a',
            '[role="navigation"] [role="menuitem"]',
            '[aria-label*="侧边"] a',
            '[aria-label*="菜单"] a'
        ],
        "page_tab": [
            '[role="tablist"] [role="tab"]',
            '[role="tab"]',
            '[aria-label*="标签"] [role="tab"]'
        ]
    }

    def __init__(self):
        super().__init__("角色属性策略")
        self.hover_handler = HoverHandler()

    async def find_elements(
        self,
        page: Page,
        region: str,
        **kwargs
    ) -> List[ClickableElement]:
        """Find elements by ARIA roles and semantic attributes

        Args:
            page: Playwright Page object
            region: Region name
            **kwargs: Not used

        Returns:
            List of ClickableElement objects
        """
        role_selectors = self.ROLE_SELECTORS.get(region, [])

        if not role_selectors:
            logger.debug(f"  [{self.name}] 区域 [{region}] 无角色选择器")
            return []

        logger.debug(f"  [{self.name}] 尝试 {len(role_selectors)} 个角色选择器")

        all_elements = []

        for selector in role_selectors:
            try:
                locator = page.locator(selector)
                elements = await locator.all()

                for element_locator in elements:
                    # Check if visible
                    if not await self._is_visible(element_locator):
                        continue

                    # Extract element info
                    element = await self._extract_element_info(
                        element_locator,
                        selector,
                        region
                    )

                    # Filter blacklist
                    if not SafetyChecker.is_safe_to_click(element):
                        continue

                    # Filter empty text (likely icons)
                    if not element.text.strip() and not element.aria_label:
                        continue

                    all_elements.append(element)

            except Exception as e:
                logger.debug(f"  [{self.name}] 选择器 '{selector}' 失败: {e}")
                continue

        logger.debug(f"  [{self.name}] 找到 {len(all_elements)} 个元素")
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
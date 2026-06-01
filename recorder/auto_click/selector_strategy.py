# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : selector_strategy.py
# @Software: PyCharm

"""CSS Selector based strategy - uses container + item selectors"""
from typing import List
from playwright.async_api import Page, Locator
from recorder.auto_click.strategy_base import FindStrategy
from recorder.auto_click.state_manager import ClickableElement
from recorder.auto_click.selector_registry import SelectorRegistry
from recorder.auto_click.safety_checker import SafetyChecker
from recorder.auto_click.hover_handler import HoverHandler
from utils.logger import get_logger
logger = get_logger(__name__)


class SelectorStrategy(FindStrategy):
    """Find elements using CSS selectors from config"""

    def __init__(self, registry: SelectorRegistry):
        super().__init__("CSS选择器策略")
        self.registry = registry
        self.hover_handler = HoverHandler()

    async def find_elements(
        self,
        page: Page,
        region: str,
        **kwargs
    ) -> List[ClickableElement]:
        """Find elements using CSS selectors

        Args:
            page: Playwright Page object
            region: Region name
            **kwargs: Not used

        Returns:
            List of ClickableElement objects
        """
        # Get container and item selectors
        container_selector, item_selectors = self.registry.get_selectors_for_region(region)

        if not item_selectors:
            logger.debug(f"  [{self.name}] 区域 [{region}] 无选择器配置")
            return []

        logger.debug(f"  [{self.name}] 容器: {container_selector or '(全局)'}, 元素选择器: {len(item_selectors)}个")

        # Find container
        if container_selector:
            try:
                container_locator = page.locator(container_selector).first
                if not await container_locator.count():
                    logger.debug(f"  [{self.name}] 未找到容器: [{container_selector}]")
                    return []
            except Exception as e:
                logger.debug(f"  [{self.name}] 容器定位失败: {e}")
                return []
        else:
            container_locator = page.locator('body')

        # Find items within container
        all_elements = []

        for item_selector in item_selectors:
            try:
                locator = container_locator.locator(item_selector)
                elements = await locator.all()

                for element_locator in elements:
                    # Extract element info
                    element = await self._extract_element_info(
                        element_locator,
                        item_selector,
                        region
                    )

                    # Filter blacklist
                    if not SafetyChecker.is_safe_to_click(element):
                        continue

                    # Filter invisible
                    if not await self._is_visible(element_locator):
                        continue

                    all_elements.append(element)

            except Exception:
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
# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : generic_text_strategy.py
# @Software: PyCharm

"""Generic text strategy - finds all clickable elements with meaningful text"""
from typing import List
import re
from playwright.async_api import Page, Locator
from recorder.auto_click.strategy_base import FindStrategy
from recorder.auto_click.state_manager import ClickableElement
from recorder.auto_click.safety_checker import SafetyChecker
from recorder.auto_click.hover_handler import HoverHandler
from utils.logger import get_logger
logger = get_logger(__name__)


class GenericTextStrategy(FindStrategy):
    """Find all clickable elements with meaningful Chinese text in region"""

    # Region-specific container hints
    REGION_CONTAINERS = {
        "top_nav": ["nav", "header", "[class*='nav']", "[class*='header']", "[class*='top']"],
        "left_menu": ["aside", "[class*='sidebar']", "[class*='menu']", "[class*='sider']", "[class*='left']"],
        "page_tab": ["[role='tablist']", "[class*='tab']", "[class*='tabs']"]
    }

    def __init__(self):
        super().__init__("通用文本策略")
        self.hover_handler = HoverHandler()

    async def find_elements(
        self,
        page: Page,
        region: str,
        **kwargs
    ) -> List[ClickableElement]:
        """Find all clickable elements with meaningful text in region

        Strategy:
        1. Search in region-specific containers
        2. Find all links/buttons with Chinese text
        3. Filter by text length (2-20 chars)
        4. Filter invisible/blacklisted

        Args:
            page: Playwright Page object
            region: Region name
            **kwargs: Not used

        Returns:
            List of ClickableElement objects
        """
        containers = self.REGION_CONTAINERS.get(region, [])

        if not containers:
            logger.debug(f"  [{self.name}] 区域 [{region}] 无容器配置")
            return []

        logger.debug(f"  [{self.name}] 在 {len(containers)} 个容器中搜索所有可点击元素")

        all_elements = []
        seen_texts = set()

        # Try each container
        for container_selector in containers:
            try:
                container = page.locator(container_selector).first
                if not await container.count():
                    continue

                # Find all clickable elements in container
                # Try multiple clickable selectors
                clickable_selectors = [
                    "a",
                    "button",
                    "[role='menuitem']",
                    "[role='tab']",
                    "[role='button']",
                    "[onclick]",
                    "[class*='menu']",
                    "[class*='item']"
                ]

                for selector in clickable_selectors:
                    try:
                        locator = container.locator(selector)
                        elements = await locator.all()

                        for element_locator in elements:
                            # Get text
                            text = await element_locator.text_content() or ""
                            text = text.strip()

                            # Filter: must have Chinese text, reasonable length
                            if not self._is_valid_menu_text(text):
                                continue

                            # Deduplicate by text
                            if text in seen_texts:
                                continue

                            # Check visible
                            if not await self._is_visible(element_locator):
                                continue

                            # Extract element info
                            element = await self._extract_element_info(
                                element_locator,
                                f"{container_selector} {selector}",
                                region
                            )

                            # Filter blacklist
                            if not SafetyChecker.is_safe_to_click(element):
                                continue

                            all_elements.append(element)
                            seen_texts.add(text)

                    except Exception:
                        continue

            except Exception as e:
                logger.debug(f"  [{self.name}] 容器 '{container_selector}' 失败: {e}")
                continue

        logger.debug(f"  [{self.name}] 找到 {len(all_elements)} 个元素")
        if all_elements:
            sample = [e.text for e in all_elements[:5]]
            logger.debug(f"  [{self.name}] 示例: {', '.join(sample)}")

        return all_elements

    def _is_valid_menu_text(self, text: str) -> bool:
        """Check if text looks like a menu item

        Args:
            text: Text content

        Returns:
            True if valid menu text
        """
        if not text:
            return False

        # Must contain Chinese characters
        if not re.search(r'[一-鿿]', text):
            return False

        # Length check (2-20 chars, excluding whitespace)
        clean_text = re.sub(r'\s+', '', text)
        if len(clean_text) < 2 or len(clean_text) > 20:
            return False

        # Exclude common noise patterns
        noise_patterns = [
            r'^\d+$',  # Pure numbers
            r'^[a-zA-Z]+$',  # Pure English
            r'^\s*$',  # Whitespace only
        ]

        for pattern in noise_patterns:
            if re.match(pattern, text):
                return False

        return True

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
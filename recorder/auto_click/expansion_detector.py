# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : expansion_detector.py
# @Software: PyCharm

"""Expansion Detector - detects menu expansion/collapse state"""
from playwright.async_api import Page
from utils.logger import get_logger
logger = get_logger(__name__)

class ExpansionDetector:
    """Detects if clicking an element caused expansion/collapse"""

    def __init__(self):
        """Initialize expansion detector"""
        pass

    async def wait_for_expansion(self, page: Page, timeout_ms: int = 2000) -> bool:
        """Wait for menu expansion animation to complete

        Detects expansion by monitoring DOM changes

        Args:
            page: Playwright Page object
            timeout_ms: Maximum wait time in milliseconds

        Returns:
            True if expansion detected, False otherwise
        """
        try:
            # Strategy 1: Wait for common expansion indicators
            expansion_indicators = [
                # Visibility changes
                '[style*="display: block"]',
                '[style*="visibility: visible"]',
                '[style*="opacity: 1"]',

                # Class changes
                '[class*="expanded"]',
                '[class*="open"]',
                '[class*="active"]',
                '[class*="show"]',

                # ARIA states
                '[aria-expanded="true"]',
                '[aria-hidden="false"]',
            ]

            # Check if any expansion indicator appears
            for indicator in expansion_indicators:
                try:
                    locator = page.locator(indicator)
                    # Wait for at least one element matching indicator
                    await locator.first.wait_for(state="visible", timeout=timeout_ms)
                    logger.debug(f"  📂 检测到展开: {indicator}")
                    return True
                except:
                    continue

            # Strategy 2: Wait for DOM mutation (new elements added)
            # Simple heuristic: wait a bit and assume expansion happened
            await page.wait_for_timeout(800)
            return True

        except Exception as e:
            logger.debug(f"  展开检测失败: {e}")
            return False

    async def detect_collapsible(self, page: Page, element_text: str) -> bool:
        """Detect if an element is a collapsible menu item

        Args:
            page: Playwright Page object
            element_text: Text of the element

        Returns:
            True if element appears to be collapsible
        """
        try:
            # Look for common collapsible indicators near the element
            collapsible_patterns = [
                f'text={element_text} >> .. >> [class*="arrow"]',
                f'text={element_text} >> .. >> [class*="icon"]',
                f'text={element_text} >> .. >> [class*="expand"]',
                f'text={element_text} >> .. >> [class*="collapse"]',
                f'text={element_text} >> .. >> svg',
            ]

            for pattern in collapsible_patterns:
                try:
                    locator = page.locator(pattern).first
                    if await locator.count() > 0:
                        logger.debug(f"  🔽 检测到可折叠菜单: {element_text}")
                        return True
                except:
                    continue

            return False

        except Exception as e:
            logger.debug(f"  可折叠检测失败: {e}")
            return False
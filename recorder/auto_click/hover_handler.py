# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : hover_handler.py
# @Software: PyCharm

"""Hover预处理器，按需展开隐藏菜单
检测需要Hover展开的下拉菜单（如aria-haspopup），执行Hover并等待展开。
"""
from playwright.async_api import Locator, TimeoutError as PlaywrightTimeoutError

class HoverHandler:
    """Hover预处理器，按需展开隐藏菜单"""

    HOVER_INDICATORS = [
        'aria-haspopup',
        'data-toggle',
        'aria-expanded'
    ]

    async def needs_hover(self, locator: Locator) -> bool:
        """判断元素是否需要Hover

        检查条件：
        - aria-haspopup="true"
        - aria-expanded="false"
        - data-toggle包含"dropdown"

        Args:
            locator: Playwright Locator对象

        Returns:
            True表示需要Hover
        """
        # Check aria-haspopup
        aria_haspopup = await locator.get_attribute('aria-haspopup')
        if aria_haspopup == 'true':
            # If aria-expanded is true, already expanded
            aria_expanded = await locator.get_attribute('aria-expanded')
            if aria_expanded == 'true':
                return False
            return True

        # Check aria-expanded="false"
        aria_expanded = await locator.get_attribute('aria-expanded')
        if aria_expanded == 'false':
            return True

        # Check data-toggle contains "dropdown"
        data_toggle = await locator.get_attribute('data-toggle')
        if data_toggle and 'dropdown' in data_toggle:
            return True

        return False

    async def hover_and_wait(
        self,
        locator: Locator,
        wait_ms: int = 300
    ) -> bool:
        """Hover并等待子菜单出现

        流程：
        1. 执行hover（超时2秒）
        2. 等待wait_ms毫秒
        3. 检查aria-expanded是否变为true
        4. 如果Hover无效，尝试点击展开

        Args:
            locator: Playwright Locator对象
            wait_ms: 等待时间（毫秒）

        Returns:
            True表示展开成功
        """
        try:
            # Step 1: Execute hover with 2s timeout
            await locator.hover(timeout=2000)

            # Step 2: Wait for specified time
            await locator.page.wait_for_timeout(wait_ms)

            # Step 3: Check if aria-expanded changed to true
            aria_expanded = await locator.get_attribute('aria-expanded')

            # If no aria-expanded attribute, assume hover succeeded
            if aria_expanded is None:
                return True

            # If expanded, success
            if aria_expanded == 'true':
                return True

            # Step 4: Hover didn't work, try clicking
            try:
                await locator.click(timeout=2000)
                await locator.page.wait_for_timeout(wait_ms)

                # Check again after click
                aria_expanded = await locator.get_attribute('aria-expanded')
                if aria_expanded is None or aria_expanded == 'true':
                    return True

                return False

            except PlaywrightTimeoutError:
                return False

        except PlaywrightTimeoutError:
            return False
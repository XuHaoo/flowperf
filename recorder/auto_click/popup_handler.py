# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : popup_handler.py
# @Software: PyCharm

"""Popup Handler - detects and closes popups/modals automatically"""
from playwright.async_api import Page
from utils.logger import get_logger
logger = get_logger(__name__)

class PopupHandler:
    """Handles automatic popup/modal detection and closing"""

    # Common popup close button selectors
    CLOSE_SELECTORS = [
        # X button patterns (most common)
        '[class*="close"]',
        '[class*="Close"]',
        '[class*="CLOSE"]',

        # ARIA labels
        '[aria-label*="关闭"]',
        '[aria-label*="close"]',
        '[aria-label*="Close"]',
        '[title*="关闭"]',
        '[title*="close"]',

        # Icon patterns
        '.icon-close',
        '.icon-x',
        '[class*="icon"][class*="close"]',
        'i[class*="close"]',
        'svg[class*="close"]',

        # Button patterns with text
        'button:has-text("关闭")',
        'button:has-text("取消")',
        'button:has-text("确定")',
        'button:has-text("知道了")',
        'button:has-text("我知道了")',
        'button:has-text("×")',
        'button:has-text("✕")',
        'a:has-text("关闭")',
        'a:has-text("×")',

        # Button with class patterns
        'button[class*="close"]',
        'button[class*="Close"]',
        'button[class*="cancel"]',
        'button[class*="Cancel"]',

        # Modal/Dialog/Popup specific
        '[class*="modal"] [class*="close"]',
        '[class*="Modal"] [class*="close"]',
        '[class*="dialog"] [class*="close"]',
        '[class*="Dialog"] [class*="close"]',
        '[class*="popup"] [class*="close"]',
        '[class*="Popup"] [class*="close"]',
        '[class*="overlay"] [class*="close"]',

        # Ant Design patterns
        '.ant-modal-close',
        '.ant-modal-close-x',
        '.ant-notification-close',
        '.ant-notification-close-x',
        '.ant-message-close',
        '.ant-drawer-close',

        # Element UI patterns
        '.el-dialog__close',
        '.el-dialog__headerbtn',
        '.el-message-box__close',
        '.el-notification__closeBtn',
        '.el-drawer__close-btn',

        # iView patterns
        '.ivu-modal-close',
        '.ivu-drawer-close',

        # Generic close button positions (top-right corner)
        '[style*="position"][style*="absolute"][style*="right"][style*="top"]',
    ]

    # Overlay/mask selectors (click to close)
    OVERLAY_SELECTORS = [
        '[class*="mask"]',
        '[class*="Mask"]',
        '[class*="overlay"]',
        '[class*="Overlay"]',
        '[class*="backdrop"]',
        '[class*="Backdrop"]',
        '.ant-modal-mask',
        '.el-dialog__wrapper',
        '.ivu-modal-mask',
    ]

    def __init__(self):
        """Initialize popup handler"""
        pass

    async def check_and_close_popup(self, page: Page) -> bool:
        """Check for popup and try to close it

        Args:
            page: Playwright Page object

        Returns:
            True if popup was found and closed, False otherwise
        """
        # Strategy 1: Try close buttons
        for selector in self.CLOSE_SELECTORS:
            try:
                locator = page.locator(selector).first

                if await locator.count() == 0:
                    continue

                if not await locator.is_visible():
                    continue

                logger.info(f"🔔 检测到弹窗关闭按钮 (选择器: {selector})")
                await locator.click(timeout=3000)
                await page.wait_for_timeout(500)
                logger.info(f"✅ 弹窗已关闭")
                return True

            except Exception as e:
                logger.debug(f"  关闭选择器 '{selector}' 失败: {e}")
                continue

        # Strategy 2: Try ESC key (only if modal detected)
        try:
            # First check if there's actually a modal/dialog visible
            modal_detected = False
            for check_selector in ['.ant-modal', '.el-dialog', '[class*="modal"]', '[class*="dialog"]', '[class*="popup"]']:
                try:
                    locator = page.locator(check_selector).first
                    if await locator.count() > 0 and await locator.is_visible():
                        modal_detected = True
                        break
                except:
                    pass

            if modal_detected:
                logger.info("🔔 检测到弹窗，尝试按ESC键关闭...")
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(500)

                # Check if popup is gone
                modal_gone = True
                for check_selector in ['.ant-modal', '.el-dialog', '[class*="modal"]', '[class*="dialog"]']:
                    try:
                        locator = page.locator(check_selector).first
                        if await locator.count() > 0 and await locator.is_visible():
                            modal_gone = False
                            break
                    except:
                        pass

                if modal_gone:
                    logger.info(f"✅ 弹窗已通过ESC键关闭")
                    return True

        except Exception as e:
            logger.debug(f"  ESC键关闭失败: {e}")

        # Strategy 3: Try clicking overlay/mask
        for selector in self.OVERLAY_SELECTORS:
            try:
                locator = page.locator(selector).first

                if await locator.count() == 0:
                    continue

                if not await locator.is_visible():
                    continue

                logger.info(f"🔔 检测到弹窗遮罩层，尝试点击关闭 (选择器: {selector})")

                # Click on the overlay (not the modal content)
                await locator.click(timeout=3000, force=True)
                await page.wait_for_timeout(500)
                logger.info(f"✅ 弹窗已通过遮罩层关闭")
                return True

            except Exception as e:
                logger.debug(f"  遮罩层点击 '{selector}' 失败: {e}")
                continue

        return False

    async def close_all_popups(self, page: Page, max_attempts: int = 5) -> int:
        """Try to close all popups (some pages have multiple)

        Args:
            page: Playwright Page object
            max_attempts: Maximum number of close attempts

        Returns:
            Number of popups closed
        """
        closed_count = 0

        for attempt in range(max_attempts):
            if await self.check_and_close_popup(page):
                closed_count += 1
                # Wait a bit before checking for next popup
                await page.wait_for_timeout(800)
            else:
                # No more popups found
                break

        if closed_count > 0:
            logger.info(f"✅ 共关闭 {closed_count} 个弹窗")

        return closed_count
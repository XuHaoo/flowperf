# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : login_handler.py
# @Software: PyCharm


from typing import Optional

from playwright.async_api import Locator, Page

from utils.logger import get_logger

logger = get_logger(__name__)

# ====================== 选择器 ======================
USERNAME_SELECTORS = [
    'input[placeholder*="账号"]',
    'input[placeholder*="用户名"]',
    'input[placeholder*="手机号"]',
    'input[placeholder*="请输入账号"]',
    'input[name="username"]',
    'input[name="account"]',
    'input[name="loginName"]',
    'input[id*="username"]',
    'input[id*="account"]',
    'input[type="text"]:first-of-type',
]

PASSWORD_SELECTORS = [
    'input[type="password"]',
    'input[placeholder*="密码"]',
    'input[placeholder*="请输入密码"]',
    'input[name="password"]',
    'input[id*="password"]',
]

LOGIN_BTN_SELECTORS = [
    'button[type="submit"]',
    'button:has-text("登录")',
    'button:has-text("Login")',
    'button:has-text("立即登录")',
    'button:has-text("登 录")',
    "button.ant-btn-primary",
    "button.submit",
    ".login-btn",
    ".btn-login",
    "#login-btn",
    "#loginBtn",
    'input[type="submit"]',
]


class LoginHandler:
    def __init__(
        self, username: str, password: str, home_url: str = "https://example.com/home"
    ):
        self.username = username
        self.password = password
        self.home_url = home_url

    async def login(
        self, page: Page, login_url: str, success_url_keyword: str, timeout: int
    ) -> bool:
        """
        保留原有签名，重点解决「一闪而过」问题
        """
        logger.info(f"打开登录页: {login_url}")
        await page.goto(login_url, timeout=timeout)
        await page.wait_for_load_state("networkidle", timeout=timeout)

        # 填写账号密码
        await self._fill_credentials(page)

        logger.info("点击登录按钮...")
        login_btn = await self._find_element(page, LOGIN_BTN_SELECTORS)
        if not login_btn:
            raise RuntimeError("未找到登录按钮")

        await login_btn.click()

        logger.info("等待登录跳转（处理一闪而过的情况）...")

        # 增加多阶段等待，应对快速 redirect
        try:
            # 第一阶段：等待任意 /home 出现
            await page.wait_for_url("**/home**", timeout=timeout)
            await page.wait_for_load_state("networkidle", timeout=8000)
            logger.info(f"检测到首页跳转，当前 URL: {page.url}")
        except Exception as e:
            logger.warning(f"首页等待超时: {e}")

        # 第二阶段：额外等待，让所有 redirect 完成
        await page.wait_for_timeout(2000)

        # 【核心】强制跳转到干净首页
        await self._force_navigate_to_clean_home(page, timeout)

        return True

    async def _fill_credentials(self, page: Page):
        logger.info("填写账号...")
        username_input = await self._find_element(page, USERNAME_SELECTORS)
        if username_input:
            await username_input.click()
            await username_input.fill(self.username)
            await page.wait_for_timeout(800)

        logger.info("填写密码...")
        password_input = await self._find_element(page, PASSWORD_SELECTORS)
        if password_input:
            await password_input.click()
            await password_input.fill(self.password)
            await page.wait_for_timeout(800)

    async def _force_navigate_to_clean_home(self, page: Page, timeout: int = 30000):
        """强制跳转到干净首页"""
        logger.info(f"强制跳转干净首页 → {self.home_url}")

        try:
            # 直接访问干净地址
            await page.goto(self.home_url, timeout=timeout, wait_until="networkidle")

            await page.wait_for_load_state("networkidle", timeout=15000)
            await page.wait_for_timeout(2000)  # 给页面充分稳定时间

            logger.info(f"✅ 成功停留在干净首页: {page.url}")

            # 尝试关闭弹窗
            await self._try_close_modals(page)

        except Exception as e:
            logger.error(f"强制跳转失败: {e}")
            # 最终兜底：JS 清理参数
            await self._clean_url_params(page)

    async def _clean_url_params(self, page: Page):
        """通过 JS 移除 URL 参数"""
        try:
            await page.evaluate("""() => {
                if (window.location.search) {
                    const cleanUrl = window.location.origin + window.location.pathname;
                    window.history.replaceState({}, document.title, cleanUrl);
                    console.log('URL 参数已清理');
                }
            }""")
        except:
            pass

    @staticmethod
    async def _try_close_modals(page: Page):
        """关闭常见弹窗"""
        selectors = [
            'button:has-text("关闭")',
            'button:has-text("知道了")',
            'button:has-text("我知道了")',
            ".ant-modal-close",
            '[aria-label="Close"]',
        ]
        for sel in selectors:
            try:
                btn = page.locator(sel).first
                if await btn.count() > 0 and await btn.is_visible(timeout=2000):
                    await btn.click()
                    await page.wait_for_timeout(1000)
                    logger.info(f"已关闭弹窗: {sel}")
            except:
                continue

    @staticmethod
    async def _find_element(page: Page, selectors: list) -> Optional[Locator]:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count() > 0:
                    return locator
            except:
                continue
        return None

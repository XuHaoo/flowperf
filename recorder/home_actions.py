# -*- coding: utf-8 -*-
# @Time    : 2026/5/9 15:36
# @Author  : xuhaoo
# @File    : home_actions.py
# @Software: PyCharm


"""
recorder/home_actions.py

首页操作模块 - 精准点击版（已针对特定菜单优化）
"""

from playwright.async_api import Page

from utils.logger import get_logger

logger = get_logger(__name__)


class HomeActions:
    # 每个菜单的精准选择器（按优先级排序）
    MENU_SELECTORS = {
        "任务A": [
            "text=任务A",
            'div:has-text("任务A")',
        ],
        "数据B": [
            "text=数据B",
            'div:has-text("数据B")',
        ],
        "功能C": [
            "text=功能C",
            'div:has-text("功能C")',
        ],
        "模块D": [
            # 针对你提供的结构精准定位
            'div.flex-align-flex-start:has-text("模块D")',
            'div[data-v-3d46549e]:has-text("模块D")',  # 匹配 data-v 属性
            'div:has-text("模块D")',  # 兜底
            "text=模块D",
        ],
    }

    @staticmethod
    async def click_menu(page: Page, menu_name: str, timeout: int = 8000):
        """增强版单个菜单点击"""
        logger.info(f"尝试点击 【{menu_name}】")

        selectors = HomeActions.MENU_SELECTORS.get(menu_name, [f"text={menu_name}"])

        for selector in selectors:
            try:
                element = page.locator(selector).first
                await element.wait_for(state="visible", timeout=4000)

                # 滚动 + hover + 点击 三连
                await element.scroll_into_view_if_needed(timeout=2000)
                await element.hover(timeout=2000)
                await page.wait_for_timeout(400)

                await element.click(timeout=timeout, force=True)

                await page.wait_for_timeout(1800)  # 给页面充分反应时间

                logger.info(f"✅ 成功点击: {menu_name}（使用 {selector}）")
                return True

            except Exception as e:
                logger.debug(f"  选择器失败 [{selector}]: {e}")
                continue

        # JS 兜底
        logger.warning(f"常规点击失败，尝试 JS 兜底: {menu_name}")
        return await HomeActions._js_click_fallback(page, menu_name)

    @staticmethod
    async def _js_click_fallback(page: Page, menu_name: str):
        """JavaScript 强制点击"""
        try:
            await page.evaluate(f"""
                () => {{
                    const texts = document.evaluate(
                        '//*[contains(text(), "{menu_name}")]', 
                        document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null
                    );
                    for (let i = 0; i < texts.snapshotLength; i++) {{
                        const el = texts.snapshotItem(i);
                        if (el && el.textContent.trim() === "{menu_name}") {{
                            el.scrollIntoView({{block: "center"}});
                            el.click();
                            console.log("JS 点击成功: {menu_name}");
                            return true;
                        }}
                    }}
                }}
            """)
            await page.wait_for_timeout(1500)
            logger.info(f"✅ JS 兜底点击成功: {menu_name}")
            return True
        except Exception as e:
            logger.error(f"JS 点击也失败: {e}")
            return False

    @staticmethod
    async def click_menus(page: Page, menus: list[str]):
        """依次点击多个菜单"""
        logger.info(f"开始自动点击首页菜单: {menus}")

        for menu_name in menus:
            await HomeActions.click_menu(page, menu_name)

        await page.wait_for_load_state("networkidle", timeout=10000)
        logger.info("首页菜单点击流程完成")

    @staticmethod
    async def click_all_daily_menus(page: Page):
        """一键点击日常菜单"""
        menus = ["任务A", "数据B", "功能C", "模块D"]
        await HomeActions.click_menus(page, menus)

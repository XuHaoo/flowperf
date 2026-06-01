# -*- coding: utf-8 -*-
# @Time    : 2026/5/9 16:19
# @Author  : xuhaoo
# @File    : property_menu_actions.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
# recorder/actions/property_menu_actions.py

"""
资源管理相关菜单自动点击动作
包含：资源管理 → 左侧菜单 → 资源看板 → 资源排名
"""

from playwright.async_api import Page

from utils.logger import get_logger

logger = get_logger(__name__)


async def click_property_management_full_sequence(page: Page, timeout: int = 15000):
    """
    执行完整的资源管理菜单点击序列
    顺序：资源管理 → 左侧菜单 → 资源看板 → 【资源排名】
    """
    logger.info("开始执行资源管理完整点击序列...")

    try:
        # 1. 点击顶部导航「资源管理」
        logger.info("点击顶部导航 → 【资源管理】")
        await page.locator("text=资源管理").first.click(timeout=timeout)
        await page.wait_for_load_state("networkidle", timeout=8000)
        await page.wait_for_timeout(1500)

        # 2. 左侧菜单依次点击
        left_menus = [
            "我的资源",
            "团队资源",
            "分类列表",
            "全部资源",
            "资源看板",
        ]

        for menu_name in left_menus:
            logger.info(f"点击左侧菜单 → 【{menu_name}】")
            try:
                locator = page.locator(f"text={menu_name}").first
                if await locator.count() > 0:
                    await locator.click(timeout=timeout)
                    await page.wait_for_timeout(1500)
                    logger.info(f"✅ 点击完成: {menu_name}")
                else:
                    logger.warning(f"⚠️ 未找到菜单: {menu_name}")
            except Exception as e:
                logger.warning(f"点击 {menu_name} 失败: {e}")

        # 3. 【新增】在资源看板页面点击「资源排名」Tab
        logger.info("在资源看板页面点击 【资源排名】 Tab")
        try:
            # 主要定位方式
            rank_tab = page.locator("text=资源排名").first
            if await rank_tab.count() > 0:
                await rank_tab.click(timeout=timeout)
                await page.wait_for_load_state("networkidle", timeout=8000)
                await page.wait_for_timeout(1500)
                logger.info("✅ 已成功点击「资源排名」")
            else:
                # 备用定位方式（兼容 span 标签）
                rank_tab2 = page.locator('span:has-text("资源排名")').first
                if await rank_tab2.count() > 0:
                    await rank_tab2.click(timeout=timeout)
                    await page.wait_for_load_state("networkidle", timeout=6000)
                    logger.info("✅ 已成功点击「资源排名」（备用定位）")
                else:
                    logger.warning("⚠️ 未找到「资源排名」Tab")
        except Exception as e:
            logger.warning(f"点击资源排名失败: {e}")

        await page.wait_for_timeout(2000)
        logger.info("✅ 资源管理完整菜单序列执行完毕")

    except Exception as e:
        logger.error(f"资源管理菜单序列执行异常: {e}", exc_info=True)

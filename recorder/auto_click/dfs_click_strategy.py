# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : dfs_click_strategy.py
# @Software: PyCharm

"""DFS Click Strategy - 深度优先点击策略
递归点击区域元素，支持重试机制和层级扫描。
层级关系：
top_nav → left_menu → page_tab
"""
from typing import List
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError
from recorder.auto_click.element_finder import ElementFinder
from recorder.auto_click.state_manager import StateManager, ClickableElement
from recorder.auto_click.hover_handler import HoverHandler
from recorder.auto_click.click_tracker import ClickTracker
from recorder.auto_click.popup_handler import PopupHandler
from recorder.auto_click.expansion_detector import ExpansionDetector
from utils.logger import get_logger

logger = get_logger(__name__)


class DFSClickStrategy:
    """深度优先点击策略

    递归点击区域内所有元素，支持：
    - 重试机制（默认2次）
    - Hover预处理
    - 层级扫描（top_nav → left_menu → page_tab）
    """

    # 层级映射：当前区域 → 下一层级区域
    NEXT_LEVEL_MAP = {
        "top_nav": "left_menu",
        "left_menu": "page_tab",
        "page_tab": None  # 最后一层，无下一级
    }

    def __init__(
        self,
        page: Page,
        finder: ElementFinder,
        state_manager: StateManager,
        hover_handler: HoverHandler,
        tracker: ClickTracker,
        retry_times: int = 2,
        retry_delay_ms: int = 1000
    ):
        """初始化DFS点击策略

        Args:
            page: Playwright Page对象
            finder: 元素发现器
            state_manager: 状态管理器
            hover_handler: Hover处理器
            tracker: 点击追踪器
            retry_times: 重试次数（默认2次）
            retry_delay_ms: 重试间隔（毫秒，默认1000ms）
        """
        self.page = page
        self.finder = finder
        self.state_manager = state_manager
        self.hover_handler = hover_handler
        self.tracker = tracker
        self.retry_times = retry_times
        self.retry_delay_ms = retry_delay_ms
        self.popup_handler = PopupHandler()
        self.expansion_detector = ExpansionDetector()
        self.visited_urls = set()  # 跟踪已访问URL，避免重复

    async def execute(self, regions: List[str]) -> None:
        """执行深度优先点击

        Args:
            regions: 要点击的区域列表（如 ["top_nav", "left_menu"]）
        """
        for region in regions:
            await self._click_region_dfs(region, depth=0)

    async def _click_region_dfs(self, region: str, depth: int) -> None:
        """递归点击区域内所有元素

        流程：
        1. 发现区域内所有可点击元素
        2. 遍历每个元素：
           - 检查是否已点击（去重）
           - 执行带重试的点击
           - 记录成功/失败
           - 点击后重新扫描（发现新出现的子菜单）
        3. 扫描下一层级

        Args:
            region: 区域名称
            depth: 当前递归深度
        """
        # Step 1: 发现区域内所有元素
        elements = await self.finder.find_elements_in_region(region)

        if not elements:
            logger.warning(f"📭 区域 [{region}] 无可点击元素，跳过")
            return

        logger.info(f"🎯 开始点击区域 [{region}]，共发现 {len(elements)} 个元素")

        # 打印所有发现的元素（调试用）
        for idx, elem in enumerate(elements, 1):
            elem_desc = elem.text.strip()[:50] if elem.text else f"[无文本]"
            logger.info(f"   [{idx}] {elem_desc} | selector: {elem.selector[:80]}")

        # Step 2: 遍历点击每个元素
        clicked_count = 0
        skipped_count = 0

        for idx, element in enumerate(elements, 1):
            element_desc = element.text.strip()[:30] if element.text else f"元素{idx}"

            # 检查是否已点击（去重）
            if self.state_manager.is_clicked(element):
                skipped_count += 1
                logger.info(f"  ⏭️  [{idx}/{len(elements)}] 跳过已点击: [{element_desc}]")
                continue

            # 智能跳过：检查URL是否已访问（仅对相同URL跳过）
            if element.href and element.href in self.visited_urls:
                # 但如果文本不同，仍然点击（可能是不同菜单指向同一页面）
                if element.text.strip():
                    logger.info(f"  🔄  [{idx}/{len(elements)}] URL已访问但文本不同，仍点击: [{element_desc}]")
                else:
                    skipped_count += 1
                    logger.info(f"  ⏭️  [{idx}/{len(elements)}] 跳过已访问URL: [{element_desc}] ({element.href})")
                    self.state_manager.mark_clicked(element, True, "URL already visited")
                    continue

            # 智能跳过：空文本且无href（可能是装饰元素）
            if not element.text.strip() and not element.href:
                skipped_count += 1
                logger.info(f"  ⏭️  [{idx}/{len(elements)}] 跳过空元素（无文本无链接）")
                self.state_manager.mark_clicked(element, True, "Empty element")
                continue

            logger.info(f"  🖱️  [{idx}/{len(elements)}] 准备点击: [{element_desc}] | 区域: {region} | href: {element.href or 'N/A'}")

            # 执行带重试的点击
            success = await self._click_with_retry(element)

            # 记录结果
            if success:
                clicked_count += 1
                await self.tracker.record_success(element)
                self.state_manager.mark_clicked(element, True, "")

                # 记录访问的URL
                if element.href:
                    self.visited_urls.add(element.href)

                # 记录当前页面URL
                current_url = self.page.url
                self.visited_urls.add(current_url)
                # 点击成功后，探索下一层级（深度优先）
                if success:
                    logger.info(f"  ✅ [{idx}/{len(elements)}] 成功: [{element_desc}]")

                    # 检测是否为可折叠菜单
                    is_collapsible = await self.expansion_detector.detect_collapsible(
                        self.page,
                        element_desc
                    )

                    if is_collapsible:
                        # 等待展开动画
                        logger.debug(f"  ⏳ 等待菜单展开...")
                        await self.expansion_detector.wait_for_expansion(self.page, timeout_ms=2000)
                    else:
                        # 普通菜单，短暂等待
                        await self.page.wait_for_timeout(500)

                    # 深度优先：立即探索下一层级
                    next_region = self.NEXT_LEVEL_MAP.get(region)
                    if next_region:
                        logger.info(f"  ⬇️  进入下一层级: [{next_region}]")
                        await self._click_region_dfs(next_region, depth + 1)
                        logger.info(f"  ⬆️  返回层级: [{region}]")

                    # 返回后，重新扫描当前区域（发现新出现的子菜单）
                    logger.debug(f"  🔄 重新扫描区域 [{region}] 以发现新菜单...")

                    # 先关闭可能存在的弹窗（避免遮挡新菜单）
                    await self.page.wait_for_timeout(300)
                    await self.popup_handler.close_all_popups(self.page)

                    # 再次等待展开（确保完全展开）
                    if is_collapsible:
                        await self.page.wait_for_timeout(600)

                    new_elements = await self.finder.find_elements_in_region(region)

                    # 递归点击新出现的元素
                    for new_element in new_elements:
                        if not self.state_manager.is_clicked(new_element):
                            new_desc = new_element.text.strip()[:30] if new_element.text else "新元素"
                            logger.info(f"  🆕 发现新菜单: [{new_desc}]")

                            # 递归点击新元素
                            logger.info(f"  🖱️  点击新菜单: [{new_desc}]")

                            # 点击前再次检查弹窗（确保没有遮挡）
                            await self.popup_handler.close_all_popups(self.page)

                            new_success = await self._click_with_retry(new_element)

                            if new_success:
                                clicked_count += 1
                                await self.tracker.record_success(new_element)
                                self.state_manager.mark_clicked(new_element, True, "")
                                logger.info(f"  ✅ 新菜单点击成功: [{new_desc}]")

                                # 新菜单点击成功后，也探索下一层级
                                if next_region:
                                    logger.info(f"  ⬇️  进入下一层级: [{next_region}]")
                                    await self._click_region_dfs(next_region, depth + 1)
                                    logger.info(f"  ⬆️  返回层级: [{region}]")

                            else:
                                error_msg = f"Failed after {self.retry_times + 1} attempts"
                                await self.tracker.record_failure(new_element, error_msg)
                                self.state_manager.mark_clicked(new_element, False, error_msg)
                                logger.warning(f"  ❌ 新菜单点击失败: [{new_desc}]")

            else:
                error_msg = f"Failed after {self.retry_times + 1} attempts"
                await self.tracker.record_failure(element, error_msg)
                self.state_manager.mark_clicked(element, False, error_msg)
                logger.warning(f"  ❌ [{idx}/{len(elements)}] 失败: [{element_desc}] - {error_msg}")

        logger.info(f"✅ 区域 [{region}] 点击完成: 成功 {clicked_count} 个，跳过 {skipped_count} 个")

        # 注意：不在这里扫描下一层级，因为已经在每个元素点击后立即探索了

    async def _click_with_retry(self, element: ClickableElement) -> bool:
        """带重试的点击（优化版：减少等待时间）

        流程：
        1. Hover预处理（如果needs_hover）
        2. 点击（超时5秒）
        3. 检测并关闭弹窗
        4. 等待页面加载（domcontentloaded，超时3秒）
        5. 等待500ms（减少固定等待）
        6. 失败重试，间隔retry_delay_ms

        Args:
            element: 要点击的元素

        Returns:
            True表示点击成功，False表示失败
        """
        element_desc = element.text.strip()[:30] if element.text else "未知元素"

        for attempt in range(self.retry_times + 1):  # 1次初始 + N次重试
            try:
                if attempt > 0:
                    logger.debug(f"    🔄 重试 {attempt}/{self.retry_times}: [{element_desc}]")

                # Step 1: Hover预处理
                if element.needs_hover:
                    logger.debug(f"    👆 Hover预处理: [{element_desc}]")
                    await self.hover_handler.hover_and_wait(element.locator, wait_ms=300)

                # Step 2: 点击（超时5秒）
                await element.locator.click(timeout=5000)

                # Step 3: 检测并关闭弹窗
                await self.page.wait_for_timeout(300)  # 减少到300ms
                await self.popup_handler.close_all_popups(self.page)

                # Step 4: 等待页面加载（domcontentloaded更快，超时3秒）
                try:
                    await self.page.wait_for_load_state("domcontentloaded", timeout=3000)
                except PlaywrightTimeoutError:
                    # 页面加载超时不影响点击成功
                    logger.debug(f"    ⏱️  页面加载超时（不影响点击）: [{element_desc}]")
                    pass

                # Step 5: 等待500ms（减少固定等待）
                await self.page.wait_for_timeout(500)

                # 点击成功
                return True

            except PlaywrightTimeoutError as e:
                # 如果还有重试机会，等待后重试
                if attempt < self.retry_times:
                    logger.debug(f"    ⏱️  点击超时，等待重试: [{element_desc}]")
                    await self.page.wait_for_timeout(self.retry_delay_ms)
                    continue
                else:
                    # 达到最大重试次数，失败
                    logger.debug(f"    ❌ 达到最大重试次数: [{element_desc}]")
                    return False

            except Exception as e:
                # 其他异常也视为失败
                if attempt < self.retry_times:
                    logger.debug(f"    ⚠️  点击异常 ({type(e).__name__})，等待重试: [{element_desc}]")
                    await self.page.wait_for_timeout(self.retry_delay_ms)
                    continue
                else:
                    logger.debug(f"    ❌ 点击失败 ({type(e).__name__}): [{element_desc}]")
                    return False

        return False

    async def _scan_next_level(self, current_region: str, depth: int) -> None:
        """扫描下一层级

        层级关系：
        - top_nav → left_menu
        - left_menu → page_tab
        - page_tab → 无

        Args:
            current_region: 当前区域名称
            depth: 当前深度
        """
        next_region = self.NEXT_LEVEL_MAP.get(current_region)

        if next_region:
            await self._click_region_dfs(next_region, depth + 1)
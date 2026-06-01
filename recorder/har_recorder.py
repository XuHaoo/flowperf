# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : har_recorder.py
# @Software: PyCharm

# -*- coding: utf-8 -*-
# @Time    : 2026/05/09
# @Author  : xuhaoo & Grok Optimized
# @File    : har_recorder.py

"""
recorder/har_recorder.py

Playwright HAR 录制器 - 严格顺序执行
登录 → HomeActions → 资源管理 → 左侧菜单 → 资源看板 → 资源排名
"""

import asyncio
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from playwright.async_api import BrowserContext, Page, async_playwright

from config import settings
from recorder.auto_click.auto_click_engine import AutoClickEngine
from recorder.home_actions import HomeActions
from recorder.login_handler import LoginHandler
from utils.file_utils import ensure_dir, timestamped_filename
from utils.logger import get_logger

logger = get_logger(__name__)


class HarRecorder:

    def __init__(
        self,
        username: str = "",
        password: str = "",
        headless: bool = False,
        record_wait_seconds: int = settings.RECORD_WAIT_SECONDS,
        output_dir: Optional[Path] = None,
        archive_dir: Optional[Path] = None,
        login_handler: Optional[LoginHandler] = None,
        login_url: Optional[str] = None,
        success_url_keyword: Optional[str] = None,
        base_url: Optional[str] = None,
        auto_click_menus: bool = True,
        auto_click_mode: str = "manual",  # manual/smart/hybrid/learn
        auto_click_config: Optional[Path] = None,
    ):
        _username = username or settings.USERNAME
        _password = password or settings.PASSWORD

        self.headless = headless
        self.record_wait_seconds = record_wait_seconds
        self.output_dir = output_dir or settings.HAR_OUTPUT_DIR
        self.archive_dir = archive_dir if archive_dir is not None else self._default_archive_dir()
        self.login_handler = login_handler or LoginHandler(_username, _password)
        self.login_url = login_url
        self.success_url_keyword = success_url_keyword
        self.base_url = base_url
        self.auto_click_menus = auto_click_menus
        self.auto_click_mode = auto_click_mode
        self.auto_click_config = auto_click_config
        self.pattern_learner = None  # 学习模式下使用

    @staticmethod
    def _default_archive_dir() -> Path:
        now = datetime.now()
        return settings.HAR_ARCHIVE_DIR / now.strftime("%Y-%m-%d") / now.strftime("%H-%M-%S")

    async def record(self) -> tuple[Path, dict]:
        ensure_dir(self.output_dir)
        files_before: set = self._snapshot(self.output_dir)

        har_filename = timestamped_filename("example", ".har")
        har_path = self.output_dir / har_filename

        logger.info("=" * 75)
        logger.info("  Playwright HAR 录制启动")
        logger.info("=" * 75)
        logger.info(f"  自动点击菜单 : {'是' if self.auto_click_menus else '否'}")
        logger.info("=" * 75)

        click_result = None  # 存储智能点击结果

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = await self._create_context(browser, har_path)
            page = await context.new_page()

            try:
                # 1. 登录（如果需要）
                if self.login_handler and self.login_url:
                    ok = await self.login_handler.login(
                        page=page,
                        login_url=self.login_url,
                        success_url_keyword=self.success_url_keyword or settings.LOGIN_SUCCESS_URL_KEYWORD,
                        timeout=settings.PAGE_TIMEOUT_MS,
                    )
                else:
                    # 无需登录，直接访问目标 URL
                    target_url = self.base_url or settings.LOGIN_URL
                    logger.info(f"无需登录，直接访问目标 URL: {target_url}")
                    await page.goto(target_url, timeout=settings.PAGE_TIMEOUT_MS)
                    ok = True

                # 2. 根据模式选择点击方式
                if ok:
                    if self.auto_click_mode == "learn":
                        logger.info("✅ 登录成功，启动学习模式（人工点击+记录）...")
                        await self._learn_mode(page)
                    elif self.auto_click_mode == "smart":
                        logger.info("✅ 登录成功，启动智能点击引擎（纯自动模式）...")
                        click_result = await self._smart_click(page)
                    elif self.auto_click_mode == "hybrid":
                        logger.info("✅ 登录成功，启动智能点击引擎（混合模式）...")
                        click_result = await self._smart_click(page)
                        await self._wait_for_manual_actions(page)
                    else:  # manual
                        if self.auto_click_menus:
                            logger.info("✅ 登录成功，开始按顺序自动点击菜单（硬编码模式）...")
                            await self._auto_click_menus_sequentially(page)
                        await self._wait_for_manual_actions(page)
                else:
                    # 登录失败，仍然等待手动操作
                    await self._wait_for_manual_actions(page)

            except Exception as e:
                logger.error(f"录制异常: {e}", exc_info=True)
            finally:
                await context.close()
                await browser.close()

        # 归档处理
        files_after: set = self._snapshot(self.output_dir)
        new_files: List[Path] = sorted(files_after - files_before)
        archived_har = self._archive(har_path, new_files)
        return archived_har, click_result or {}

    # ==================================================================
    #  核心点击序列（包含资源排名）
    # ==================================================================
    async def _auto_click_menus_sequentially(self, page: Page):
        """登录后完整菜单点击流程：HomeActions → 资源管理 → ... → 资源排名"""
        try:
            await page.wait_for_load_state("networkidle", timeout=12000)
            await page.wait_for_timeout(2000)

            # 第一步：执行首页 HomeActions
            logger.info("执行 HomeActions（首页操作）...")
            await HomeActions.click_all_daily_menus(page)
            await page.wait_for_timeout(2000)

            # 第二步：点击顶部「资源管理」
            logger.info("点击顶部导航 → 【资源管理】")
            await page.locator("text=资源管理").first.click(timeout=15000)
            await page.wait_for_load_state("networkidle", timeout=10000)
            await page.wait_for_timeout(1500)

            # 第三步：左侧菜单依次点击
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
                        await locator.click(timeout=12000)
                        await page.wait_for_timeout(1500)
                        logger.info(f"✅ 点击完成: {menu_name}")
                    else:
                        logger.warning(f"⚠️ 未找到菜单: {menu_name}")
                except Exception as e:
                    logger.warning(f"点击 {menu_name} 失败: {e}")

            # 第四步：点击「资源排名」Tab
            logger.info("点击 【资源排名】 Tab")
            try:
                rank_tab = page.locator("text=资源排名").first
                if await rank_tab.count() > 0:
                    await rank_tab.click(timeout=10000)
                    await page.wait_for_load_state("networkidle", timeout=8000)
                    await page.wait_for_timeout(2000)
                    logger.info("✅ 已成功点击「资源排名」")
                else:
                    # 备用定位
                    rank_tab2 = page.locator('span:has-text("资源排名")').first
                    if await rank_tab2.count() > 0:
                        await rank_tab2.click(timeout=10000)
                        logger.info("✅ 已成功点击「资源排名」（备用定位）")
            except Exception as e:
                logger.warning(f"点击资源排名失败: {e}")

            logger.info("✅ 全部菜单点击序列执行完成")

        except Exception as e:
            logger.error(f"菜单点击序列异常: {e}", exc_info=True)

    async def _learn_mode(self, page: Page) -> dict:
        """学习模式：人工点击 + 记录模式

        用户手动点击，系统记录每次点击的详细信息，
        用于后续自动点击的模式学习。
        """
        from recorder.auto_click.pattern_learner import PatternLearner

        logger.info("=" * 60)
        logger.info("  🎓 学习模式启动")
        logger.info("=" * 60)
        logger.info("  请手动点击页面元素，系统会记录您的操作")
        logger.info(f"  记录时长: {self.record_wait_seconds} 秒")
        logger.info("=" * 60)

        # 初始化学习器
        learn_output = self.output_dir / "learned_patterns.json"
        self.pattern_learner = PatternLearner(learn_output)

        # 监听页面点击事件
        await page.expose_function("recordClick", self._record_click_for_learning)

        # 注入监听脚本
        await page.evaluate("""
            () => {
                document.addEventListener('click', async (e) => {
                    const target = e.target.closest('a, button');
                    if (!target) return;

                    const selector = target.tagName.toLowerCase() +
                        (target.id ? '#' + target.id : '') +
                        (target.className ? '.' + target.className.split(' ').join('.') : '');

                    const classes = target.className ? target.className.split(' ') : [];
                    const parent = target.parentElement;
                    const parentSelector = parent ? parent.tagName.toLowerCase() : '';

                    await window.recordClick({
                        selector: selector,
                        text: target.innerText.trim().substring(0, 100),
                        tagName: target.tagName.toLowerCase(),
                        classes: classes,
                        parentSelector: parentSelector,
                        href: target.href || ''
                    });
                }, true);
            }
        """)

        # 等待用户操作
        await page.wait_for_timeout(self.record_wait_seconds * 1000)

        # 分析并保存学习结果
        analysis = self.pattern_learner.analyze_and_save()

        logger.info("=" * 60)
        logger.info("  ✅ 学习模式完成")
        logger.info(f"  学习结果已保存: {learn_output}")
        logger.info("=" * 60)

        return {
            "success": True,
            "mode": "learn",
            "learned_file": str(learn_output),
            "summary": analysis
        }

    def _record_click_for_learning(self, data: dict):
        """记录点击（供JS调用）"""
        if self.pattern_learner:
            # 推断区域（简化版）
            region = "unknown"
            if "nav" in data["selector"] or "header" in data["selector"]:
                region = "top_nav"
            elif "menu" in data["selector"]:
                region = "left_menu"

            self.pattern_learner.record_click(
                selector=data["selector"],
                text=data["text"],
                region=region,
                tag_name=data["tagName"],
                classes=data["classes"],
                parent_selector=data["parentSelector"],
                href=data["href"]
            )

    async def _smart_click(self, page: Page) -> dict:
        """智能点击模式（可应用学习结果）"""
        from recorder.auto_click.pattern_learner import PatternApplier

        logger.info("启动智能点击引擎...")

        # 检查是否有学习结果
        learned_file = self.output_dir / "learned_patterns.json"
        pattern_applier = None
        if learned_file.exists():
            logger.info(f"🎓 发现学习结果，将应用学习模式: {learned_file}")
            pattern_applier = PatternApplier(learned_file)

        engine = AutoClickEngine(
            page=page,
            config_path=self.auto_click_config,
            output_dir=self.output_dir / "auto_click",
            pattern_applier=pattern_applier  # 传入学习结果
        )

        result = await engine.execute()

        if result["success"]:
            logger.info(f"✅ 智能点击完成: {result['summary']}")
        else:
            logger.error(f"❌ 智能点击失败: {result.get('error')}")

        return result

    # ==================================================================
    #  其他方法保持不变
    # ==================================================================
    def _archive(self, har_path: Path, new_files: List[Path]) -> Path:
        if self.archive_dir is None:
            return har_path

        ensure_dir(self.archive_dir)
        archived_har = har_path

        for src in new_files:
            if src.suffix == ".har":
                dest = self.archive_dir / src.name
                try:
                    shutil.move(str(src), str(dest))
                    if src == har_path:
                        archived_har = dest
                except Exception as e:
                    logger.warning(f"归档失败: {e}")
            else:
                try:
                    src.unlink()
                except Exception:
                    pass

        logger.info(f"归档完成 → {self.archive_dir}")
        return archived_har

    @staticmethod
    def _snapshot(directory: Path) -> set:
        if not directory.exists():
            return set()
        return {f for f in directory.iterdir() if f.is_file()}

    async def _wait_for_manual_actions(self, page: Page) -> None:
        logger.info("")
        logger.info("─" * 75)
        logger.info("  ✋  手动操作录制阶段")
        logger.info("  请继续在浏览器中操作其他需要录制的功能")
        logger.info(f"  剩余录制时间: {self.record_wait_seconds} 秒")
        logger.info("─" * 75)

        elapsed = 0
        interval = 10
        while elapsed < self.record_wait_seconds:
            sleep_time = min(interval, self.record_wait_seconds - elapsed)
            await asyncio.sleep(sleep_time)
            elapsed += sleep_time
            remaining = max(0, self.record_wait_seconds - elapsed)
            if remaining > 0:
                logger.info(f"  录制中... 剩余 {int(remaining)} 秒")

        logger.info("  录制时间结束，正在保存 HAR 文件...")

    @staticmethod
    async def _create_context(browser, har_path: Path) -> BrowserContext:
        return await browser.new_context(
            record_har_path=str(har_path),
            record_har_mode=settings.RECORD_HAR_MODE,
            record_har_content=settings.RECORD_HAR_CONTENT,
            viewport={"width": settings.VIEWPORT_WIDTH, "height": settings.VIEWPORT_HEIGHT},
            ignore_https_errors=settings.IGNORE_HTTPS_ERRORS,
        )

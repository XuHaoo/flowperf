# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : workflow.py
# @Software: PyCharm

"""
工作流编排模块
编排性能测试的完整工作流：录制 → 生成 → 压测 → 分析
"""
import asyncio
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from config import settings
from core.load_test import execute_load_test
from core.production_analysis import analyze_production
from generator import LocustGenerator
from parser import HarParser
from recorder import HarRecorder
from utils.credentials import get_credentials, refresh_token
from utils.logger import get_logger

logger = get_logger(__name__)


class Workflow:
    """工作流编排器"""

    def __init__(self, args, target=None):
        """
        初始化工作流

        Args:
            args: 命令行参数对象
            target: BaseTarget 对象（BackendTarget 或 PortalTarget），可选
        """
        self.args = args
        self.target = target

    def run_production_analysis(self):
        """运行生产监控分析工作流"""
        logger.info("")
        logger.info("╔══════════════════════════════════════════════════════╗")
        logger.info("║          flowperf  生产监控分析工具                ║")
        logger.info("╚══════════════════════════════════════════════════════╝")

        try:
            # 解析服务列表
            services = None
            if self.args.analysis_services:
                services = [s.strip() for s in self.args.analysis_services.split(",")]

            # 执行生产监控分析
            report_path = analyze_production(
                hours=self.args.analysis_hours,
                services=services,
                skywalking_url=settings.SKYWALKING_OAP_URL,
                grafana_url=getattr(settings, "GRAFANA_URL", None),
                grafana_token=getattr(settings, "GRAFANA_API_TOKEN", None),
            )

            if report_path:
                logger.info(f"\n✅ 生产监控分析完成，报告路径: {report_path}")
            else:
                logger.error("\n❌ 生产监控分析失败")
                sys.exit(1)

        except Exception as e:
            logger.error(f"生产监控分析失败: {e}", exc_info=True)
            sys.exit(1)

    def run_load_test_workflow(self):
        """运行压测工作流"""
        logger.info("")
        logger.info("╔══════════════════════════════════════════════════════╗")
        logger.info("║          flowperf  性能测试脚本生成工具            ║")
        logger.info("╚══════════════════════════════════════════════════════╝")

        # 步骤 1: 获取 HAR 文件
        is_manual_record = False
        click_result = {}
        if self.args.har:
            har_path = Path(self.args.har)
            if not har_path.exists():
                logger.error(f"HAR 文件不存在: {har_path}")
                sys.exit(1)
        else:
            self._check_playwright_browser()
            logger.info("Step 1/3  启动浏览器录制 HAR...")
            try:
                har_path, click_result = asyncio.run(self._record_har())
                is_manual_record = True
            except Exception as e:
                logger.error(f"HAR 录制失败: {e}", exc_info=True)
                sys.exit(1)

        # 检查是否为门户模式（仅点击和报告）
        if self.target and self.target.features.get("only_click_and_report", False):
            logger.info("🚪 门户模式：跳过脚本生成和压测，直接生成报告")
            try:
                # 使用 target 的报告生成器
                report_generator = self.target.get_report_generator()
                click_history = click_result.get("click_history", [])
                trace_file = click_result.get("trace_file")

                report_path = report_generator.generate(
                    click_history=click_history,
                    har_path=har_path,
                    trace_file=Path(trace_file) if trace_file else None
                )

                logger.info(f"✅ 门户模式报告生成完成: {report_path}")
                return
            except Exception as e:
                logger.error(f"门户模式报告生成失败: {e}", exc_info=True)
                sys.exit(1)

        # 步骤 2: 生成 Locust 脚本
        logger.info("Step 2/3  生成 Locust 脚本...")
        try:
            weight_strategy = "uniform" if is_manual_record else "mixed"
            logger.info(
                f"📊 权重策略: {'统一权重(1) - 手动录制模式' if is_manual_record else '混合权重(1-3) - 已有HAR模式'}"
            )

            # 使用已有 HAR 时，自动刷新 Token
            auto_refresh = not is_manual_record and self.args.auto_refresh_token
            if auto_refresh:
                logger.info("检测到使用已有 HAR 文件，将自动获取最新 Token...")

            locust_path = self._generate_locust_script(har_path, weight_strategy, auto_refresh)
            gateway_host = self._detect_gateway_host(har_path) or settings.GATEWAY_HOST
        except Exception as e:
            logger.error(f"脚本生成失败: {e}", exc_info=True)
            sys.exit(1)

        # 步骤 3: 执行压测
        if self.args.skip_run:
            logger.info(f"✅ 脚本生成完成: {locust_path}")
        else:
            logger.info("Step 3/3  开始执行压测...")
            try:
                execute_load_test(
                    locust_path=locust_path,
                    users=self.args.users,
                    spawn_rate=self.args.spawn_rate,
                    run_time=self.args.run_time,
                    har_path=har_path,
                    gateway_host=gateway_host,
                    weight_strategy=weight_strategy,
                    save_to_db=self.args.save_to_db,
                    version_tag=self.args.version_tag,
                    notes=self.args.notes,
                )
            except Exception as e:
                logger.error(f"压测执行异常: {e}", exc_info=True)

    async def _record_har(self) -> tuple[Path, dict]:
        """录制 HAR 文件"""
        # 如果有 target，使用 target 的配置
        if self.target:
            login_handler = self.target.get_login_handler()
            auto_click_config = self.target.get_selector_config_path()
            output_dir = self.target.get_output_dir()

            recorder = HarRecorder(
                login_handler=login_handler,
                login_url=self.target.get_login_url(),
                success_url_keyword=self.target.get_success_url_keyword(),
                base_url=self.target.base_url,
                record_wait_seconds=self.args.wait,
                auto_click_mode=self.args.auto_click_mode,
                auto_click_config=auto_click_config,
                output_dir=output_dir,
            )
        else:
            # 后台模式：使用原有逻辑
            username, password = get_credentials()
            recorder = HarRecorder(
                username=username,
                password=password,
                record_wait_seconds=self.args.wait,
                auto_click_mode=self.args.auto_click_mode,
                auto_click_config=Path(self.args.auto_click_config) if self.args.auto_click_config else None,
            )
        return await recorder.record()

    def _generate_locust_script(
        self, har_path: Path, weight_strategy: str, auto_refresh_token: bool
    ) -> Path:
        """生成 Locust 脚本"""
        parser = HarParser(har_path)
        headers, api_entries = parser.parse()
        gateway_host = self._detect_gateway_host(har_path) or settings.GATEWAY_HOST
        logger.info(f"生成脚本使用网关: {gateway_host}")

        # 如果启用自动刷新 Token，尝试获取新 Token
        if auto_refresh_token:
            headers = refresh_token(headers)

        generator = LocustGenerator(
            gateway_host=gateway_host,
            locust_users=self.args.users,
            locust_spawn_rate=self.args.spawn_rate,
            weight_strategy=weight_strategy,
        )
        return generator.generate(headers, api_entries, har_file_path=har_path)

    def _detect_gateway_host(self, har_path: Path) -> str:
        """从 HAR 文件检测网关地址"""
        try:
            har_data = json.loads(har_path.read_text(encoding="utf-8"))
            entries = har_data.get("log", {}).get("entries", [])
            counter = Counter()
            host_scheme = {}
            for entry in entries:
                url = entry.get("request", {}).get("url", "")
                if not url:
                    continue
                parsed = urlparse(url)
                if "apigateway" in parsed.netloc.lower():
                    counter[parsed.netloc] += 1
                    host_scheme.setdefault(parsed.netloc, parsed.scheme or "http")
            if counter:
                top_host, _ = counter.most_common(1)[0]
                return f"{host_scheme.get(top_host)}://{top_host}"
        except Exception:
            pass
        return ""

    def _check_playwright_browser(self):
        """检查 Playwright 浏览器是否安装"""
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                if not Path(pw.chromium.executable_path).exists():
                    self._prompt_install_browser(pw.chromium.executable_path)
        except Exception:
            pass

    def _prompt_install_browser(self, exec_path: str):
        """提示安装浏览器"""
        logger.error("─" * 55)
        logger.error("  Playwright Chromium 未找到！")
        logger.error(f"  期望路径: {exec_path}")
        logger.error("  请执行: playwright install chromium")
        logger.error("─" * 55)
        try:
            ans = input("是否现在自动安装 Chromium？(y/N): ").strip().lower()
        except:
            ans = "n"
        if ans == "y":
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"])
        else:
            sys.exit(1)


def run_workflow(args, target=None):
    """
    运行工作流的便捷函数

    Args:
        args: 命令行参数对象
        target: BaseTarget 对象（BackendTarget 或 PortalTarget），可选
    """
    workflow = Workflow(args, target)

    # 根据参数选择工作流
    if args.production_analysis:
        workflow.run_production_analysis()
    else:
        workflow.run_load_test_workflow()

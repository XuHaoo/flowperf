# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : args_parser.py
# @Software: PyCharm

"""
CLI 参数解析模块
处理命令行参数的定义、解析和验证
"""
import argparse
from typing import Optional

from config import settings


class ArgsParser:
    """命令行参数解析器"""

    def __init__(self):
        self.parser = self._create_parser()

    def _create_parser(self) -> argparse.ArgumentParser:
        """创建参数解析器"""
        parser = argparse.ArgumentParser(
            description="flowperf 性能测试工具",
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )

        # 环境选择
        parser.add_argument(
            "--env",
            type=str,
            default=None,
            choices=["uat", "prod"],
            help="运行环境：uat（测试环境）或 prod（生产环境）",
        )

        # HAR 文件相关
        parser.add_argument("--har", type=str, default=None, help="使用已有 HAR 文件")
        parser.add_argument(
            "--wait", type=int, default=settings.RECORD_WAIT_SECONDS, help="录制等待秒数"
        )

        # 压测参数
        parser.add_argument("--users", type=int, default=settings.LOCUST_USERS, help="并发用户数")
        parser.add_argument(
            "--spawn-rate",
            type=int,
            default=None,
            dest="spawn_rate",
            help="每秒启动用户数，默认等于 --users（1秒起满）",
        )
        parser.add_argument(
            "--run-time", type=int, default=settings.LOCUST_RUN_TIME, help="压测持续秒数"
        )

        # 执行控制
        parser.add_argument(
            "--skip-run", action="store_true", default=False, help="仅生成脚本不压测"
        )
        parser.add_argument(
            "--fast-start", action="store_true", default=True, help="快速启动模式（1秒内起满用户）"
        )

        # 测试元数据
        parser.add_argument("--version-tag", type=str, default=None, help="版本标签（用于历史对比）")
        parser.add_argument("--notes", type=str, default=None, help="测试备注信息")

        # 数据保存
        parser.add_argument(
            "--save-to-db", action="store_true", default=True, help="保存结果到数据库（默认开启）"
        )
        parser.add_argument(
            "--no-save-to-db", action="store_false", dest="save_to_db", help="不保存结果到数据库"
        )

        # Token 刷新
        parser.add_argument(
            "--auto-refresh-token",
            action="store_true",
            default=True,
            help="使用已有HAR时自动刷新Token（默认开启）",
        )
        parser.add_argument(
            "--no-auto-refresh-token",
            action="store_false",
            dest="auto_refresh_token",
            help="不自动刷新Token",
        )

        # 生产监控分析
        parser.add_argument(
            "--production-analysis",
            action="store_true",
            default=False,
            help="生产监控分析模式（不执行压测，仅分析生产监控数据）",
        )
        parser.add_argument(
            "--analysis-hours", type=int, default=24, help="生产监控分析时间范围（小时），默认24小时"
        )
        parser.add_argument(
            "--analysis-services",
            type=str,
            default=None,
            help="生产监控分析的服务列表（逗号分隔），默认所有服务",
        )

        # 智能点击配置
        parser.add_argument(
            "--auto-click-mode",
            choices=["manual", "smart", "hybrid"],
            default="manual",
            help="点击模式: manual=纯手动, smart=纯自动, hybrid=自动+手动",
        )
        parser.add_argument(
            "--auto-click-config",
            type=str,
            help="智能点击选择器配置文件路径",
        )

        return parser

    def parse(self, args=None) -> argparse.Namespace:
        """
        解析命令行参数

        Args:
            args: 参数列表（用于测试），默认从 sys.argv 读取

        Returns:
            解析后的参数对象
        """
        parsed_args = self.parser.parse_args(args)

        # 后处理：如果没传 --spawn-rate，则默认等于 users（1秒启动完毕）
        if parsed_args.spawn_rate is None:
            parsed_args.spawn_rate = (
                parsed_args.users if parsed_args.fast_start else settings.LOCUST_SPAWN_RATE
            )

        return parsed_args


def parse_args(args=None) -> argparse.Namespace:
    """
    解析命令行参数的便捷函数

    Args:
        args: 参数列表（用于测试），默认从 sys.argv 读取

    Returns:
        解析后的参数对象
    """
    parser = ArgsParser()
    return parser.parse(args)


def use_interactive(args: argparse.Namespace) -> bool:
    """
    判断是否使用交互式模式

    Args:
        args: 解析后的参数对象

    Returns:
        True 表示使用交互式模式
    """
    return not any([args.har, args.skip_run])


def merge_interactive_result(args: argparse.Namespace, menu_result) -> None:
    """
    合并交互式菜单的结果到参数对象

    Args:
        args: 解析后的参数对象
        menu_result: 交互式菜单的结果
    """
    if menu_result.mode == "existing_har":
        args.har = str(menu_result.har_path)
    args.wait = menu_result.record_wait_seconds
    args.users = menu_result.users
    args.spawn_rate = menu_result.spawn_rate or menu_result.users
    args.run_time = menu_result.run_time
    args.skip_run = menu_result.skip_run
    args.auto_click_mode = menu_result.auto_click_mode

# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:51
# @Author  : xuhaoo
# @File    : run.py
# @Software: PyCharm

"""
flowperf 性能测试工具主入口

重构后的版本，使用模块化架构
"""

import os
import sys
from datetime import datetime

from utils.file_utils import load_dotenv

load_dotenv()

from cli.args_parser import parse_args, use_interactive, merge_interactive_result
from core.workflow import run_workflow
from recorder.targets import BackendTarget, PortalTarget
from utils.environment import select_environment
from utils.interactive_menu import InteractiveMenu
from utils.logger import get_logger

logger = get_logger(__name__)


def main():
    """主入口函数"""
    # 解析命令行参数
    args = parse_args()

    # 环境选择（强制交互式选择）
    select_environment(args.env, force_interactive=True)

    # 生产监控分析模式（命令行参数）
    if args.production_analysis:
        run_workflow(args)
        return

    # 交互式菜单
    if use_interactive(args):
        result = InteractiveMenu().run()

        # 如果选择了生产监控分析模式
        if result.mode == "production_analysis":
            # 切换到生产环境配置
            logger.info("正在切换到生产环境配置...")
            os.environ["ENV"] = "prod"
            logger.info("✓ 已切换到生产环境: ENV=prod")

            # 重新加载配置
            from config.yaml_loader import yaml_config_loader
            yaml_config_loader.reload()
            logger.info(f"✓ 已重新加载 YAML 配置（当前环境: {yaml_config_loader.get_env()}）")

            import importlib
            import config.settings as settings_module
            importlib.reload(settings_module)
            logger.info("✓ 已重新加载配置模块（从 config.yaml 读取 prod 环境配置）")

            logger.info("")
            logger.info("╔══════════════════════════════════════════════════════╗")
            logger.info("║          flowperf  生产监控分析工具                 ║")
            logger.info("╚══════════════════════════════════════════════════════╝")

            try:
                # 处理时间范围
                if result.analysis_hours > 0:
                    # 使用最近N小时
                    from core.production_analysis import analyze_production
                    from config import settings

                    # 解析服务列表
                    services = None
                    if result.analysis_services:
                        services = [s.strip() for s in result.analysis_services.split(",")]

                    analyze_production(
                        hours=result.analysis_hours,
                        services=services,
                        skywalking_url=settings.SKYWALKING_OAP_URL,
                        grafana_url=settings.GRAFANA_URL,
                    )
                else:
                    # 使用手动输入的时间范围
                    from core.production_analysis import ProductionAnalyzer
                    from config import settings

                    analyzer = ProductionAnalyzer(
                        skywalking_url=settings.SKYWALKING_OAP_URL,
                        grafana_url=settings.GRAFANA_URL,
                    )

                    # 解析时间和服务列表
                    start_time = datetime.strptime(result.analysis_start_time or "", "%Y-%m-%d %H:%M")
                    end_time = datetime.strptime(result.analysis_end_time or "", "%Y-%m-%d %H:%M")
                    services = None
                    if result.analysis_services:
                        services = [s.strip() for s in result.analysis_services.split(",")]

                    analyzer.analyze_by_time_range(
                        start_time=start_time,
                        end_time=end_time,
                        services=services,
                    )
            except Exception as e:
                logger.error(f"生产监控分析失败: {e}", exc_info=True)
                sys.exit(1)
            return

        # 合并交互式菜单结果到参数
        merge_interactive_result(args, result)

        # 根据 target 类型实例化对应的 Target 对象
        if result.target == "portal":
            target = PortalTarget(env=result.portal_env, need_login=result.portal_need_login)
            login_status = "需要登录" if result.portal_need_login else "不登录"
            logger.info(f"使用门户网站 Target: {target.name} ({result.portal_env.upper()}, {login_status})")
        else:  # backend
            target = BackendTarget()
            logger.info(f"使用后台系统 Target: {target.name}")
    else:
        # 非交互式模式，使用默认的后台系统 Target
        target = BackendTarget()
        logger.info(f"使用后台系统 Target: {target.name}")

    # 运行压测工作流
    run_workflow(args, target)


if __name__ == "__main__":
    main()

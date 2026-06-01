# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : environment.py
# @Software: PyCharm

"""
环境管理模块
处理运行环境的选择、配置加载和环境信息展示
"""
import os
from pathlib import Path
from typing import Optional

from config import settings
from config.env_loader import config_loader
from utils.file_utils import load_dotenv
from utils.logger import get_logger

logger = get_logger(__name__)


class EnvironmentManager:
    """环境管理器"""

    def __init__(self):
        self.current_env = None

    def select_environment(self, env: Optional[str] = None, force_interactive: bool = True) -> str:
        """
        选择运行环境

        Args:
            env: 指定的环境（uat/prod），如果为 None 则交互式选择
            force_interactive: 是否强制交互式选择（忽略 env 参数）

        Returns:
            选择的环境名称
        """
        if force_interactive or env is None:
            env = self._interactive_select()

        # 设置环境变量 ENV，让 config.yaml 切换到对应环境
        os.environ["ENV"] = env
        logger.info(f"已设置环境变量: ENV={env}")

        # 加载对应的 .env 文件
        env_file = Path(f".env.{env}")
        if env_file.exists():
            load_dotenv(env_file)
            logger.info(f"已加载配置文件: {env_file}")
        else:
            logger.warning(f"未找到配置文件: {env_file}，使用默认配置")

        # 重新加载 settings 模块以应用新配置
        self._reload_settings()

        # 更新配置加载器
        config_loader.set_env(env)

        # 缓存当前环境
        self.current_env = env

        logger.info(f"\n当前运行环境: {env.upper()}")
        self.print_env_info()

        return env

    def _interactive_select(self) -> str:
        """
        交互式选择环境

        Returns:
            选择的环境名称
        """
        logger.info("")
        logger.info("=" * 60)
        logger.info("请选择运行环境:")
        logger.info("  1. UAT  - 测试环境 (默认)")
        logger.info("  2. PROD - 生产环境")
        logger.info("=" * 60)

        try:
            choice = input("请输入选项 (1/2，直接回车默认选择 UAT): ").strip()
        except (KeyboardInterrupt, EOFError):
            logger.info("\n使用默认环境: UAT")
            choice = "1"

        if choice == "2":
            env = "prod"

            # 生产环境警告
            logger.warning("")
            logger.warning("!" * 60)
            logger.warning("  警告: 您选择了生产环境！")
            logger.warning("  请确保:")
            logger.warning("    1. 已配置正确的生产环境密码和配置")
            logger.warning("    2. 在业务低峰期进行压测")
            logger.warning("    3. 已通知相关团队")
            logger.warning("!" * 60)
            logger.warning("")

            confirm = "no"  # 默认值
            try:
                confirm = input("确认使用生产环境? (yes/no): ").strip().lower()
            except (KeyboardInterrupt, EOFError):
                logger.info("\n已取消，使用默认环境: UAT")
                env = "uat"

            if confirm not in ["yes", "y"]:
                logger.info("已取消，使用默认环境: UAT")
                env = "uat"
        else:
            env = "uat"

        return env

    def _reload_settings(self):
        """重新加载 settings 模块"""
        import importlib
        import config.settings as settings_module

        importlib.reload(settings_module)
        logger.info("已重新加载配置模块")

    def print_env_info(self):
        """打印当前环境配置信息"""
        logger.info("")
        logger.info("-" * 60)
        logger.info("环境配置信息:")
        logger.info(f"  环境: {settings.CURRENT_ENV.upper()}")
        logger.info(f"  网关: {settings.GATEWAY_HOST}")
        logger.info(f"  并发用户: {settings.LOCUST_USERS}")
        logger.info(f"  运行时长: {settings.LOCUST_RUN_TIME}秒")
        logger.info(f"  Grafana监控: {'启用' if settings.ENABLE_GRAFANA_MONITORING else '禁用'}")
        logger.info(f"  SkyWalking监控: {'启用' if settings.ENABLE_SKYWALKING_MONITORING else '禁用'}")
        logger.info("-" * 60)
        logger.info("")

    def get_current_env(self) -> Optional[str]:
        """
        获取当前环境

        Returns:
            当前环境名称
        """
        return self.current_env or settings.CURRENT_ENV


# 全局环境管理器实例
_environment_manager = EnvironmentManager()


def select_environment(env: Optional[str] = None, force_interactive: bool = True) -> str:
    """
    选择运行环境的便捷函数

    Args:
        env: 指定的环境（uat/prod），如果为 None 则交互式选择
        force_interactive: 是否强制交互式选择（忽略 env 参数）

    Returns:
        选择的环境名称
    """
    return _environment_manager.select_environment(env, force_interactive)


def print_env_info():
    """打印环境信息的便捷函数"""
    _environment_manager.print_env_info()


def get_current_env() -> Optional[str]:
    """
    获取当前环境的便捷函数

    Returns:
        当前环境名称
    """
    return _environment_manager.get_current_env()
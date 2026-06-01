# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : portal_target.py
# @Software: PyCharm

"""PortalTarget - 门户网站目标实现"""
import yaml
from pathlib import Path
from typing import List
from recorder.targets.base_target import BaseTarget


class PortalTarget(BaseTarget):
    """门户网站目标实现"""

    def __init__(self, env: str = "uat", need_login: bool = False) -> None:
        """初始化门户目标

        Args:
            env: 环境 (uat | prod)
            need_login: 是否需要登录

        Raises:
            ValueError: 如果 env 参数无效
            FileNotFoundError: 如果配置文件不存在
        """
        if env not in ("uat", "prod"):
            raise ValueError(f"Invalid environment: {env}. Must be 'uat' or 'prod'")

        self.env = env
        self.need_login = need_login
        self._config = self._load_config()

        if env not in self._config.get("environments", {}):
            raise ValueError(f"Environment '{env}' not found in config")

        self._base_url = self._config["environments"][env]["base_url"]

    def _load_config(self) -> dict:
        """加载配置文件

        Raises:
            FileNotFoundError: 如果配置文件不存在
            yaml.YAMLError: 如果 YAML 格式错误
        """
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Config file not found: {self.config_path}")
        except yaml.YAMLError as e:
            raise yaml.YAMLError(f"Invalid YAML format in {self.config_path}: {e}")

    @property
    def name(self) -> str:
        return f"门户网站 ({self.env.upper()})"

    @property
    def config_path(self) -> Path:
        return Path("config/targets/portal.yaml")

    @property
    def base_url(self) -> str:
        """返回基础 URL"""
        return self._base_url

    def get_login_handler(self):
        """返回登录处理器（如果需要登录）"""
        if not self.need_login:
            return None

        # 门户网站需要登录，使用现有的 LoginHandler
        from recorder.login_handler import LoginHandler
        from config import settings

        return LoginHandler(
            username=settings.USERNAME,
            password=settings.PASSWORD
        )

    def get_login_url(self) -> str | None:
        """返回登录 URL（如果需要登录）"""
        if not self.need_login:
            return None

        env_config = self._config["environments"][self.env]
        return env_config["login"]["login_url"]

    def get_success_url_keyword(self) -> str | None:
        """返回登录成功 URL 关键字（如果需要登录）"""
        if not self.need_login:
            return None

        env_config = self._config["environments"][self.env]
        return env_config["login"]["success_url_keyword"]

    def get_regions(self) -> List[str]:
        """返回要遍历的区域列表"""
        return self._config["regions"]

    def get_selector_config_path(self) -> Path:
        """返回选择器配置文件路径"""
        return Path(self._config["selector_config"])

    def get_report_generator(self):
        """返回报告生成器实例"""
        from runner.portal_report_generator import PortalReportGenerator
        return PortalReportGenerator(output_dir=self.get_output_dir())

    def get_output_dir(self) -> Path:
        """返回输出目录"""
        return Path(self._config["output_dir"])

    @property
    def features(self) -> dict:
        """返回功能特性标识"""
        return self._config["features"]

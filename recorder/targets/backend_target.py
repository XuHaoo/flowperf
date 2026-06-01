# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : backend_target.py
# @Software: PyCharm

"""BackendTarget - 后台系统目标实现"""
from pathlib import Path
from typing import List, Any
from recorder.targets.base_target import BaseTarget
from recorder.login_handler import LoginHandler
from config import settings


class BackendTarget(BaseTarget):
    """后台系统目标实现（封装现有逻辑）"""

    @property
    def name(self) -> str:
        return "后台系统"

    @property
    def config_path(self) -> Path:
        return Path("config/auto_click_selectors.yaml")

    def get_login_handler(self) -> LoginHandler:
        """返回后台登录处理器"""
        return LoginHandler(settings.USERNAME, settings.PASSWORD)

    def get_login_url(self) -> str:
        """返回后台登录 URL"""
        return settings.LOGIN_URL

    def get_success_url_keyword(self) -> str:
        """返回后台登录成功 URL 关键字"""
        return settings.LOGIN_SUCCESS_URL_KEYWORD

    def get_regions(self) -> List[str]:
        """返回后台遍历区域"""
        return ["top_nav", "left_menu", "page_tab"]

    def get_selector_config_path(self) -> Path:
        """返回后台选择器配置"""
        return Path("config/auto_click_selectors.yaml")

    def get_report_generator(self) -> Any:
        """返回后台报告生成器"""
        from runner.report_generator import generate
        return generate

    def get_output_dir(self) -> Path:
        """返回后台输出目录"""
        return settings.HAR_OUTPUT_DIR

    @property
    def features(self) -> dict:
        """后台系统需要完整流程"""
        return {
            "need_script_generation": True,
            "need_load_test": True,
            "only_click_and_report": False
        }

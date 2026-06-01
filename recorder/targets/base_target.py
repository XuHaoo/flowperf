# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : base_target.py
# @Software: PyCharm

"""BaseTarget - 目标网站抽象基类"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List, TYPE_CHECKING, Any
if TYPE_CHECKING:
    from recorder.login_handler import LoginHandler


class BaseTarget(ABC):
    """目标网站抽象基类

    封装网站特定逻辑：
    - 登录方式
    - 区域定义
    - 选择器配置路径
    - 报告生成器
    - 功能特性标识
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """网站名称（用于显示）"""
        pass

    @property
    @abstractmethod
    def config_path(self) -> Path:
        """YAML 配置文件路径"""
        pass

    @abstractmethod
    def get_login_handler(self) -> Optional['LoginHandler']:
        """返回登录处理器，None 表示无需登录"""
        pass

    @abstractmethod
    def get_login_url(self) -> str:
        """返回登录页面 URL"""
        pass

    @abstractmethod
    def get_success_url_keyword(self) -> str:
        """返回登录成功后 URL 的关键字"""
        pass

    @abstractmethod
    def get_regions(self) -> List[str]:
        """返回要遍历的区域列表"""
        pass

    @abstractmethod
    def get_selector_config_path(self) -> Path:
        """返回选择器配置文件路径"""
        pass

    @abstractmethod
    def get_report_generator(self) -> Any:
        """返回报告生成器实例"""
        pass

    @abstractmethod
    def get_output_dir(self) -> Path:
        """返回输出目录"""
        pass

    @property
    @abstractmethod
    def features(self) -> dict:
        """返回功能特性标识

        Returns:
            {
                "need_script_generation": bool,
                "need_load_test": bool,
                "only_click_and_report": bool
            }
        """
        pass

# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : credentials.py
# @Software: PyCharm

"""
凭证管理模块
处理用户认证、Token 获取和刷新
"""
import getpass
import os
from typing import Dict, Optional, Tuple

import requests
import urllib3

from config import settings
from utils.logger import get_logger

urllib3.disable_warnings()

logger = get_logger(__name__)


class CredentialsManager:
    """凭证管理器"""

    def __init__(self):
        self.username = None
        self.password = None
        self.token = None

    def get_credentials(self) -> Tuple[str, str]:
        """
        获取用户凭证（账号和密码）

        Returns:
            (username, password) 元组
        """
        if self.username and self.password:
            return self.username, self.password

        # 从配置或环境变量获取
        username = settings.USERNAME or input("请输入账号: ").strip()
        password = settings.PASSWORD or getpass.getpass("请输入密码: ")

        # 缓存凭证
        self.username = username
        self.password = password

        return username, password

    def refresh_token(self, headers: Dict[str, str]) -> Dict[str, str]:
        """
        通过登录接口获取最新 Token 并更新 headers

        Args:
            headers: 原始请求头

        Returns:
            更新后的请求头
        """
        # 获取账号密码
        username = os.getenv("PF_USERNAME") or settings.USERNAME
        password = os.getenv("PF_PERF_PASSWORD") or settings.PERF_PASSWORD
        login_api = settings.PERF_LOGIN_API

        if not username or not password:
            logger.warning("未配置账号密码，无法自动获取 Token")
            logger.warning("请在 .env 中配置 PF_USERNAME 和 PF_PERF_PASSWORD")
            return headers

        try:
            logger.info(f"正在登录获取最新 Token (账号: {username})...")

            # 调用登录接口
            resp = requests.post(
                login_api,
                json={"account": username, "password": password},
                headers={
                    "channel": "1",
                    "source": "workbench",
                    "content-type": "application/json",
                },
                timeout=10,
                verify=False,
            )

            if resp.status_code == 200:
                data = resp.json()
                # data 字段直接就是 Token 字符串
                new_token = data.get("data", "")

                if new_token and isinstance(new_token, str):
                    # 更新 headers 中的 Token
                    updated_headers = self._update_token_in_headers(headers, new_token)
                    logger.info(f"Token 已更新: {new_token[:30]}...")

                    # 缓存 Token
                    self.token = new_token

                    return updated_headers
                else:
                    logger.warning("登录响应中未找到 Token")
                    return headers
            else:
                logger.warning(f"登录失败，状态码: {resp.status_code}")
                return headers

        except Exception as e:
            logger.warning(f"Token 刷新失败: {e}")
            logger.warning("将使用 HAR 文件中的原始 Token（可能已过期）")
            return headers

    def _update_token_in_headers(self, headers: Dict[str, str], new_token: str) -> Dict[str, str]:
        """
        更新 headers 中的 Token

        Args:
            headers: 原始请求头
            new_token: 新的 Token

        Returns:
            更新后的请求头
        """
        updated_headers = headers.copy()

        # 尝试更新已存在的 Token 字段
        token_keys = ("AccessToken", "accessToken", "Accesstoken", "X-Token", "token")

        for key in token_keys:
            # 不区分大小写查找
            actual_key = next(
                (k for k in updated_headers.keys() if k.lower() == key.lower()),
                None
            )
            if actual_key:
                updated_headers[actual_key] = new_token
                return updated_headers

        # 如果没有找到现有的 Token 字段，添加 Accesstoken
        updated_headers["Accesstoken"] = new_token
        return updated_headers


# 全局凭证管理器实例
_credentials_manager = CredentialsManager()


def get_credentials() -> Tuple[str, str]:
    """
    获取用户凭证的便捷函数

    Returns:
        (username, password) 元组
    """
    return _credentials_manager.get_credentials()


def refresh_token(headers: Dict[str, str]) -> Dict[str, str]:
    """
    刷新 Token 的便捷函数

    Args:
        headers: 原始请求头

    Returns:
        更新后的请求头
    """
    return _credentials_manager.refresh_token(headers)
# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : swagger_matcher.py
# @Software: PyCharm

"""
parser/swagger_matcher.py

Swagger 接口名称匹配器。
职责：
  1. 根据 server_name 拉取对应的 Swagger JSON
  2. 将 HAR 中的接口路径与 Swagger paths 进行匹配
  3. 返回接口业务名称（description > summary > 路径末段）

扩展说明：
  - 支持 v2 / v3 Swagger 规范
  - 内置缓存，同一服务只拉取一次
  - 网络失败时优雅降级，使用路径末段作为接口名
"""

from typing import Dict, Optional
from urllib.parse import urlparse

import requests

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class SwaggerMatcher:
    """
    Swagger 接口名称匹配器。

    使用示例：
        matcher = SwaggerMatcher()
        name = matcher.get_name("user-service", "/api/v1/user/list", "GET")
    """

    def __init__(
        self,
        gateway_host: str = settings.GATEWAY_HOST,
        swagger_url_template: str = settings.SWAGGER_URL_TEMPLATE,
        timeout: int = settings.SWAGGER_TIMEOUT,
        cache_enabled: bool = settings.SWAGGER_CACHE_ENABLED,
        auth_headers: Dict[str, str] = None,
    ):
        """
        Args:
            gateway_host:          网关域名
            swagger_url_template:  Swagger URL 模板，含 {server_name} 占位符
            timeout:               HTTP 请求超时（秒）
            cache_enabled:         是否缓存 Swagger 响应
            auth_headers:          请求 Swagger 时携带的认证头（部分环境需要）
        """
        self.gateway_host = gateway_host
        self.swagger_url_template = swagger_url_template
        self.timeout = timeout
        self.cache_enabled = cache_enabled
        self.auth_headers = auth_headers or {}
        self._cache: Dict[str, Optional[dict]] = {}  # server_name -> swagger_spec

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def get_name(self, server_name: str, swagger_path: str, method: str) -> str:
        """
        获取接口业务名称。

        Args:
            server_name:   服务名，如 "user-service"
            swagger_path:  从 api 段开始的路径，如 "/api/v1/user/list"
            method:        HTTP 方法，如 "GET"

        Returns:
            接口业务名称字符串
        """
        spec = self._fetch_spec(server_name)
        if spec is None:
            return self._fallback_name(swagger_path)

        name = self._match_path(spec, swagger_path, method)
        return name

    def get_service_name(self, server_name: str) -> Optional[str]:
        """
        从 Swagger 的 info.description 字段获取真实服务名称。

        Args:
            server_name: 服务名（路由名），如 "user-service"

        Returns:
            真实服务名称，如 "user" 或 "user-biz"，失败返回 None
        """
        spec = self._fetch_spec(server_name)
        if spec is None:
            return None

        # 从 info.description 提取服务名
        info = spec.get("info", {})
        description = info.get("description", "")

        if description:
            # 清理 description，提取服务名
            # "customer-search 接口详细文档" -> "customer-search"
            # "user 接口" -> "user"
            service_name = self._extract_service_from_description(description)
            if service_name:
                logger.info(f"从 Swagger 提取服务名 [{server_name}]: {service_name}")
                return service_name

        # 降级：尝试从 info.title 提取
        title = info.get("title", "")
        if title:
            # "customer-search 接口" -> "customer-search"
            # "User Service API" -> "user-service"
            service_name = self._extract_service_from_description(title)
            if service_name:
                logger.info(f"从 Swagger title 提取服务名 [{server_name}]: {service_name}")
                return service_name

        return None

    @staticmethod
    def _extract_service_from_description(text: str) -> Optional[str]:
        """
        从描述文本中提取服务名

        示例：
        "customer-search 接口详细文档" -> "customer-search"
        "user 接口" -> "user"
        "User Service API" -> "user-service"
        """
        if not text:
            return None

        # 去除常见的后缀词
        remove_words = [
            "接口详细文档",
            "接口文档",
            "详细文档",
            "接口",
            "API",
            "api",
            "Service",
            "service",
            "服务",
            "微服务",
        ]

        result = text.strip()
        for word in remove_words:
            result = result.replace(word, "")

        # 清理空格和特殊字符
        result = result.strip().strip("-").strip()

        # 转换为小写，替换空格为连字符
        result = result.lower().replace(" ", "-")

        return result if result else None

    def get_all_service_names(self, server_names: list) -> Dict[str, Optional[str]]:
        """
        批量获取多个服务的真实服务名称。

        Args:
            server_names: 服务名列表（路由名），如 ["user-service", "order-service"]

        Returns:
            {路由名: 真实服务名} 字典，如 {"user-service": "user", "order-service": "order-biz"}
        """
        # 先预加载所有 Swagger 文档
        self.preload(server_names)

        # 提取服务名
        service_mapping = {}
        for server_name in server_names:
            real_service = self.get_service_name(server_name)
            service_mapping[server_name] = real_service

        return service_mapping

    def preload(self, server_names: list) -> None:
        """
        批量预加载多个服务的 Swagger 文档（并发拉取）。

        Args:
            server_names: 服务名列表
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        unique = list(dict.fromkeys(server_names))  # 去重保序
        with ThreadPoolExecutor(max_workers=min(len(unique), 8)) as pool:
            futures = {pool.submit(self._fetch_spec, name): name for name in unique}
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logger.warning(f"预加载 Swagger 异常 [{futures[future]}]: {e}")

    # ------------------------------------------------------------------ #
    #  私有方法
    # ------------------------------------------------------------------ #

    def _fetch_spec(self, server_name: str) -> Optional[dict]:
        """拉取并缓存指定服务的 Swagger JSON"""
        if self.cache_enabled and server_name in self._cache:
            return self._cache[server_name]

        url = self.swagger_url_template.format(server_name=server_name)

        try:
            resp = requests.get(url, headers=self.auth_headers, timeout=self.timeout, verify=False)

            # 只打印 URL 和状态码
            logger.info(f"Swagger [{server_name}]: {url} - {resp.status_code}")

            resp.raise_for_status()

            # 尝试解析 JSON
            try:
                spec = resp.json()
            except ValueError as e:
                logger.warning(f"Swagger JSON 解析失败 [{server_name}]: {e}")
                spec = None

            # 校验是否为合法 Swagger 文档
            if spec and "paths" not in spec and "swagger" not in spec and "openapi" not in spec:
                logger.warning(f"Swagger 响应格式异常 [{server_name}]: {url}")
                spec = None

        except requests.exceptions.ConnectionError as e:
            logger.warning(f"Swagger 连接失败 [{server_name}]: {url}")
            logger.warning(f"错误详情: {e}")
            spec = None
        except requests.exceptions.Timeout:
            logger.warning(f"Swagger 请求超时 [{server_name}]: {url}")
            spec = None
        except requests.exceptions.HTTPError as e:
            logger.warning(f"Swagger HTTP 错误 [{server_name}]: {e.response.status_code}")
            logger.warning(f"URL: {url}")
            logger.warning(f"响应内容: {e.response.text[:500]}")
            spec = None
        except Exception as e:
            logger.warning(f"Swagger 加载异常 [{server_name}]: {e}")
            logger.warning(f"URL: {url}")
            import traceback

            logger.debug(traceback.format_exc())
            spec = None

        if self.cache_enabled:
            self._cache[server_name] = spec
        return spec

    def _match_path(self, spec: dict, path: str, method: str) -> str:
        """
        在 Swagger spec 中匹配路径，返回业务名称。
        优先级：description > summary > 路径末段
        """
        paths: dict = spec.get("paths", {})
        method_lower = method.lower()
        target_segments = path.split("/")

        # 1. 精确匹配
        if path in paths and method_lower in paths[path]:
            return self._extract_name(paths[path][method_lower], path)

        # 2. 路径参数模板匹配（{id} / {uuid} 等参数段）
        for swagger_path, operations in paths.items():
            if method_lower not in operations:
                continue

            swagger_segments = swagger_path.split("/")
            if len(target_segments) != len(swagger_segments):
                continue

            # 逐段比较：Swagger 参数段 {xxx} 可匹配任意内容
            matched = all(
                s_seg.startswith("{") and s_seg.endswith("}") or t_seg == s_seg
                for t_seg, s_seg in zip(target_segments, swagger_segments)
            )
            if matched:
                return self._extract_name(operations[method_lower], path)

        # 3. 兜底：使用路径末段
        logger.debug(f"Swagger 未匹配到路径: {method} {path}")
        return self._fallback_name(path)

    @staticmethod
    def _extract_name(operation: dict, fallback: str) -> str:
        """从 operation 对象中提取业务名称"""
        return operation.get("description") or operation.get("summary") or fallback

    @staticmethod
    def _fallback_name(path: str) -> str:
        """兜底名称：取路径末段，去掉数字 ID"""
        segments = [s for s in path.rstrip("/").split("/") if s]
        # 过滤掉纯数字段（路径参数值）
        name_segments = [s for s in segments if not s.isdigit()]
        return name_segments[-1] if name_segments else path

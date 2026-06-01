# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 17:03
# @Author  : xuhaoo
# @File    : har_parser.py
# @Software: PyCharm

"""
parser/har_parser.py

HAR 文件解析器。
职责：
  1. 读取 HAR JSON 文件
  2. 过滤无关请求（静态资源、黑名单 URL、非 GET 请求等）
  3. 去重（相同 method + path 只保留一条）
  4. 提取每条请求的：server_name、完整路径、Swagger路径、query参数
  5. 调用 SwaggerMatcher 补充接口业务名称
  6. 返回结构化的 ApiEntry 列表

扩展说明：
  - 后续支持 POST 接口压测时，在此扩展 body 提取逻辑
  - 需要替换特定参数为变量时，在此加 param_rewriter 钩子
"""

import json
import keyword
import re
from collections import defaultdict
from dataclasses import dataclass, field
from parser.header_extractor import HeaderExtractor
from parser.swagger_matcher import SwaggerMatcher
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from config import settings
from config.ignore_rules import should_ignore
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ApiEntry:
    """
    单个接口的完整描述信息。
    作为 HAR 解析结果的标准数据结构，传递给 generator 使用。
    """

    name: str  # 接口业务名称（来自 Swagger）
    func_name: str  # Python 函数名（name 转换后）
    method: str  # HTTP 方法
    full_path: str  # 含 server_name 的完整路径，供 Locust 请求
    swagger_path: str  # 从 api 段开始的路径，供 Swagger 匹配
    server_name: str  # 服务名
    host: str = ""  # 原始 scheme://netloc，供报告展示完整 URL
    har_status: int = 0  # HAR 录制时的响应状态码
    params: Dict[str, str] = field(default_factory=dict)  # query 参数
    weight: int = 1  # 在 HAR 中出现次数，转为 @task weight
    source: str = ""  # 接口请求来源（来自 HAR request headers.source）


class HarParser:
    """
    HAR 文件解析器。

    使用示例：
        parser = HarParser("./har_files/example_20240101.har")
        headers, entries = parser.parse()
    """

    def __init__(
        self,
        har_file_path: str | Path,
        allowed_methods: set = None,
        swagger_matcher: Optional[SwaggerMatcher] = None,
        header_extractor: Optional[HeaderExtractor] = None,
    ):
        """
        Args:
            har_file_path:     HAR 文件路径
            allowed_methods:   允许的 HTTP 方法集合（默认读取 settings）
            swagger_matcher:   Swagger 匹配器（None 则使用默认配置创建）
            header_extractor:  Header 提取器（None 则使用默认配置创建）
        """
        self.har_file_path = Path(har_file_path)
        self.allowed_methods = allowed_methods or settings.ALLOWED_METHODS
        self.swagger_matcher = swagger_matcher or SwaggerMatcher()
        self.header_extractor = header_extractor or HeaderExtractor()

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def parse(self) -> Tuple[Dict[str, str], List[ApiEntry]]:
        """
        解析 HAR 文件，返回 headers 和接口列表。

        Returns:
            (headers, api_entries)
            - headers:     提取的认证+公共头
            - api_entries: 去重、匹配后的接口列表
        """
        logger.info(f"加载 HAR 文件: {self.har_file_path}")
        har_data = self._load_har()
        entries = har_data.get("log", {}).get("entries", [])

        if not entries:
            raise ValueError(f"HAR 文件中没有请求记录: {self.har_file_path}")

        logger.info(f"HAR 总请求数: {len(entries)}")

        # Step 1: 提取认证头
        logger.info("── Step 1: 提取认证 Headers")
        headers = self.header_extractor.extract(entries)
        # 将认证头注入 SwaggerMatcher（部分环境 Swagger 需要鉴权）
        self.swagger_matcher.auth_headers = headers

        # Step 2: 过滤 + 去重
        logger.info("── Step 2: 过滤 & 去重接口")
        filtered = self._filter_and_dedup(entries)
        logger.info(f"过滤后有效接口: {len(filtered)} 条")

        # Step 3: Swagger 接口名匹配
        logger.info("── Step 3: Swagger 接口名匹配")
        # 并发预加载所有涉及服务的 Swagger 文档
        server_names = list(
            {
                self._extract_server_name(
                    [p for p in urlparse(e["request"]["url"]).path.split("/") if p]
                )
                for e, _ in filtered
            }
        )
        if server_names:
            logger.info(f"并发预加载 {len(server_names)} 个服务的 Swagger 文档...")
            self.swagger_matcher.preload(server_names)
        api_entries = self._build_entries(filtered)
        logger.info(f"接口解析完成: {len(api_entries)} 条")

        return headers, api_entries

    # ------------------------------------------------------------------ #
    #  私有方法
    # ------------------------------------------------------------------ #

    def _load_har(self) -> dict:
        if not self.har_file_path.exists():
            raise FileNotFoundError(f"HAR 文件不存在: {self.har_file_path}")
        with open(self.har_file_path, encoding="utf-8") as f:
            return json.load(f)

    def _filter_and_dedup(self, entries: list) -> List[Tuple[dict, int]]:
        """
        过滤无关请求并去重。

        Returns:
            [(entry, count)] —— entry 为原始 HAR entry，count 为出现次数
        """
        counter: Dict[str, int] = defaultdict(int)
        first_seen: Dict[str, dict] = {}  # dedup_key -> entry

        for entry in entries:
            req = entry.get("request", {})
            method: str = req.get("method", "").upper()
            url: str = req.get("url", "")

            # 只处理允许的 HTTP 方法
            if method not in self.allowed_methods:
                continue

            # URL 黑名单过滤
            if should_ignore(url):
                continue

            # 去重 key：method + 路径（去掉 query string）
            parsed = urlparse(url)
            dedup_key = f"{method}:{parsed.netloc}{parsed.path}"

            counter[dedup_key] += 1
            if dedup_key not in first_seen:
                first_seen[dedup_key] = entry

        return [
            (
                entry,
                counter[
                    f"{entry['request']['method'].upper()}:{urlparse(entry['request']['url']).netloc}{urlparse(entry['request']['url']).path}"
                ],
            )
            for entry in first_seen.values()
        ]

    def _build_entries(self, filtered: List[Tuple[dict, int]]) -> List[ApiEntry]:
        """构建 ApiEntry 列表，补充 server_name 和 Swagger 接口名"""
        results: List[ApiEntry] = []
        seen_func_names: Dict[str, int] = {}

        for entry, weight in filtered:
            req = entry.get("request", {})
            resp = entry.get("response", {})
            method = req.get("method", "").upper()
            url = req.get("url", "")
            har_status = resp.get("status", 0)

            parsed = urlparse(url)
            path_parts = [p for p in parsed.path.split("/") if p]

            if not path_parts:
                continue

            # 提取 server_name 和路径
            server_name = self._extract_server_name(path_parts)
            swagger_path = self._extract_swagger_path(path_parts)
            full_path = "/" + "/".join(path_parts)

            # 提取 query 参数
            params = {k: v[0] for k, v in parse_qs(parsed.query, keep_blank_values=True).items()}
            source = self._extract_source(req.get("headers", []))

            # Swagger 接口名匹配
            name = self.swagger_matcher.get_name(server_name, swagger_path, method)

            # 生成合法 Python 函数名（保留中文和字母数字下划线）
            func_name = self._to_func_name(name, seen_func_names)

            entry_obj = ApiEntry(
                name=name,
                func_name=func_name,
                method=method,
                full_path=full_path,
                swagger_path=swagger_path,
                server_name=server_name,
                host=f"{parsed.scheme}://{parsed.netloc}",
                har_status=har_status,
                params=params,
                weight=weight,
                source=source,
            )
            results.append(entry_obj)
            logger.info(f"  [{method}] {name}  →  {full_path}")

        return results

    # ------------------------------------------------------------------ #
    #  server_name 识别（核心逻辑，来源于 HARConverter）
    # ------------------------------------------------------------------ #

    @staticmethod
    def _extract_server_name(path_parts: List[str]) -> str:
        """
        以 'api' 段为锚点，取其前一段作为 server_name。
        覆盖场景：
          /user-service/api/v1/user/list      → user-service
          /user-service/v1/api/user/list      → user-service
          /gateway/order-service/api/v1/query → order-service
        """
        if "api" in path_parts:
            idx = path_parts.index("api")
            if idx > 0:
                return path_parts[idx - 1]
        # 兜底：取第一段
        return path_parts[0] if path_parts else ""

    @staticmethod
    def _extract_swagger_path(path_parts: List[str]) -> str:
        """
        提取从 'api' 段开始的路径，用于 Swagger 匹配。
        /user-service/api/v1/user/list → /api/v1/user/list
        """
        if "api" in path_parts:
            idx = path_parts.index("api")
            return "/" + "/".join(path_parts[idx:])
        return "/" + "/".join(path_parts)

    @staticmethod
    def _to_func_name(name: str, seen: Dict[str, int]) -> str:
        """
        将接口名转为合法、唯一的 Python 函数名。
        - 保留中文、字母、数字、下划线
        - 连续特殊字符替换为单下划线
        - 同名函数自动追加序号
        """
        # 替换非法字符为下划线
        func = re.sub(r"[^\w\u4e00-\u9fff]+", "_", name).strip("_")
        if not func:
            func = "unnamed_api"
        if func[0].isdigit() or keyword.iskeyword(func):
            func = f"api_{func}"

        # 处理重名
        base = func
        if base in seen:
            seen[base] += 1
            func = f"{base}_{seen[base]}"
        else:
            seen[base] = 0

        return func

    @staticmethod
    def _extract_source(headers: List[dict]) -> str:
        """
        从 HAR request headers 中提取 source 字段值（大小写不敏感）。
        未命中时返回空字符串，调用方决定是否回退共享 header。
        """
        for header in headers:
            raw_name = (header.get("name") or header.get("key") or "").strip().lower()
            if raw_name == "source":
                return (header.get("value") or "").strip()
        return ""

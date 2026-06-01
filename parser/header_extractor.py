# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : header_extractor.py
# @Software: PyCharm

"""
parser/header_extractor.py

从 HAR 请求列表中提取认证 Header 和公共 Header。

扩展说明：
  - 需要支持新的认证字段？在 settings.AUTH_HEADER_CANDIDATES 中追加
  - 需要特殊解析逻辑（如从响应体中提取 token）？在此文件扩展
"""

from typing import Dict, List

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class HeaderExtractor:
    """
    从 HAR entries 中提取：
      1. 认证 Header（Authorization / X-Token / Cookie 等）
      2. 公共 Header（Content-Type / Accept 等）
    """

    def __init__(
        self,
        auth_candidates: List[str] = None,
        common_candidates: List[str] = None,
    ):
        """
        Args:
            auth_candidates:   认证 Header 候选字段名列表（优先级从高到低）
            common_candidates: 公共 Header 候选字段名列表
        """
        self.auth_candidates = [
            k.lower() for k in (auth_candidates or settings.AUTH_HEADER_CANDIDATES)
        ]
        self.common_candidates = [
            k.lower() for k in (common_candidates or settings.COMMON_HEADER_CANDIDATES)
        ]

    def extract(self, entries: list) -> Dict[str, str]:
        """
        遍历所有 HAR entries，提取认证头和公共头，合并返回。

        策略：
          - 遍历全部请求，不提前退出，确保低频字段（如 accessToken）也能被命中
          - 同一字段名只取第一次出现的值（登录后首个请求的 token 最新）
          - Header 名大小写不敏感，统一用小写匹配，保留原始大小写输出

        Returns:
            {Header原始名: Header值} 字典
        """
        found_auth: Dict[str, tuple] = {}  # lower_key -> (original_key, value)
        found_common: Dict[str, tuple] = {}  # lower_key -> (original_key, value)
        # 调试用：记录所有扫描到的 header 名，方便排查遗漏字段
        all_header_names: set = set()

        for entry in entries:
            headers: List[Dict] = entry.get("request", {}).get("headers", [])
            for h in headers:
                raw_name: str = h.get("name") or h.get("key") or ""
                value: str = h.get("value") or ""
                lower_name = raw_name.lower()

                if not raw_name or not value:
                    continue

                all_header_names.add(lower_name)

                # 认证头：同名只取首次出现的值
                if lower_name in self.auth_candidates and lower_name not in found_auth:
                    found_auth[lower_name] = (raw_name, value)
                    logger.debug(f"  命中认证 Header: {raw_name} = {value[:20]}...")

                # 公共头：同名只取首次出现的值
                if lower_name in self.common_candidates and lower_name not in found_common:
                    found_common[lower_name] = (raw_name, value)

        logger.debug(f"HAR 中全部 Header 字段: {sorted(all_header_names)}")

        if not found_auth:
            msg = (
                "未在 HAR 中找到任何认证 Header！\n"
                f"  候选字段     : {self.auth_candidates}\n"
                f"  HAR 实际字段 : {sorted(all_header_names)}\n"
                "  → 请将实际认证字段名加入 config/settings.py 的 AUTH_HEADER_CANDIDATES"
            )
            logger.warning(msg)
        else:
            logger.info(f"命中认证 Headers: {[v[0] for v in found_auth.values()]}")

        # 合并：公共头在前，认证头在后（认证头覆盖同名公共头）
        result: Dict[str, str] = {}
        for lower_key, (raw_key, value) in found_common.items():
            result[raw_key] = value
        for lower_key, (raw_key, value) in found_auth.items():
            result[raw_key] = value

        logger.info(f"最终提取 Headers ({len(result)} 个): {list(result.keys())}")
        return result

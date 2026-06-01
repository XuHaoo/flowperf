# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : ignore_rules.py
# @Software: PyCharm

"""
config/ignore_rules.py

HAR 请求过滤规则。
独立成文件，方便后续针对不同业务模块扩展过滤逻辑，
无需修改核心解析代码。

使用方式：
    from config.ignore_rules import should_ignore
    if should_ignore(url):
        continue
"""

from typing import List

# ─────────────────────────────────────────────────────────────
#  URL 关键字黑名单
#  URL 中包含以下任意字符串时，跳过该请求
# ─────────────────────────────────────────────────────────────
IGNORE_URL_KEYWORDS: List[str] = [
    # ── 初始化 / 权限类（页面加载时自动触发，不属于业务查询）──
    "/socket.io/1",
    # ── 静态资源 ──────────────────────────────────────────────
    "/version.json",
    ".css",
    ".js",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".svg",
    ".map",
    ".eot",
    # ── 第三方域名 ────────────────────────────────────────────
    "miao.baidu.com",
    "apimaponline",
    # ── Swagger 文档（元数据接口，不应被压测）──────────────────
    "/v2/api-docs",
    "/v3/api-docs",
    "/api-docs",
    "/swagger-ui.html",
    "/swagger-ui/",
    "/swagger-resources",
    "/webjars/springfox",
    # ── 其他业务无关 ──────────────────────────────────────────
    "intentionInfo",
    "intentionList",
    "/flowentrynew",
]


# ─────────────────────────────────────────────────────────────
#  自定义过滤函数（复杂规则在此扩展）
# ─────────────────────────────────────────────────────────────


def should_ignore(url: str) -> bool:
    """
    判断该 URL 是否应被过滤掉。

    Args:
        url: 完整请求 URL

    Returns:
        True = 跳过该请求；False = 保留
    """
    if not url:
        return True

    # 关键字黑名单匹配
    if any(kw in url for kw in IGNORE_URL_KEYWORDS):
        return True

    # 只保留 http / https 请求
    if not url.startswith(("http://", "https://")):
        return True

    return False

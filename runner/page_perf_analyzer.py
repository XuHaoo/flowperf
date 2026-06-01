# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : page_perf_analyzer.py
# @Software: PyCharm

"""
runner/page_perf_analyzer.py

页面加载性能分析器（基于 HAR 文件）。
覆盖 15+ 核心性能指标：
  DNS/TCP/SSL 耗时、TTFB、资源加载排行、
  错误请求、资源类型分布、域名分布等。

直接解析 HAR JSON，不依赖 haralyzer 等第三方库。
"""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ResourceEntry:
    """单个请求的性能数据"""

    url: str
    domain: str
    path: str
    resource_type: str  # document/script/stylesheet/image/fetch/xhr/other
    method: str
    status: int
    size_bytes: int  # 响应体大小

    # 各阶段耗时（ms）
    dns_ms: float = 0.0
    tcp_ms: float = 0.0
    ssl_ms: float = 0.0
    ttfb_ms: float = 0.0  # Time To First Byte（等待时间）
    download_ms: float = 0.0
    total_ms: float = 0.0
    start_ms: float = 0.0  # 相对页面开始的偏移量

    @property
    def is_error(self) -> bool:
        return self.status >= 400 or self.status == 0

    @property
    def size_kb(self) -> float:
        return self.size_bytes / 1024


@dataclass
class PagePerfResult:
    """页面性能分析结论"""

    # 基本信息
    har_file: str = ""
    entry_count: int = 0
    error_count: int = 0
    total_size_kb: float = 0.0
    page_load_ms: float = 0.0  # 最后一个请求完成时间

    # 汇总耗时（均值）
    avg_dns_ms: float = 0.0
    avg_tcp_ms: float = 0.0
    avg_ssl_ms: float = 0.0
    avg_ttfb_ms: float = 0.0
    avg_download_ms: float = 0.0
    avg_total_ms: float = 0.0

    # 分布数据（供图表使用）
    by_type: Dict[str, dict] = field(default_factory=dict)  # 各类型：count/size/avg_ms
    by_domain: Dict[str, dict] = field(default_factory=dict)  # 各域名：count/size
    status_dist: Dict[str, int] = field(default_factory=dict)  # 状态码分布
    timing_phases: Dict[str, float] = field(default_factory=dict)  # 平均各阶段耗时

    # TOP 排行
    top_slow: List[dict] = field(default_factory=list)  # 最慢请求 TOP10
    top_large: List[dict] = field(default_factory=list)  # 最大资源 TOP10
    error_requests: List[dict] = field(default_factory=list)  # 错误请求

    # 分析结论
    issues: List[dict] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


class PagePerfAnalyzer:
    """
    页面性能分析器。

    使用示例：
        analyzer = PagePerfAnalyzer()
        result = analyzer.analyze(har_path)
    """

    # 资源类型映射：Content-Type → 友好名称
    _MIME_TYPE_MAP = {
        "text/html": "document",
        "application/javascript": "script",
        "text/javascript": "script",
        "text/css": "stylesheet",
        "image/": "image",
        "font/": "font",
        "application/json": "xhr/fetch",
        "text/plain": "text",
        "application/octet-stream": "binary",
    }

    def analyze(self, har_path: Path) -> Optional[PagePerfResult]:
        if not har_path.exists():
            logger.warning(f"HAR 文件不存在: {har_path}")
            return None
        try:
            har_data = json.loads(har_path.read_text(encoding="utf-8", errors="replace"))
        except Exception as e:
            logger.warning(f"读取 HAR 文件失败: {e}")
            return None

        entries_raw = har_data.get("log", {}).get("entries", [])
        if not entries_raw:
            logger.warning("HAR 文件中没有请求记录")
            return None

        result = PagePerfResult(har_file=har_path.name)
        entries = self._parse_entries(entries_raw)
        result.entry_count = len(entries)

        self._calc_summary(result, entries)
        self._calc_by_type(result, entries)
        self._calc_by_domain(result, entries)
        self._calc_status_dist(result, entries)
        self._calc_timing_phases(result, entries)
        self._calc_top_slow(result, entries)
        self._calc_top_large(result, entries)
        self._collect_errors(result, entries)
        self._gen_issues(result, entries)
        self._gen_suggestions(result)

        return result

    # ──────────────────────────────────────────────────────────
    #  解析 HAR entries
    # ──────────────────────────────────────────────────────────

    def _parse_entries(self, entries_raw: list) -> List[ResourceEntry]:
        results = []
        for e in entries_raw:
            req = e.get("request", {})
            resp = e.get("response", {})
            tim = e.get("timings", {})

            url = req.get("url", "")
            parsed = urlparse(url)
            status = resp.get("status", 0)
            size = resp.get("content", {}).get("size", 0) or resp.get("bodySize", 0) or 0

            # 资源类型
            mime = (resp.get("content", {}).get("mimeType") or "").lower()
            rtype = self._classify_type(mime, url)

            # 各阶段耗时（HAR 标准字段，单位 ms）
            dns = max(0.0, tim.get("dns", -1) if tim.get("dns", -1) >= 0 else 0.0)
            tcp = max(0.0, tim.get("connect", -1) if tim.get("connect", -1) >= 0 else 0.0)
            ssl = max(0.0, tim.get("ssl", -1) if tim.get("ssl", -1) >= 0 else 0.0)
            wait = max(0.0, tim.get("wait", 0))
            receive = max(0.0, tim.get("receive", 0))
            total = max(0.0, e.get("time", 0))

            results.append(
                ResourceEntry(
                    url=url,
                    domain=parsed.netloc,
                    path=parsed.path,
                    resource_type=rtype,
                    method=req.get("method", "GET"),
                    status=status,
                    size_bytes=max(0, size),
                    dns_ms=dns,
                    tcp_ms=tcp,
                    ssl_ms=ssl,
                    ttfb_ms=wait,
                    download_ms=receive,
                    total_ms=total,
                )
            )
        return results

    def _classify_type(self, mime: str, url: str) -> str:
        for prefix, rtype in self._MIME_TYPE_MAP.items():
            if mime.startswith(prefix):
                return rtype
        # 按 URL 扩展名兜底
        path = urlparse(url).path.lower()
        if any(path.endswith(e) for e in (".js",)):
            return "script"
        if any(path.endswith(e) for e in (".css",)):
            return "stylesheet"
        if any(path.endswith(e) for e in (".png", ".jpg", ".gif", ".webp", ".svg", ".ico")):
            return "image"
        if any(path.endswith(e) for e in (".woff", ".woff2", ".ttf", ".otf", ".eot")):
            return "font"
        return "other"

    # ──────────────────────────────────────────────────────────
    #  各维度计算
    # ──────────────────────────────────────────────────────────

    @staticmethod
    def _avg(lst):
        return sum(lst) / len(lst) if lst else 0.0

    def _calc_summary(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        r.error_count = sum(1 for e in entries if e.is_error)
        r.total_size_kb = sum(e.size_kb for e in entries)
        r.page_load_ms = sum(e.total_ms for e in entries)  # 串行累计（近似值）

        totals = [e.total_ms for e in entries if e.total_ms > 0]
        r.avg_total_ms = self._avg(totals)
        r.avg_dns_ms = self._avg([e.dns_ms for e in entries if e.dns_ms > 0])
        r.avg_tcp_ms = self._avg([e.tcp_ms for e in entries if e.tcp_ms > 0])
        r.avg_ssl_ms = self._avg([e.ssl_ms for e in entries if e.ssl_ms > 0])
        r.avg_ttfb_ms = self._avg([e.ttfb_ms for e in entries if e.ttfb_ms > 0])
        r.avg_download_ms = self._avg([e.download_ms for e in entries if e.download_ms > 0])

    def _calc_by_type(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        groups: Dict[str, list] = defaultdict(list)
        for e in entries:
            groups[e.resource_type].append(e)
        r.by_type = {
            t: {
                "count": len(lst),
                "size_kb": round(sum(e.size_kb for e in lst), 1),
                "avg_ms": round(self._avg([e.total_ms for e in lst if e.total_ms > 0]), 1),
            }
            for t, lst in sorted(groups.items(), key=lambda x: len(x[1]), reverse=True)
        }

    def _calc_by_domain(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        groups: Dict[str, list] = defaultdict(list)
        for e in entries:
            if e.domain:
                groups[e.domain].append(e)
        # 只取 TOP 10 域名
        top = sorted(groups.items(), key=lambda x: len(x[1]), reverse=True)[:10]
        r.by_domain = {
            d: {
                "count": len(lst),
                "size_kb": round(sum(e.size_kb for e in lst), 1),
                "avg_ms": round(self._avg([e.total_ms for e in lst if e.total_ms > 0]), 1),
            }
            for d, lst in top
        }

    def _calc_status_dist(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        c: Counter = Counter()
        for e in entries:
            bucket = f"{e.status // 100}xx" if e.status >= 100 else "unknown"
            c[bucket] += 1
        r.status_dist = dict(c.most_common())

    def _calc_timing_phases(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        r.timing_phases = {
            "DNS 解析": round(r.avg_dns_ms, 1),
            "TCP 连接": round(r.avg_tcp_ms, 1),
            "SSL 握手": round(r.avg_ssl_ms, 1),
            "等待(TTFB)": round(r.avg_ttfb_ms, 1),
            "数据下载": round(r.avg_download_ms, 1),
        }

    def _calc_top_slow(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        slow = sorted(
            [e for e in entries if e.total_ms > 0], key=lambda e: e.total_ms, reverse=True
        )[:10]
        r.top_slow = [
            {
                "url": e.url[:100],
                "type": e.resource_type,
                "total_ms": round(e.total_ms),
                "ttfb_ms": round(e.ttfb_ms),
                "size_kb": round(e.size_kb, 1),
                "status": e.status,
            }
            for e in slow
        ]

    def _calc_top_large(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        large = sorted(
            [e for e in entries if e.size_bytes > 0], key=lambda e: e.size_bytes, reverse=True
        )[:10]
        r.top_large = [
            {
                "url": e.url[:100],
                "type": e.resource_type,
                "size_kb": round(e.size_kb, 1),
                "total_ms": round(e.total_ms),
                "status": e.status,
            }
            for e in large
        ]

    def _collect_errors(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        r.error_requests = [
            {
                "url": e.url[:120],
                "status": e.status,
                "type": e.resource_type,
                "ms": round(e.total_ms),
            }
            for e in entries
            if e.is_error
        ][
            :30
        ]  # 最多展示 30 条

    def _gen_issues(self, r: PagePerfResult, entries: List[ResourceEntry]) -> None:
        if r.error_count > 0:
            r.issues.append(
                {"level": "danger", "text": f"存在 {r.error_count} 个错误请求（HTTP 4xx/5xx）"}
            )
        if r.avg_ttfb_ms > 500:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"平均 TTFB {r.avg_ttfb_ms:.0f}ms 偏高（建议 < 200ms），服务端响应较慢",
                }
            )
        if r.avg_dns_ms > 100:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"平均 DNS 解析 {r.avg_dns_ms:.0f}ms 偏高，建议检查 DNS 配置或启用预解析",
                }
            )
        if r.avg_ssl_ms > 200:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"平均 SSL 握手 {r.avg_ssl_ms:.0f}ms 偏高，建议启用 TLS Session 复用",
                }
            )
        large = [e for e in entries if e.size_kb > 500]
        if large:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"存在 {len(large)} 个超过 500KB 的大资源，建议压缩或拆包",
                }
            )
        # 慢 API 接口（XHR/Fetch）
        slow_api = [e for e in entries if e.resource_type == "xhr/fetch" and e.total_ms > 1000]
        if slow_api:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"存在 {len(slow_api)} 个 API 接口响应超过 1s，影响用户体验",
                }
            )

    def _gen_suggestions(self, r: PagePerfResult) -> None:
        sugg = []
        if r.avg_ttfb_ms > 500:
            sugg.append("TTFB 偏高：排查服务端数据库查询、缓存命中率，考虑启用 CDN")
        if r.avg_dns_ms > 100:
            sugg.append("DNS 耗时高：在页面 <head> 中添加 dns-prefetch 预解析关键域名")
        if r.avg_ssl_ms > 200:
            sugg.append("SSL 握手慢：配置服务端 Session Ticket 复用，减少握手次数")
        by_type = r.by_type
        if by_type.get("image", {}).get("size_kb", 0) > 1000:
            sugg.append("图片体积较大：使用 WebP 格式并开启懒加载，减少首屏加载量")
        if by_type.get("script", {}).get("size_kb", 0) > 500:
            sugg.append("JS 体积较大：启用 Tree Shaking 和代码分割（Code Splitting）")
        if r.error_count > 0:
            sugg.append("存在错误请求：优先排查 5xx 接口的服务端日志，4xx 检查接口路径和权限")
        if not sugg:
            sugg.append("页面加载性能良好，关注后续业务接口的响应时间优化")
        r.suggestions = sugg

    def analyze_har_details(self, har_path: Path) -> Optional[dict]:
        """
        详细分析 HAR 文件中的接口调用情况

        返回格式：
        {
            "total_requests": 100,
            "unique_apis": 25,
            "api_calls": [
                {
                    "url": "https://api.example.com/users",
                    "method": "GET",
                    "call_count": 10,
                    "avg_time_ms": 150.5,
                    "min_time_ms": 100,
                    "max_time_ms": 300,
                    "success_count": 9,
                    "error_count": 1,
                    "total_size_kb": 50.2,
                    "status_codes": {"200": 9, "500": 1}
                },
                ...
            ]
        }
        """
        if not har_path.exists():
            logger.warning(f"HAR 文件不存在: {har_path}")
            return None

        try:
            har_data = json.loads(har_path.read_text(encoding="utf-8", errors="replace"))
        except Exception as e:
            logger.warning(f"读取 HAR 文件失败: {e}")
            return None

        entries_raw = har_data.get("log", {}).get("entries", [])
        if not entries_raw:
            logger.warning("HAR 文件中没有请求记录")
            return None

        # 按 URL + Method 分组统计
        api_stats = defaultdict(
            lambda: {
                "url": "",
                "method": "",
                "call_count": 0,
                "times": [],
                "sizes": [],
                "success_count": 0,
                "error_count": 0,
                "status_codes": Counter(),
            }
        )

        for entry in entries_raw:
            req = entry.get("request", {})
            resp = entry.get("response", {})

            url = req.get("url", "")
            method = req.get("method", "GET")
            status = resp.get("status", 0)
            time_ms = max(0.0, entry.get("time", 0))
            size_bytes = resp.get("content", {}).get("size", 0) or resp.get("bodySize", 0) or 0

            # 使用 URL + Method 作为唯一标识
            key = f"{method}:{url}"
            stats = api_stats[key]

            stats["url"] = url
            stats["method"] = method
            stats["call_count"] += 1
            stats["times"].append(time_ms)
            stats["sizes"].append(max(0, size_bytes))
            stats["status_codes"][status] += 1

            if status >= 400 or status == 0:
                stats["error_count"] += 1
            else:
                stats["success_count"] += 1

        # 计算统计数据
        api_calls = []
        for stats in api_stats.values():
            times = stats["times"]
            sizes = stats["sizes"]

            api_calls.append(
                {
                    "url": stats["url"],
                    "method": stats["method"],
                    "call_count": stats["call_count"],
                    "avg_time_ms": round(sum(times) / len(times), 2) if times else 0,
                    "min_time_ms": round(min(times), 2) if times else 0,
                    "max_time_ms": round(max(times), 2) if times else 0,
                    "success_count": stats["success_count"],
                    "error_count": stats["error_count"],
                    "total_size_kb": round(sum(sizes) / 1024, 2),
                    "avg_size_kb": round(sum(sizes) / len(sizes) / 1024, 2) if sizes else 0,
                    "status_codes": dict(stats["status_codes"]),
                }
            )

        # 按调用次数降序排序
        api_calls.sort(key=lambda x: x["call_count"], reverse=True)

        return {
            "total_requests": len(entries_raw),
            "unique_apis": len(api_calls),
            "api_calls": api_calls,
        }

# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : result_analyzer.py
# @Software: PyCharm

"""
runner/result_analyzer.py

压测结果分析器。
读取 Locust CSV 和 failure_report JSON，
输出结构化分析结论供 report_generator 注入 HTML 报告。
"""

import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from utils.encoding_utils import detect_encoding
from utils.logger import get_logger

logger = get_logger(__name__)


# ── 评级阈值（可在 config/settings.py 中覆盖）─────────────────
THRESHOLDS = {
    "success_rate": {"good": 99.9, "warn": 99.0, "danger": 95.0},  # %
    "avg_rt_ms": {"good": 200, "warn": 500, "danger": 1000},  # ms
    "p99_ms": {"good": 1000, "warn": 2000, "danger": 5000},  # ms
    "failure_rate": {"good": 0.1, "warn": 1.0, "danger": 5.0},  # %
    "slow_api_multiplier": 2.5,  # 平均响应 > 全局均值 N 倍 → 慢接口
    "long_tail_ratio": 5.0,  # P99 / 平均 > N → 长尾问题
}


@dataclass
class ApiStat:
    """单个接口的统计数据"""

    name: str
    requests: int = 0
    failures: int = 0
    avg_ms: float = 0.0
    p50_ms: float = 0.0
    p90_ms: float = 0.0
    p95_ms: float = 0.0
    p99_ms: float = 0.0
    max_ms: float = 0.0
    rps: float = 0.0

    @property
    def failure_rate(self) -> float:
        return (self.failures / self.requests * 100) if self.requests else 0.0

    @property
    def long_tail_ratio(self) -> float:
        return (self.p99_ms / self.avg_ms) if self.avg_ms > 0 else 0.0


@dataclass
class AnalysisResult:
    """分析结论的结构化结果，由 report_generator 渲染到 HTML"""

    # 整体评级：good / warn / danger
    grade: str = "good"
    grade_label: str = "优"
    grade_color: str = "#16a34a"

    # 核心指标
    total_requests: int = 0
    total_failures: int = 0
    success_rate: float = 100.0
    avg_rt_ms: float = 0.0
    p90_ms: float = 0.0
    p99_ms: float = 0.0
    peak_qps: float = 0.0

    # 各维度判断结论
    issues: List[dict] = field(default_factory=list)  # 问题列表
    top_slow: List[dict] = field(default_factory=list)  # 慢接口 TOP N
    top_failure: List[dict] = field(default_factory=list)  # 高失败接口 TOP N
    top_longtail: List[dict] = field(default_factory=list)  # 长尾接口 TOP N
    suggestions: List[str] = field(default_factory=list)  # 优化建议

    # 趋势判断
    trend_rt_rising: bool = False  # 响应时间随时间持续上升
    trend_qps_plateau: bool = False  # QPS 出现平台期
    trend_warmup_secs: int = 0  # 预热期秒数

    # 失败原因分类（来自 failure_report JSON）
    failure_by_status: Dict[str, int] = field(default_factory=dict)
    failure_by_api: Dict[str, int] = field(default_factory=dict)
    failure_peak_phase: str = ""
    failure_url_map: Dict[str, str] = field(default_factory=dict)

    # 自定义统计指标（来自 locustfile 运行时收集）
    custom_total_requests: int = 0
    custom_status_200: int = 0
    custom_biz_error: int = 0
    custom_biz_error_text: str = ""
    custom_by_api: Dict[str, dict] = field(
        default_factory=dict
    )  # name -> {total, status_200, biz_error}


class ResultAnalyzer:
    """
    压测结果分析器。

    使用示例：
        analyzer = ResultAnalyzer()
        result = analyzer.analyze(stats_csv, history_csv, failure_json)
    """

    def __init__(self, thresholds: dict = None):
        self.thresholds = thresholds or THRESHOLDS

    def analyze(
        self,
        stats_csv: Path,
        history_csv: Path,
        failure_json: Optional[Path] = None,
        test_config: dict = None,  # {"users": 10, "run_time": 60, ...}
    ) -> Optional[AnalysisResult]:
        """
        执行全量分析，返回结构化结论。
        任意文件不存在时返回 None。
        """
        if not stats_csv.exists() or not history_csv.exists():
            logger.warning("分析所需 CSV 文件不存在，跳过分析")
            return None

        try:
            api_stats = self._parse_stats(stats_csv)
            history = self._parse_history(history_csv)
        except Exception as e:
            logger.warning(f"解析 CSV 失败: {e}", exc_info=True)
            return None

        result = AnalysisResult()
        result.test_config = test_config or {}

        # ── 聚合指标 ──────────────────────────────────────────
        agg = next((a for a in api_stats if a.name == "Aggregated"), None)
        api_only = [a for a in api_stats if a.name != "Aggregated"]

        if agg:
            result.total_requests = agg.requests
            result.total_failures = agg.failures
            result.success_rate = 100.0 - agg.failure_rate
            result.avg_rt_ms = agg.avg_ms
            result.p90_ms = agg.p90_ms
            result.p99_ms = agg.p99_ms

        if history:
            result.peak_qps = max((h.get("rps", 0) for h in history), default=0)

        # ── 各维度分析 ────────────────────────────────────────
        self._analyze_grade(result)
        self._analyze_slow_apis(result, api_only)
        self._analyze_failure_apis(result, api_only)
        self._analyze_longtail(result, api_only)
        self._analyze_trend(result, history)
        self._analyze_suggestions(result)

        # ── 失败详情分析（可选）──────────────────────────────
        if failure_json and failure_json.exists():
            self._analyze_failures(result, failure_json)
            # 将 URL 回填到 top_failure
            for item in result.top_failure:
                item["url"] = result.failure_url_map.get(item["name"], "")

        return result

    # ──────────────────────────────────────────────────────────
    #  各维度分析方法
    # ──────────────────────────────────────────────────────────

    def _analyze_grade(self, r: AnalysisResult) -> None:
        """综合评级：取所有指标中最差的一档"""
        th = self.thresholds
        scores = []

        # 成功率
        sr = r.success_rate
        if sr >= th["success_rate"]["good"]:
            scores.append("good")
        elif sr >= th["success_rate"]["warn"]:
            scores.append("warn")
        elif sr >= th["success_rate"]["danger"]:
            scores.append("danger")
        else:
            scores.append("danger")

        # 平均响应时间
        avg = r.avg_rt_ms
        if avg <= th["avg_rt_ms"]["good"]:
            scores.append("good")
        elif avg <= th["avg_rt_ms"]["warn"]:
            scores.append("warn")
        elif avg <= th["avg_rt_ms"]["danger"]:
            scores.append("warn")
        else:
            scores.append("danger")

        # P99
        p99 = r.p99_ms
        if p99 <= th["p99_ms"]["good"]:
            scores.append("good")
        elif p99 <= th["p99_ms"]["warn"]:
            scores.append("warn")
        elif p99 <= th["p99_ms"]["danger"]:
            scores.append("warn")
        else:
            scores.append("danger")

        # 综合：最差优先
        if "danger" in scores:
            r.grade, r.grade_label, r.grade_color = "danger", "危险", "#dc2626"
        elif "warn" in scores:
            r.grade, r.grade_label, r.grade_color = "warn", "警告", "#d97706"
        else:
            r.grade, r.grade_label, r.grade_color = "good", "优", "#16a34a"

    def _analyze_slow_apis(self, r: AnalysisResult, apis: List[ApiStat]) -> None:
        """识别慢接口：平均响应 > 全局均值 * N 倍"""
        if not apis or r.avg_rt_ms <= 0:
            return
        threshold = r.avg_rt_ms * self.thresholds["slow_api_multiplier"]
        slow = [a for a in apis if a.avg_ms > threshold and a.requests > 0]
        slow.sort(key=lambda a: a.avg_ms, reverse=True)
        r.top_slow = [
            {
                "name": a.name,
                "avg_ms": round(a.avg_ms),
                "p99_ms": round(a.p99_ms),
                "ratio": f"{a.avg_ms / r.avg_rt_ms:.1f}x",
            }
            for a in slow[:5]
        ]
        if slow:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"发现 {len(slow)} 个慢接口，平均响应超过全局均值 {self.thresholds['slow_api_multiplier']}x",
                    "apis": [a.name for a in slow[:5]],
                }
            )

    def _analyze_failure_apis(self, r: AnalysisResult, apis: List[ApiStat]) -> None:
        """识别高失败接口"""
        if not apis:
            return
        th_rate = self.thresholds["failure_rate"]["warn"]
        failed = [a for a in apis if a.failure_rate >= th_rate and a.requests > 0]
        failed.sort(key=lambda a: a.failure_rate, reverse=True)
        r.top_failure = [
            {
                "name": a.name,
                "failure_rate": f"{a.failure_rate:.1f}%",
                "failures": a.failures,
                "requests": a.requests,
                "url": "",
            }
            for a in failed[:5]
        ]
        if failed:
            r.issues.append(
                {
                    "level": "danger",
                    "text": f"发现 {len(failed)} 个高失败率接口（失败率≥{th_rate}%）",
                    "apis": [a.name for a in failed[:5]],
                }
            )

    def _analyze_longtail(self, r: AnalysisResult, apis: List[ApiStat]) -> None:
        """识别长尾问题：P99/平均 比值过高"""
        if not apis:
            return
        th_ratio = self.thresholds["long_tail_ratio"]
        longtail = [a for a in apis if a.long_tail_ratio >= th_ratio and a.requests > 0]
        longtail.sort(key=lambda a: a.long_tail_ratio, reverse=True)
        r.top_longtail = [
            {
                "name": a.name,
                "ratio": f"{a.long_tail_ratio:.1f}x",
                "avg_ms": round(a.avg_ms),
                "p99_ms": round(a.p99_ms),
            }
            for a in longtail[:5]
        ]
        if longtail:
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"发现 {len(longtail)} 个长尾接口（P99/均值≥{th_ratio}x），存在偶发极慢请求",
                    "apis": [a.name for a in longtail[:5]],
                }
            )

    def _analyze_trend(self, r: AnalysisResult, history: List[dict]) -> None:
        """时序趋势分析：响应时间上升、QPS 平台期、预热期"""
        if len(history) < 10:
            return

        rts = [h.get("avg_rt", 0) for h in history]
        qpss = [h.get("rps", 0) for h in history]

        # 去掉开头的 0 值
        rts = [v for v in rts if v > 0]
        qpss = [v for v in qpss if v > 0]

        if not rts or not qpss:
            return

        # 响应时间趋势：后半段均值 vs 前半段均值
        mid = len(rts) // 2
        front_avg = sum(rts[:mid]) / mid if mid else 0
        back_avg = sum(rts[mid:]) / (len(rts) - mid) if len(rts) - mid else 0
        if front_avg > 0 and back_avg > front_avg * 1.3:
            r.trend_rt_rising = True
            r.issues.append(
                {
                    "level": "warn",
                    "text": f"响应时间在压测后期上升约 {(back_avg/front_avg - 1)*100:.0f}%，疑似资源泄漏或连接池耗尽",
                }
            )

        # QPS 平台期：最大 QPS 出现后是否长期保持
        max_qps = max(qpss)
        plateau = sum(1 for q in qpss if q >= max_qps * 0.95)
        if plateau >= len(qpss) * 0.3:
            r.trend_qps_plateau = True

        # 预热期：前 N 个点响应时间明显高于后续
        warmup = 0
        if len(rts) > 5:
            median_rt = sorted(rts)[len(rts) // 2]
            for rt in rts[:10]:
                if rt > median_rt * 1.5:
                    warmup += 1
                else:
                    break
        r.trend_warmup_secs = warmup

    def _analyze_failures(self, r: AnalysisResult, failure_json: Path) -> None:
        """解析 failure_report JSON，分类失败原因"""
        try:
            data = json.loads(failure_json.read_text(encoding="utf-8", errors="replace"))
            failures = data.get("failures", [])

            # 按状态码分组
            by_status: Counter = Counter()
            by_api: Counter = Counter()
            timestamps: List[float] = []

            url_map: Dict[str, str] = {}
            for f in failures:
                code = str(f.get("status_code") or "unknown")
                by_status[code] += 1
                name = f.get("name", "unknown")
                by_api[name] += 1
                if name not in url_map:
                    url_map[name] = f.get("request", {}).get("url", "")
                # 提取时间戳（格式：2026-03-26 09:42:52.123）
                t_str = f.get("time", "")
                if t_str:
                    try:
                        from datetime import datetime

                        dt = datetime.strptime(t_str[:19], "%Y-%m-%d %H:%M:%S")
                        timestamps.append(dt.timestamp())
                    except Exception:
                        pass

            r.failure_by_status = dict(by_status.most_common(10))
            r.failure_by_api = dict(by_api.most_common(10))
            r.failure_url_map = url_map

            # 自定义统计指标
            cs = data.get("custom_stats", {})
            if cs:
                r.custom_total_requests = cs.get("total_requests", 0)
                r.custom_status_200 = cs.get("status_200_count", 0)
                r.custom_biz_error = cs.get("biz_error_count", 0)
                r.custom_biz_error_text = cs.get("biz_error_text", "")
                r.custom_by_api = cs.get("by_api", {})

            # 判断失败集中的时间段
            if timestamps and len(timestamps) >= 3:
                mn, mx = min(timestamps), max(timestamps)
                span = mx - mn
                if span > 0:
                    first_third = mn + span / 3
                    last_third = mx - span / 3
                    in_first = sum(1 for t in timestamps if t <= first_third)
                    in_last = sum(1 for t in timestamps if t >= last_third)
                    total = len(timestamps)
                    if in_first / total >= 0.6:
                        r.failure_peak_phase = "压测初期（可能为预热或登录失败）"
                    elif in_last / total >= 0.6:
                        r.failure_peak_phase = "压测后期（可能触发限流或资源耗尽）"
                    else:
                        r.failure_peak_phase = "全程分散"

            # 生成可读原因描述
            for code, cnt in by_status.most_common(3):
                hint = {
                    "401": "Token 失效或权限不足",
                    "403": "访问被拒绝",
                    "404": "接口路径错误",
                    "500": "服务端内部错误（重点排查）",
                    "502": "网关异常",
                    "503": "服务不可用（可能过载）",
                    "504": "网关超时",
                }.get(code, "请查看详细日志")
                # 找该状态码对应的接口名
                apis_for_code = [
                    f.get("name", "unknown")
                    for f in failures
                    if str(f.get("status_code") or "unknown") == code
                ]
                # 去重保序
                seen: set = set()
                unique_apis = [n for n in apis_for_code if not (n in seen or seen.add(n))]
                r.issues.append(
                    {
                        "level": "danger" if code.startswith("5") else "warn",
                        "text": f"HTTP {code} 失败 {cnt} 次 — {hint}",
                        "apis": unique_apis[:5],
                    }
                )

        except Exception as e:
            logger.warning(f"解析 failure_report 失败: {e}")

    def _analyze_suggestions(self, r: AnalysisResult) -> None:
        """根据分析结论生成优化建议"""
        sugg = []
        th = self.thresholds

        if r.success_rate < th["success_rate"]["warn"]:
            sugg.append("成功率不足 99%，优先排查失败接口的服务端日志")
        if r.avg_rt_ms > th["avg_rt_ms"]["danger"]:
            sugg.append("平均响应时间超过 1s，建议检查数据库慢查询和索引")
        if r.p99_ms > th["p99_ms"]["warn"]:
            sugg.append("P99 响应时间偏高，存在长尾问题，建议排查是否有锁竞争或 GC 暂停")
        if r.top_slow:
            names = "、".join(a["name"][:20] for a in r.top_slow[:2])
            sugg.append(f"「{names}」响应明显偏慢，建议单独压测并检查 SQL 执行计划")
        if r.trend_rt_rising:
            sugg.append("响应时间随压测时长持续上升，建议检查连接池配置和内存泄漏")
        if r.trend_warmup_secs > 3:
            sugg.append(f"存在约 {r.trend_warmup_secs}s 的预热期，生产环境建议预热接口后再放量")
        if not sugg:
            sugg.append("整体性能良好，可适当增加并发数进行更高负载测试")

        r.suggestions = sugg

    # ──────────────────────────────────────────────────────────
    #  CSV 解析辅助
    # ──────────────────────────────────────────────────────────

    @staticmethod
    def _parse_stats(stats_csv: Path) -> List[ApiStat]:
        import csv as csv_mod

        enc = detect_encoding(stats_csv)
        stats = []
        with open(stats_csv, encoding=enc, errors="replace", newline="") as f:
            reader = csv_mod.DictReader(f)
            for row in reader:

                def g(*keys, default=0.0):
                    for k in keys:
                        v = row.get(k, "").strip()
                        if v:
                            try:
                                return float(v)
                            except:
                                return default
                    return default

                name = (row.get("Name") or row.get("Type") or "").strip()
                if not name:
                    continue
                stats.append(
                    ApiStat(
                        name=name,
                        requests=int(g("Request Count", "Requests")),
                        failures=int(g("Failure Count", "Failures")),
                        avg_ms=g("Average Response Time"),
                        p50_ms=g("Median Response Time", "50%"),
                        p90_ms=g("90%", "90% Response Time"),
                        p95_ms=g("95%", "95% Response Time"),
                        p99_ms=g("99%", "99% Response Time"),
                        max_ms=g("Max Response Time"),
                        rps=g("Requests/s", "Current RPS"),
                    )
                )
        return stats

    @staticmethod
    def _parse_history(history_csv: Path) -> List[dict]:
        import csv as csv_mod

        enc = detect_encoding(history_csv)
        rows = []
        with open(history_csv, encoding=enc, errors="replace", newline="") as f:
            reader = csv_mod.DictReader(f)
            for row in reader:

                def g(*keys):
                    for k in keys:
                        v = row.get(k, "").strip()
                        if v:
                            try:
                                return float(v)
                            except:
                                pass
                    return 0.0

                rows.append(
                    {
                        "timestamp": g("Timestamp"),
                        "rps": g("Requests/s", "Current RPS"),
                        "avg_rt": g("Total Average Response Time", "Average Response Time"),
                        "users": g("User count", "Users"),
                    }
                )
        return rows

# -*- coding: utf-8 -*-
# @Time    : 2026/05/20
# @Author  : xuhaoo
# @File    : bottleneck_detector.py
# @Software: PyCharm

"""
瓶颈定位器

基于规则引擎自动识别性能瓶颈
"""

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from config.settings import SLOW_SQL_CONFIG
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class Bottleneck:
    """瓶颈数据结构"""

    type: str  # database/api/resource/network/cache
    severity: str  # critical/high/medium/low
    target: str  # 具体的接口/服务名
    metrics: Dict  # 相关指标数据
    evidence: List[str] = field(default_factory=list)  # 证据列表
    suggestion: str = ""  # 优化建议


class BottleneckDetector:
    """
    瓶颈定位器

    使用规则引擎检测性能瓶颈

    使用示例：
        detector = BottleneckDetector()

        analysis_data = {
            'api_metrics': [...]
        }

        monitor_data = {
            'trace_data': {...},
            'service_metrics': {...}
        }

        bottlenecks = detector.detect(analysis_data, monitor_data)

        for bottleneck in bottlenecks:
            print(f"[{bottleneck.severity}] {bottleneck.type}: {bottleneck.target}")
            print(f"  建议: {bottleneck.suggestion}")
    """

    # 规则阈值配置
    THRESHOLDS = {
        "slow_response_time": 1000,  # ms
        "db_time_ratio": 0.6,  # 60%
        "high_cpu": 0.8,  # 80%
        "api_p99_multiplier": 3,  # P99是全局的3倍
        "network_latency": 100,  # ms
        "service_call_count": 5,
        # SkyWalking 相关阈值
        "skywalking_slow_trace_count": 10,  # 慢请求数量阈值
        "skywalking_slow_trace_ratio": 0.05,  # 慢请求占比阈值 5%
        "skywalking_error_trace_count": 5,  # 错误请求数量阈值
        "skywalking_alarm_count": 5,  # 告警数量阈值
        "skywalking_jvm_heap_usage": 0.85,  # JVM 堆内存使用率阈值 85%
        "skywalking_jvm_gc_time": 1000,  # JVM GC 耗时阈值 1000ms
    }

    def __init__(self):
        """初始化瓶颈定位器"""
        self.rules = [
            # 基于压测数据的规则
            self._rule_database_bottleneck,
            self._rule_api_bottleneck,
            self._rule_resource_bottleneck,
            # 基于 SkyWalking 监控数据的规则
            self._rule_skywalking_slow_traces,
            self._rule_skywalking_error_traces,
            self._rule_skywalking_alarms,
            self._rule_skywalking_jvm,
            self._rule_skywalking_slow_sql,
        ]

    def detect(self, analysis_data: Dict, monitor_data: Dict) -> List[Bottleneck]:
        """
        检测性能瓶颈

        Args:
            analysis_data: 分析数据，包含 api_metrics 等
            monitor_data: 监控数据，包含 trace_data, service_metrics 等

        Returns:
            检测到的瓶颈列表，按严重程度排序
        """
        bottlenecks = []

        for rule in self.rules:
            try:
                result = rule(analysis_data, monitor_data)
                if result:
                    bottlenecks.extend(result if isinstance(result, list) else [result])
            except Exception as e:
                logger.warning(f"规则执行失败: {rule.__name__}, {e}")

        # 按严重程度排序
        return self.rank_bottlenecks(bottlenecks)

    def _rule_database_bottleneck(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则1：数据库瓶颈

        条件：响应时间 > 1000ms AND DB耗时占比 > 60%
        """
        bottlenecks = []
        api_metrics = analysis_data.get("api_metrics", [])
        trace_data = monitor_data.get("trace_data", {})

        for metric in api_metrics:
            api_name = metric.get("api_name")
            avg_rt = metric.get("average_response_time", 0)

            # 检查响应时间
            if avg_rt < self.THRESHOLDS["slow_response_time"]:
                continue

            # 检查数据库耗时占比
            trace_info = trace_data.get(api_name, {})
            db_ratio = trace_info.get("db_time_ratio", 0)

            if db_ratio > self.THRESHOLDS["db_time_ratio"]:
                bottlenecks.append(
                    Bottleneck(
                        type="database",
                        severity="high" if avg_rt > 2000 else "medium",
                        target=api_name,
                        metrics={
                            "avg_response_time": avg_rt,
                            "db_time_ratio": db_ratio,
                            "db_time": avg_rt * db_ratio,
                        },
                        evidence=[
                            f"平均响应时间 {avg_rt:.0f}ms",
                            f"数据库耗时占比 {db_ratio*100:.1f}%",
                        ],
                        suggestion="检查慢查询日志，优化数据库索引；考虑添加缓存层减少数据库压力",
                    )
                )

        return bottlenecks if bottlenecks else None

    def _rule_api_bottleneck(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则2：接口瓶颈

        条件：某接口P99 > 全局P99的3倍 AND 调用量 > 10%
        """
        bottlenecks = []
        api_metrics = analysis_data.get("api_metrics", [])

        if not api_metrics:
            return None

        # 计算全局P99（加权平均）
        total_requests = sum(m.get("request_count", 0) for m in api_metrics)
        if total_requests == 0:
            return None

        global_p99 = (
            sum(m.get("p99_response_time", 0) * m.get("request_count", 0) for m in api_metrics)
            / total_requests
        )

        # 检查每个接口
        for metric in api_metrics:
            api_name = metric.get("api_name")
            p99_rt = metric.get("p99_response_time", 0)
            request_count = metric.get("request_count", 0)
            request_ratio = request_count / total_requests

            # 检查是否是瓶颈接口
            if p99_rt > global_p99 * self.THRESHOLDS["api_p99_multiplier"] and request_ratio > 0.1:

                bottlenecks.append(
                    Bottleneck(
                        type="api",
                        severity="high",
                        target=api_name,
                        metrics={
                            "p99_response_time": p99_rt,
                            "global_p99": global_p99,
                            "request_ratio": request_ratio,
                        },
                        evidence=[
                            f"P99响应时间 {p99_rt:.0f}ms（全局P99的{p99_rt/global_p99:.1f}倍）",
                            f"请求占比 {request_ratio*100:.1f}%",
                        ],
                        suggestion="优化接口逻辑，考虑添加缓存或异步处理；如果是热点接口，考虑限流保护",
                    )
                )

        return bottlenecks if bottlenecks else None

    def _rule_resource_bottleneck(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则3：资源瓶颈

        条件：CPU > 80%
        """
        bottlenecks = []
        service_metrics = monitor_data.get("service_metrics", {})

        # 兼容三种格式：字典、列表、对象列表
        if isinstance(service_metrics, list):
            # 列表格式：可能是字典列表或对象列表
            for metrics in service_metrics:
                # 如果是对象，转换为字典
                if hasattr(metrics, "__dict__"):
                    metrics_dict = (
                        metrics.__dict__ if not hasattr(metrics, "to_dict") else metrics.to_dict()
                    )
                else:
                    metrics_dict = metrics

                service_name = metrics_dict.get("service_name", "unknown")
                cpu_usage = metrics_dict.get("cpu_usage_avg", 0)

                if cpu_usage > self.THRESHOLDS["high_cpu"]:
                    bottlenecks.append(
                        Bottleneck(
                            type="resource",
                            severity="high" if cpu_usage > 0.9 else "medium",
                            target=service_name,
                            metrics={
                                "cpu_usage": cpu_usage,
                                "memory_usage": metrics.get("memory_usage_avg", 0),
                            },
                            evidence=[
                                f"CPU使用率 {cpu_usage*100:.1f}%",
                            ],
                            suggestion="考虑水平扩容增加实例；优化计算密集型代码；检查是否有死循环或资源泄漏",
                        )
                    )
        elif isinstance(service_metrics, dict):
            # 字典格式：{service_name: {cpu_usage_avg: 0.8, ...}, ...}
            for service_name, metrics in service_metrics.items():
                cpu_usage = metrics.get("cpu_usage_avg", 0)

                if cpu_usage > self.THRESHOLDS["high_cpu"]:
                    bottlenecks.append(
                        Bottleneck(
                            type="resource",
                            severity="high" if cpu_usage > 0.9 else "medium",
                            target=service_name,
                            metrics={
                                "cpu_usage": cpu_usage,
                                "memory_usage": metrics.get("memory_usage_avg", 0),
                            },
                            evidence=[
                                f"CPU使用率 {cpu_usage*100:.1f}%",
                            ],
                            suggestion="考虑水平扩容增加实例；优化计算密集型代码；检查是否有死循环或资源泄漏",
                        )
                    )

        return bottlenecks if bottlenecks else None

    def _rule_skywalking_slow_traces(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则4：基于 SkyWalking 慢请求检测瓶颈

        条件：慢请求数量 > 10 或慢请求占比 > 5%
        """
        bottlenecks = []
        skywalking_data = monitor_data.get("trace_data", {})

        # 获取慢请求数据
        traces = skywalking_data.get("traces", {})
        slow_traces = traces.get("slow", [])
        total_traces = traces.get("total", 0)

        # 检查是否达到阈值
        slow_count = len(slow_traces)
        slow_ratio = slow_count / total_traces if total_traces > 0 else 0

        if (
            slow_count > self.THRESHOLDS["skywalking_slow_trace_count"]
            or slow_ratio > self.THRESHOLDS["skywalking_slow_trace_ratio"]
        ):

            # 按服务和端点分组统计
            endpoint_stats = {}
            for trace in slow_traces:
                # endpointNames 是数组，取第一个
                endpoint_names = trace.get("endpointNames", [])
                endpoint = endpoint_names[0] if endpoint_names else "unknown"
                service_name = trace.get("service_name", "unknown")
                duration = trace.get("duration", 0)

                # 使用 "服务名:接口" 作为 key
                key = f"{service_name}:{endpoint}"

                if key not in endpoint_stats:
                    endpoint_stats[key] = {
                        "service_name": service_name,
                        "endpoint": endpoint,
                        "count": 0,
                        "max_duration": 0,
                        "total_duration": 0,
                    }

                endpoint_stats[key]["count"] += 1
                endpoint_stats[key]["max_duration"] = max(
                    endpoint_stats[key]["max_duration"], duration
                )
                endpoint_stats[key]["total_duration"] += duration

            # 为每个慢端点创建瓶颈（至少出现3次）
            for key, stats in endpoint_stats.items():
                if stats["count"] >= 3:
                    avg_duration = stats["total_duration"] / stats["count"]
                    severity = "critical" if stats["max_duration"] > 10000 else "high"

                    bottlenecks.append(
                        Bottleneck(
                            type="api",
                            severity=severity,
                            target=f"[{stats['service_name']}] {stats['endpoint']}",
                            metrics={
                                "slow_count": stats["count"],
                                "max_duration": stats["max_duration"],
                                "avg_duration": avg_duration,
                            },
                            evidence=[
                                f"服务: {stats['service_name']}",
                                f"慢请求次数: {stats['count']}",
                                f"最大耗时: {stats['max_duration']:.0f}ms",
                                f"平均耗时: {avg_duration:.0f}ms",
                            ],
                            suggestion="优化接口逻辑，检查数据库查询和外部调用；考虑添加缓存或异步处理",
                        )
                    )

        return bottlenecks if bottlenecks else None

    def _rule_skywalking_error_traces(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则5：基于 SkyWalking 错误请求检测瓶颈

        条件：错误请求数量 > 5
        """
        bottlenecks = []
        skywalking_data = monitor_data.get("trace_data", {})

        # 获取错误请求数据
        traces = skywalking_data.get("traces", {})
        error_traces = traces.get("error", [])

        if len(error_traces) > self.THRESHOLDS["skywalking_error_trace_count"]:
            # 按服务和端点分组统计
            endpoint_stats = {}
            for trace in error_traces:
                # endpointNames 是数组，取第一个
                endpoint_names = trace.get("endpointNames", [])
                endpoint = endpoint_names[0] if endpoint_names else "unknown"
                service_name = trace.get("service_name", "unknown")

                # 使用 "服务名:接口" 作为 key
                key = f"{service_name}:{endpoint}"

                if key not in endpoint_stats:
                    endpoint_stats[key] = {
                        "service_name": service_name,
                        "endpoint": endpoint,
                        "count": 0,
                        "trace_ids": [],
                    }

                endpoint_stats[key]["count"] += 1
                endpoint_stats[key]["trace_ids"].append(trace.get("traceId", ""))

            # 为每个错误端点创建瓶颈（至少出现3次）
            for key, stats in endpoint_stats.items():
                if stats["count"] >= 3:
                    bottlenecks.append(
                        Bottleneck(
                            type="api",
                            severity="critical",
                            target=f"[{stats['service_name']}] {stats['endpoint']}",
                            metrics={
                                "error_count": stats["count"],
                            },
                            evidence=[
                                f"服务: {stats['service_name']}",
                                f"错误请求次数: {stats['count']}",
                                f"示例 Trace ID: {stats['trace_ids'][0][:16]}...",
                            ],
                            suggestion="检查错误日志和调用链详情，修复代码bug或处理异常情况；添加熔断和降级保护",
                        )
                    )

        return bottlenecks if bottlenecks else None

    def _rule_skywalking_alarms(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则6：基于 SkyWalking 告警检测瓶颈

        条件：告警数量 > 5
        """
        bottlenecks = []
        skywalking_data = monitor_data.get("trace_data", {})

        # 获取告警数据
        alarms_data = skywalking_data.get("alarms", {})
        alarms = alarms_data.get("msgs", [])

        if len(alarms) > self.THRESHOLDS["skywalking_alarm_count"]:
            # 按范围分组统计
            scope_stats = {}
            for alarm in alarms:
                scope = alarm.get("scope", "unknown")
                message = alarm.get("message", "")

                if scope not in scope_stats:
                    scope_stats[scope] = {"count": 0, "messages": set()}

                scope_stats[scope]["count"] += 1
                scope_stats[scope]["messages"].add(message)

            # 为每个告警范围创建瓶颈（至少出现3次）
            for scope, stats in scope_stats.items():
                if stats["count"] >= 3:
                    # 获取第一条告警消息作为示例
                    sample_message = list(stats["messages"])[0]

                    bottlenecks.append(
                        Bottleneck(
                            type="resource",
                            severity="high",
                            target=scope,
                            metrics={
                                "alarm_count": stats["count"],
                                "unique_messages": len(stats["messages"]),
                            },
                            evidence=[
                                f"告警次数: {stats['count']}",
                                f"告警类型数: {len(stats['messages'])}",
                                f"示例: {sample_message[:80]}...",
                            ],
                            suggestion="检查告警原因，优化相关资源或配置；如果是性能告警，考虑扩容或优化代码",
                        )
                    )

        return bottlenecks if bottlenecks else None

    def _rule_skywalking_jvm(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则7：基于 SkyWalking JVM 监控检测瓶颈

        条件：堆内存使用率 > 85% 或 GC 耗时 > 1000ms
        """
        bottlenecks = []
        skywalking_data = monitor_data.get("trace_data", {})

        # 获取 JVM 监控数据
        jvm_metrics = skywalking_data.get("jvm_metrics", {})

        for service_name, metrics in jvm_metrics.items():
            # 检查堆内存使用率
            heap_memory = metrics.get("heap_memory", {})

            # 支持两种数据格式：
            # 1. {"values": [800MB, 850MB, ...]} - 时间序列数据
            # 2. {"avg": 800MB, "max": 1024MB} - 聚合数据
            if heap_memory:
                avg_heap = None
                max_heap = None

                if "values" in heap_memory:
                    # 格式 1: 时间序列数据
                    values = heap_memory.get("values", [])
                    if values:
                        avg_heap = sum(values) / len(values)
                elif "avg" in heap_memory:
                    # 格式 2: 聚合数据
                    avg_heap = heap_memory.get("avg", 0)
                    max_heap = heap_memory.get("max", 0)

                if avg_heap:
                    # 如果有最大堆内存，计算使用率
                    if max_heap and max_heap > 0:
                        heap_usage_pct = (avg_heap / max_heap) * 100
                        if heap_usage_pct > self.THRESHOLDS["skywalking_jvm_heap_usage"] * 100:
                            bottlenecks.append(
                                Bottleneck(
                                    type="resource",
                                    severity="high",
                                    target=f"{service_name} (JVM Heap)",
                                    metrics={
                                        "avg_heap_mb": avg_heap / (1024 * 1024),
                                        "max_heap_mb": max_heap / (1024 * 1024),
                                        "heap_usage_pct": heap_usage_pct,
                                    },
                                    evidence=[
                                        f"堆内存使用率: {heap_usage_pct:.1f}%",
                                        f"平均堆内存: {avg_heap / (1024 * 1024):.0f}MB / {max_heap / (1024 * 1024):.0f}MB",
                                    ],
                                    suggestion="增加堆内存大小或优化内存使用，检查是否有内存泄漏；使用内存分析工具排查",
                                )
                            )
                    else:
                        # 没有最大值，使用绝对值判断（> 1GB）
                        if avg_heap > 1024 * 1024 * 1024:
                            bottlenecks.append(
                                Bottleneck(
                                    type="resource",
                                    severity="high",
                                    target=f"{service_name} (JVM Heap)",
                                    metrics={
                                        "avg_heap_mb": avg_heap / (1024 * 1024),
                                    },
                                    evidence=[
                                        f"平均堆内存: {avg_heap / (1024 * 1024):.0f}MB",
                                    ],
                                    suggestion="增加堆内存大小或优化内存使用，检查是否有内存泄漏；使用内存分析工具排查",
                                )
                            )

            # 检查 GC 耗时
            gc_time = metrics.get("gc_time", {})

            # 支持两种数据格式
            if gc_time:
                avg_gc = None
                max_gc = None

                if "values" in gc_time:
                    # 格式 1: 时间序列数据
                    values = gc_time.get("values", [])
                    if values:
                        avg_gc = sum(values) / len(values)
                        max_gc = max(values)
                elif "avg" in gc_time:
                    # 格式 2: 聚合数据
                    avg_gc = gc_time.get("avg", 0)
                    max_gc = gc_time.get("max", 0)

                if avg_gc and avg_gc > self.THRESHOLDS["skywalking_jvm_gc_time"]:
                    bottlenecks.append(
                        Bottleneck(
                            type="resource",
                            severity="medium",
                            target=f"{service_name} (JVM GC)",
                            metrics={
                                "avg_gc_time": avg_gc,
                                "max_gc_time": max_gc if max_gc else avg_gc,
                            },
                            evidence=[
                                f"平均 GC 耗时: {avg_gc:.0f}ms",
                                f"最大 GC 耗时: {max_gc:.0f}ms" if max_gc else f"GC 耗时: {avg_gc:.0f}ms",
                            ],
                            suggestion="优化 GC 参数或减少对象创建，考虑使用 G1 或 ZGC；检查是否有大对象分配",
                        )
                    )

        return bottlenecks if bottlenecks else None

    def _rule_skywalking_slow_sql(
        self, analysis_data: Dict, monitor_data: Dict
    ) -> Optional[List[Bottleneck]]:
        """
        规则8：慢SQL检测

        基于 SkyWalking 服务慢查询追踪
        条件：SQL 平均延迟 > latency_threshold (从配置读取，默认1000ms)
        """
        bottlenecks = []
        trace_data = monitor_data.get("trace_data", {})
        slow_sqls = trace_data.get("slow_sqls", [])

        if not slow_sqls:
            return None

        # 从配置加载阈值
        latency_threshold = SLOW_SQL_CONFIG.get("latency_threshold", 1000)
        severity_thresholds = SLOW_SQL_CONFIG.get("severity_thresholds", {
            "critical": 5000,
            "high": 2000,
            "medium": 1000
        })

        # 按服务和SQL语句分组统计
        sql_stats = {}
        for sql in slow_sqls:
            service_name = sql.get("service_name", "unknown")
            statement = sql.get("statement", "unknown")
            latency = sql.get("latency", 0)

            # 使用 MD5 hash 作为 SQL 标识，避免误合并不同 SQL
            sql_hash = hashlib.md5(statement.encode()).hexdigest()[:16]
            key = f"{service_name}::{sql_hash}"

            if key not in sql_stats:
                sql_stats[key] = {
                    "service_name": service_name,
                    "statement": statement,
                    "max_latency": latency,
                    "count": 1,
                    "trace_ids": [sql.get("traceId", "")],
                }
            else:
                # 如果有多条相同SQL，记录次数和所有 trace ID
                sql_stats[key]["count"] += 1
                if latency > sql_stats[key]["max_latency"]:
                    sql_stats[key]["max_latency"] = latency
                if sql.get("traceId"):
                    sql_stats[key]["trace_ids"].append(sql.get("traceId"))

        # 为每个慢SQL创建瓶颈（延迟 > latency_threshold）
        for key, stats in sql_stats.items():
            latency = stats["max_latency"]
            if latency > latency_threshold:
                # 截取SQL语句用于显示
                statement = stats["statement"]
                display_sql = statement[:80] + "..." if len(statement) > 80 else statement

                # 使用配置的严重程度阈值
                if latency > severity_thresholds.get("critical", 5000):
                    severity = "critical"
                elif latency > severity_thresholds.get("high", 2000):
                    severity = "high"
                elif latency > severity_thresholds.get("medium", 1000):
                    severity = "medium"
                else:
                    severity = "low"

                # 构建 target 显示
                target = f"[{stats['service_name']}] {display_sql}"

                # 构建证据列表
                evidence = [
                    f"服务: {stats['service_name']}",
                    f"SQL 延迟: {latency:.0f}ms",
                    f"出现次数: {stats['count']}",
                    f"SQL 语句: {display_sql}",
                ]

                if stats['trace_ids'] and stats['trace_ids'][0]:
                    evidence.append(f"Trace ID: {stats['trace_ids'][0][:16]}...")

                bottlenecks.append(
                    Bottleneck(
                        type="slow_sql",
                        severity=severity,
                        target=target,
                        metrics={
                            "service_name": stats["service_name"],
                            "statement": stats["statement"],
                            "latency": latency,
                            "count": stats["count"],
                        },
                        evidence=evidence,
                        suggestion="检查慢查询日志，优化数据库索引；考虑添加缓存层减少数据库压力；检查是否有全表扫描或缺少索引",
                    )
                )

        return bottlenecks if bottlenecks else None

    def rank_bottlenecks(self, bottlenecks: List[Bottleneck]) -> List[Bottleneck]:
        """
        按严重程度排序瓶颈

        Args:
            bottlenecks: 瓶颈列表

        Returns:
            排序后的瓶颈列表
        """
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        return sorted(bottlenecks, key=lambda b: severity_order.get(b.severity, 99))

# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : issue_detector.py
# @Software: PyCharm

"""
analyzer/issue_detector.py
自动问题检测器。
分析压测结果、监控指标、历史对比，自动识别潜在问题并生成问题清单。
"""
import json
from dataclasses import dataclass
from typing import Dict, List, Optional

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class Issue:
    """单个问题的结构"""

    level: str  # danger / warn / info
    category: str  # performance / reliability / resource / degradation
    text: str  # 问题描述
    apis: List[str] = None  # 相关接口列表
    metrics: Dict = None  # 相关指标数据
    suggestion: str = ""  # 优化建议


class IssueDetector:
    """
    自动问题检测器。

    检测维度：
    1. 性能问题：响应时间、吞吐量
    2. 可靠性问题：错误率、失败接口
    3. 资源问题：CPU、内存、网络、JVM
    4. 性能退化：与基线对比
    """

    # 监控指标阈值
    MONITOR_THRESHOLDS = {
        "cpu_usage": {"warn": 70, "danger": 85},  # %
        "memory_usage": {"warn": 75, "danger": 90},  # %
        "network_receive": {"warn": 100, "danger": 200},  # MB/s
        "network_transmit": {"warn": 100, "danger": 200},  # MB/s
        "jvm_heap_memory": {"warn": 1024, "danger": 2048},  # MB
        "jvm_gc_count": {"warn": 10, "danger": 20},  # times/min
        "jvm_gc_duration": {"warn": 100, "danger": 200},  # ms/s
    }

    def __init__(self):
        self.issues: List[Issue] = []

    def detect_all(
        self,
        analysis_result,
        monitor_metrics: Optional[List] = None,
        comparison_result=None,
    ) -> List[Dict]:
        """
        执行全量问题检测。

        Args:
            analysis_result: ResultAnalyzer 的分析结果
            monitor_metrics: 监控指标数据列表
            comparison_result: 历史对比结果

        Returns:
            问题列表，格式：[{"level": "warn", "text": "...", "apis": [...]}]
        """
        self.issues = []

        # 1. 检测性能问题（来自 analysis_result.issues）
        if hasattr(analysis_result, "issues") and analysis_result.issues:
            for issue in analysis_result.issues:
                self.issues.append(
                    Issue(
                        level=issue.get("level", "warn"),
                        category="performance",
                        text=issue.get("text", ""),
                        apis=issue.get("apis", []),
                    )
                )

        # 2. 检测监控指标问题
        if monitor_metrics:
            self._detect_monitor_issues(monitor_metrics)

        # 3. 检测性能退化问题
        if comparison_result:
            self._detect_degradation_issues(comparison_result)

        # 4. 检测整体性能问题
        self._detect_overall_issues(analysis_result)

        # 转换为字典格式
        return [self._issue_to_dict(issue) for issue in self.issues]

    def _detect_monitor_issues(self, monitor_metrics: List) -> None:
        """检测监控指标异常"""
        # 按服务和指标分组
        metrics_by_service = {}
        for metric in monitor_metrics:
            service = metric.service_name
            metric_name = metric.metric_name

            if service not in metrics_by_service:
                metrics_by_service[service] = {}

            metrics_by_service[service][metric_name] = {
                "avg": metric.avg_value,
                "max": metric.max_value,
                "min": metric.min_value,
                "unit": metric.unit,
            }

        # 检查每个服务的指标
        for service, metrics in metrics_by_service.items():
            # CPU 使用率
            if "cpu_usage" in metrics:
                cpu = metrics["cpu_usage"]
                if cpu["max"] >= self.MONITOR_THRESHOLDS["cpu_usage"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="danger",
                            category="resource",
                            text=f"服务 {service} CPU 使用率过高（峰值 {cpu['max']:.1f}%），可能影响性能",
                            metrics={"service": service, "cpu_max": cpu["max"]},
                            suggestion="检查是否存在 CPU 密集型操作，考虑优化算法或增加实例数",
                        )
                    )
                elif cpu["avg"] >= self.MONITOR_THRESHOLDS["cpu_usage"]["warn"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} CPU 使用率较高（平均 {cpu['avg']:.1f}%）",
                            metrics={"service": service, "cpu_avg": cpu["avg"]},
                            suggestion="监控 CPU 使用趋势，考虑提前扩容",
                        )
                    )

            # 内存使用率
            if "memory_usage" in metrics:
                mem = metrics["memory_usage"]
                # 检查单位，如果是 MB 则跳过百分比检查
                if mem["unit"] == "%":
                    if mem["max"] >= self.MONITOR_THRESHOLDS["memory_usage"]["danger"]:
                        self.issues.append(
                            Issue(
                                level="danger",
                                category="resource",
                                text=f"服务 {service} 内存使用率过高（峰值 {mem['max']:.1f}%），存在 OOM 风险",
                                metrics={"service": service, "memory_max": mem["max"]},
                                suggestion="检查是否存在内存泄漏，分析堆内存使用情况",
                            )
                        )
                    elif mem["avg"] >= self.MONITOR_THRESHOLDS["memory_usage"]["warn"]:
                        self.issues.append(
                            Issue(
                                level="warn",
                                category="resource",
                                text=f"服务 {service} 内存使用率较高（平均 {mem['avg']:.1f}%）",
                                metrics={"service": service, "memory_avg": mem["avg"]},
                                suggestion="监控内存使用趋势，考虑增加堆内存大小",
                            )
                        )
                elif mem["unit"] == "MB":
                    # 内存使用量（MB），检查是否超过 2GB
                    if mem["max"] >= 2048:
                        self.issues.append(
                            Issue(
                                level="warn",
                                category="resource",
                                text=f"服务 {service} 内存使用量较高（峰值 {mem['max']:.0f} MB）",
                                metrics={"service": service, "memory_max": mem["max"]},
                            )
                        )

            # JVM 堆内存
            if "jvm_heap_memory" in metrics:
                heap = metrics["jvm_heap_memory"]
                if heap["max"] >= self.MONITOR_THRESHOLDS["jvm_heap_memory"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="danger",
                            category="resource",
                            text=f"服务 {service} JVM 堆内存使用过高（峰值 {heap['max']:.0f} MB）",
                            metrics={"service": service, "heap_max": heap["max"]},
                            suggestion="检查是否存在内存泄漏，考虑增加 -Xmx 参数",
                        )
                    )
                elif heap["avg"] >= self.MONITOR_THRESHOLDS["jvm_heap_memory"]["warn"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} JVM 堆内存使用较高（平均 {heap['avg']:.0f} MB）",
                            metrics={"service": service, "heap_avg": heap["avg"]},
                        )
                    )

            # GC 频率
            if "jvm_gc_count" in metrics:
                gc = metrics["jvm_gc_count"]
                if gc["avg"] >= self.MONITOR_THRESHOLDS["jvm_gc_count"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="danger",
                            category="resource",
                            text=f"服务 {service} GC 频率过高（平均 {gc['avg']:.1f} 次/分钟），影响性能",
                            metrics={"service": service, "gc_count": gc["avg"]},
                            suggestion="优化对象创建，减少临时对象，考虑调整 GC 参数",
                        )
                    )
                elif gc["avg"] >= self.MONITOR_THRESHOLDS["jvm_gc_count"]["warn"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} GC 频率较高（平均 {gc['avg']:.1f} 次/分钟）",
                            metrics={"service": service, "gc_count": gc["avg"]},
                        )
                    )

            # GC 耗时
            if "jvm_gc_duration" in metrics:
                gc_time = metrics["jvm_gc_duration"]
                if gc_time["avg"] >= self.MONITOR_THRESHOLDS["jvm_gc_duration"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="danger",
                            category="resource",
                            text=f"服务 {service} GC 耗时过长（平均 {gc_time['avg']:.1f} ms/s），严重影响性能",
                            metrics={"service": service, "gc_duration": gc_time["avg"]},
                            suggestion="分析 GC 日志，考虑使用 G1 或 ZGC 垃圾收集器",
                        )
                    )
                elif gc_time["avg"] >= self.MONITOR_THRESHOLDS["jvm_gc_duration"]["warn"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} GC 耗时较长（平均 {gc_time['avg']:.1f} ms/s）",
                            metrics={"service": service, "gc_duration": gc_time["avg"]},
                        )
                    )

            # 网络流量
            if "network_receive" in metrics:
                net_rx = metrics["network_receive"]
                if net_rx["max"] >= self.MONITOR_THRESHOLDS["network_receive"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} 网络接收流量较大（峰值 {net_rx['max']:.1f} MB/s）",
                            metrics={"service": service, "network_rx_max": net_rx["max"]},
                        )
                    )

            if "network_transmit" in metrics:
                net_tx = metrics["network_transmit"]
                if net_tx["max"] >= self.MONITOR_THRESHOLDS["network_transmit"]["danger"]:
                    self.issues.append(
                        Issue(
                            level="warn",
                            category="resource",
                            text=f"服务 {service} 网络发送流量较大（峰值 {net_tx['max']:.1f} MB/s）",
                            metrics={"service": service, "network_tx_max": net_tx["max"]},
                        )
                    )

    def _detect_degradation_issues(self, comparison_result) -> None:
        """检测性能退化问题"""
        if not comparison_result:
            return

        # 检查退化的接口
        if hasattr(comparison_result, "degraded_apis") and comparison_result.degraded_apis:
            degraded_count = len(comparison_result.degraded_apis)
            if degraded_count > 0:
                # 取前5个最严重的退化接口
                # degraded_apis 是 ApiComparison 对象列表，不是字典
                top_degraded = sorted(
                    comparison_result.degraded_apis,
                    key=lambda x: x.p99_rt_change_pct if x.p99_rt_change_pct else 0,
                    reverse=True,
                )[:5]

                api_names = [api.api_name for api in top_degraded]

                self.issues.append(
                    Issue(
                        level="danger" if degraded_count >= 3 else "warn",
                        category="degradation",
                        text=f"发现 {degraded_count} 个接口性能退化（相比基线）",
                        apis=api_names,
                        suggestion="对比代码变更，检查是否引入性能问题",
                    )
                )

        # 检查整体性能退化
        if hasattr(comparison_result, "overall_degradation_pct"):
            degradation = comparison_result.overall_degradation_pct
            if degradation and degradation > 20:
                self.issues.append(
                    Issue(
                        level="danger",
                        category="degradation",
                        text=f"整体性能退化 {degradation:.1f}%（相比基线）",
                        suggestion="检查系统配置、数据库索引、缓存策略等",
                    )
                )
            elif degradation and degradation > 10:
                self.issues.append(
                    Issue(
                        level="warn",
                        category="degradation",
                        text=f"整体性能退化 {degradation:.1f}%（相比基线）",
                    )
                )

    def _detect_overall_issues(self, analysis_result) -> None:
        """检测整体性能问题"""
        # 成功率过低
        if hasattr(analysis_result, "success_rate"):
            success_rate = analysis_result.success_rate
            if success_rate < 95:
                self.issues.append(
                    Issue(
                        level="danger",
                        category="reliability",
                        text=f"整体成功率过低（{success_rate:.1f}%），系统可靠性存在严重问题",
                        suggestion="优先修复高失败率接口，检查服务健康状态",
                    )
                )
            elif success_rate < 99:
                self.issues.append(
                    Issue(
                        level="warn",
                        category="reliability",
                        text=f"整体成功率偏低（{success_rate:.1f}%）",
                        suggestion="检查失败原因，优化错误处理",
                    )
                )

        # P99 响应时间过长
        if hasattr(analysis_result, "p99_ms"):
            p99 = analysis_result.p99_ms
            if p99 > 5000:
                self.issues.append(
                    Issue(
                        level="danger",
                        category="performance",
                        text=f"P99 响应时间过长（{p99:.0f} ms），用户体验极差",
                        suggestion="优化慢接口，添加缓存，考虑异步处理",
                    )
                )
            elif p99 > 2000:
                self.issues.append(
                    Issue(
                        level="warn",
                        category="performance",
                        text=f"P99 响应时间较长（{p99:.0f} ms）",
                        suggestion="分析慢查询，优化数据库索引",
                    )
                )

        # 平均响应时间过长
        if hasattr(analysis_result, "avg_rt_ms"):
            avg_rt = analysis_result.avg_rt_ms
            if avg_rt > 1000:
                self.issues.append(
                    Issue(
                        level="danger",
                        category="performance",
                        text=f"平均响应时间过长（{avg_rt:.0f} ms）",
                        suggestion="全面优化接口性能，检查是否存在阻塞操作",
                    )
                )
            elif avg_rt > 500:
                self.issues.append(
                    Issue(
                        level="warn",
                        category="performance",
                        text=f"平均响应时间较长（{avg_rt:.0f} ms）",
                    )
                )

    def _issue_to_dict(self, issue: Issue) -> Dict:
        """将 Issue 对象转换为字典格式"""
        result = {
            "level": issue.level,
            "category": issue.category,
            "text": issue.text,
        }
        if issue.apis:
            result["apis"] = issue.apis
        if issue.metrics:
            result["metrics"] = issue.metrics
        if issue.suggestion:
            result["suggestion"] = issue.suggestion
        return result

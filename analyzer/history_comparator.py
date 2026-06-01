# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : history_comparator.py
# @Software: PyCharm

"""
历史对比分析器
对比两次测试运行的性能差异
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from db import ApiMetric, DBManager, TestRun
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ApiComparison:
    """单个接口的对比结果"""

    api_name: str
    api_url: str
    status: str  # 'unchanged', 'improved', 'degraded', 'new', 'removed'

    # 基线数据（旧版本）
    baseline_request_count: Optional[int] = None
    baseline_median_rt: Optional[float] = None
    baseline_p95_rt: Optional[float] = None
    baseline_p99_rt: Optional[float] = None
    baseline_rps: Optional[float] = None
    baseline_failure_rate: Optional[float] = None

    # 当前数据（新版本）
    current_request_count: Optional[int] = None
    current_median_rt: Optional[float] = None
    current_p95_rt: Optional[float] = None
    current_p99_rt: Optional[float] = None
    current_rps: Optional[float] = None
    current_failure_rate: Optional[float] = None

    # 变化百分比
    median_rt_change_pct: Optional[float] = None
    p95_rt_change_pct: Optional[float] = None
    p99_rt_change_pct: Optional[float] = None
    rps_change_pct: Optional[float] = None
    failure_rate_change_pct: Optional[float] = None


@dataclass
class ComparisonResult:
    """对比结果汇总"""

    baseline_run: TestRun
    current_run: TestRun

    # 接口变化统计
    total_apis_baseline: int
    total_apis_current: int
    new_apis: List[ApiComparison]
    removed_apis: List[ApiComparison]
    improved_apis: List[ApiComparison]
    degraded_apis: List[ApiComparison]
    unchanged_apis: List[ApiComparison]

    # 整体性能变化
    overall_median_rt_change_pct: Optional[float] = None
    overall_p95_rt_change_pct: Optional[float] = None
    overall_rps_change_pct: Optional[float] = None


class HistoryComparator:
    """历史对比分析器"""

    def __init__(
        self,
        db_manager: Optional[DBManager] = None,
        degradation_threshold: float = 10.0,  # 性能下降阈值（百分比）
        improvement_threshold: float = 10.0,  # 性能提升阈值（百分比）
    ):
        self.db = db_manager or DBManager()
        self.degradation_threshold = degradation_threshold
        self.improvement_threshold = improvement_threshold

    def compare_runs(
        self,
        baseline_run_id: str,
        current_run_id: str,
    ) -> Optional[ComparisonResult]:
        """
        对比两次测试运行

        Args:
            baseline_run_id: 基线运行ID（旧版本）
            current_run_id: 当前运行ID（新版本）

        Returns:
            对比结果，如果任一运行不存在则返回 None
        """
        # 获取测试运行记录
        baseline_run = self.db.get_test_run(baseline_run_id)
        current_run = self.db.get_test_run(current_run_id)

        if not baseline_run:
            logger.error(f"基线运行不存在: {baseline_run_id}")
            return None

        if not current_run:
            logger.error(f"当前运行不存在: {current_run_id}")
            return None

        # 检查录制方式是否一致
        baseline_method = baseline_run.recording_method or 'unknown'
        current_method = current_run.recording_method or 'unknown'

        if baseline_method != current_method:
            logger.warning(
                f"录制方式不一致: 基线={baseline_method}, 当前={current_method}。"
                f"建议对比相同录制方式的测试结果以获得准确对比。"
            )

        # 获取接口性能数据
        baseline_metrics = self.db.get_api_metrics(baseline_run_id)
        current_metrics = self.db.get_api_metrics(current_run_id)

        logger.info(f"基线运行 {baseline_run_id}: {len(baseline_metrics)} 个接口")
        logger.info(f"当前运行 {current_run_id}: {len(current_metrics)} 个接口")

        # 构建接口映射（以 api_name 为 key）
        baseline_map = {m.api_name: m for m in baseline_metrics}
        current_map = {m.api_name: m for m in current_metrics}

        # 分类接口
        new_apis = []
        removed_apis = []
        improved_apis = []
        degraded_apis = []
        unchanged_apis = []

        # 处理当前运行中的接口
        for api_name, current_metric in current_map.items():
            if api_name not in baseline_map:
                # 新增接口
                comparison = self._create_comparison(None, current_metric, "new")
                new_apis.append(comparison)
            else:
                # 对比接口
                baseline_metric = baseline_map[api_name]
                comparison = self._compare_metrics(baseline_metric, current_metric)

                if comparison.status == "improved":
                    improved_apis.append(comparison)
                elif comparison.status == "degraded":
                    degraded_apis.append(comparison)
                else:
                    unchanged_apis.append(comparison)

        # 处理已删除的接口
        for api_name, baseline_metric in baseline_map.items():
            if api_name not in current_map:
                comparison = self._create_comparison(baseline_metric, None, "removed")
                removed_apis.append(comparison)

        # 计算整体性能变化
        overall_changes = self._calculate_overall_changes(baseline_metrics, current_metrics)

        result = ComparisonResult(
            baseline_run=baseline_run,
            current_run=current_run,
            total_apis_baseline=len(baseline_metrics),
            total_apis_current=len(current_metrics),
            new_apis=new_apis,
            removed_apis=removed_apis,
            improved_apis=improved_apis,
            degraded_apis=degraded_apis,
            unchanged_apis=unchanged_apis,
            overall_median_rt_change_pct=overall_changes.get("median_rt_change_pct"),
            overall_p95_rt_change_pct=overall_changes.get("p95_rt_change_pct"),
            overall_rps_change_pct=overall_changes.get("rps_change_pct"),
        )

        return result

    def _compare_metrics(
        self,
        baseline: ApiMetric,
        current: ApiMetric,
    ) -> ApiComparison:
        """对比两个接口的性能指标"""

        # 计算变化百分比
        median_rt_change = self._calc_change_pct(
            baseline.median_response_time,
            current.median_response_time,
        )
        p95_rt_change = self._calc_change_pct(
            baseline.p95_response_time,
            current.p95_response_time,
        )
        p99_rt_change = self._calc_change_pct(
            baseline.p99_response_time,
            current.p99_response_time,
        )
        rps_change = self._calc_change_pct(
            baseline.requests_per_second,
            current.requests_per_second,
        )
        failure_rate_change = self._calc_change_pct(
            baseline.failure_rate,
            current.failure_rate,
        )

        # 判断状态（基于中位数响应时间）
        status = "unchanged"
        if median_rt_change is not None:
            if median_rt_change < -self.improvement_threshold:
                status = "improved"  # 响应时间降低 = 性能提升
            elif median_rt_change > self.degradation_threshold:
                status = "degraded"  # 响应时间增加 = 性能下降

        return ApiComparison(
            api_name=current.api_name,
            api_url=current.api_url,
            status=status,
            baseline_request_count=baseline.request_count,
            baseline_median_rt=baseline.median_response_time,
            baseline_p95_rt=baseline.p95_response_time,
            baseline_p99_rt=baseline.p99_response_time,
            baseline_rps=baseline.requests_per_second,
            baseline_failure_rate=baseline.failure_rate,
            current_request_count=current.request_count,
            current_median_rt=current.median_response_time,
            current_p95_rt=current.p95_response_time,
            current_p99_rt=current.p99_response_time,
            current_rps=current.requests_per_second,
            current_failure_rate=current.failure_rate,
            median_rt_change_pct=median_rt_change,
            p95_rt_change_pct=p95_rt_change,
            p99_rt_change_pct=p99_rt_change,
            rps_change_pct=rps_change,
            failure_rate_change_pct=failure_rate_change,
        )

    def _create_comparison(
        self,
        baseline: Optional[ApiMetric],
        current: Optional[ApiMetric],
        status: str,
    ) -> ApiComparison:
        """创建新增或删除接口的对比结果"""
        metric = current or baseline

        return ApiComparison(
            api_name=metric.api_name,
            api_url=metric.api_url,
            status=status,
            baseline_request_count=baseline.request_count if baseline else None,
            baseline_median_rt=baseline.median_response_time if baseline else None,
            baseline_p95_rt=baseline.p95_response_time if baseline else None,
            baseline_p99_rt=baseline.p99_response_time if baseline else None,
            baseline_rps=baseline.requests_per_second if baseline else None,
            baseline_failure_rate=baseline.failure_rate if baseline else None,
            current_request_count=current.request_count if current else None,
            current_median_rt=current.median_response_time if current else None,
            current_p95_rt=current.p95_response_time if current else None,
            current_p99_rt=current.p99_response_time if current else None,
            current_rps=current.requests_per_second if current else None,
            current_failure_rate=current.failure_rate if current else None,
        )

    @staticmethod
    def _calc_change_pct(
        baseline: Optional[float],
        current: Optional[float],
    ) -> Optional[float]:
        """计算变化百分比"""
        if baseline is None or current is None or baseline == 0:
            return None
        return ((current - baseline) / baseline) * 100

    def _calculate_overall_changes(
        self,
        baseline_metrics: List[ApiMetric],
        current_metrics: List[ApiMetric],
    ) -> Dict[str, Optional[float]]:
        """计算整体性能变化"""

        # 计算加权平均（按请求数加权）
        def weighted_avg(metrics: List[ApiMetric], attr: str) -> Optional[float]:
            total_requests = sum(m.request_count for m in metrics)
            if total_requests == 0:
                return None

            weighted_sum = 0
            for m in metrics:
                value = getattr(m, attr)
                if value is not None:
                    weighted_sum += value * m.request_count

            return weighted_sum / total_requests if total_requests > 0 else None

        baseline_median = weighted_avg(baseline_metrics, "median_response_time")
        current_median = weighted_avg(current_metrics, "median_response_time")

        baseline_p95 = weighted_avg(baseline_metrics, "p95_response_time")
        current_p95 = weighted_avg(current_metrics, "p95_response_time")

        baseline_rps = sum(m.requests_per_second or 0 for m in baseline_metrics)
        current_rps = sum(m.requests_per_second or 0 for m in current_metrics)

        return {
            "median_rt_change_pct": self._calc_change_pct(baseline_median, current_median),
            "p95_rt_change_pct": self._calc_change_pct(baseline_p95, current_p95),
            "rps_change_pct": self._calc_change_pct(baseline_rps, current_rps),
        }

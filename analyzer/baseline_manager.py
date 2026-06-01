# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : baseline_manager.py
# @Software: PyCharm

"""
性能基线管理器

功能：
1. 设置和管理性能基线
2. 自动对比当前结果与基线
3. 阈值告警和性能退化检测
4. 趋势分析（连续多次测试）
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from db import ApiMetric, DBManager, TestRun
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class BaselineThreshold:
    """基线阈值配置"""

    # 响应时间阈值（ms）
    median_rt_max: Optional[float] = None  # 中位数最大值
    p95_rt_max: Optional[float] = None  # P95 最大值
    p99_rt_max: Optional[float] = None  # P99 最大值
    avg_rt_max: Optional[float] = None  # 平均值最大值

    # 成功率阈值（%）
    success_rate_min: float = 99.0  # 最低成功率

    # RPS 阈值
    rps_min: Optional[float] = None  # 最低 RPS

    # 性能退化阈值（%）
    degradation_threshold: float = 10.0  # 性能下降超过此百分比视为退化
    improvement_threshold: float = 10.0  # 性能提升超过此百分比视为改进

    # 连续退化检测
    consecutive_degradation_count: int = 3  # 连续退化次数阈值


@dataclass
class BaselineMetric:
    """基线指标"""

    api_name: str
    median_rt: float
    p95_rt: float
    p99_rt: float
    avg_rt: float
    success_rate: float
    rps: float
    request_count: int


@dataclass
class Baseline:
    """性能基线"""

    baseline_id: str  # 基线ID（通常是 run_id）
    name: str  # 基线名称
    description: str  # 描述
    created_at: datetime  # 创建时间
    run_id: str  # 关联的测试运行ID
    threshold: BaselineThreshold  # 阈值配置
    metrics: List[BaselineMetric]  # 接口基线指标
    overall_metrics: Dict[str, float]  # 整体指标


@dataclass
class ComparisonIssue:
    """对比发现的问题"""

    level: str  # error/warning/info
    category: str  # 问题类别
    api_name: Optional[str]  # 接口名称（如果是接口级问题）
    message: str  # 问题描述
    details: Dict = field(default_factory=dict)  # 详细信息


@dataclass
class BaselineComparisonResult:
    """基线对比结果"""

    baseline: Baseline
    current_run_id: str
    passed: bool  # 是否通过基线检查
    issues: List[ComparisonIssue]  # 发现的问题
    summary: Dict[str, any]  # 摘要信息

    # 整体性能对比
    overall_median_rt_change_pct: Optional[float] = None
    overall_p95_rt_change_pct: Optional[float] = None
    overall_success_rate_change_pct: Optional[float] = None

    # 接口级对比
    degraded_apis: List[Dict] = field(default_factory=list)
    improved_apis: List[Dict] = field(default_factory=list)
    new_apis: List[str] = field(default_factory=list)
    removed_apis: List[str] = field(default_factory=list)


@dataclass
class TrendAnalysisResult:
    """趋势分析结果"""

    run_ids: List[str]  # 分析的运行ID列表
    trend: str  # improving/stable/degrading
    consecutive_degradations: int  # 连续退化次数
    issues: List[ComparisonIssue]  # 发现的趋势问题
    metrics_trend: Dict[str, List[float]]  # 指标趋势数据


class BaselineManager:
    """
    性能基线管理器

    使用示例：
        manager = BaselineManager()

        # 设置基线
        baseline = manager.set_baseline(
            run_id="20260514_100000",
            name="v1.0 基线",
            threshold=BaselineThreshold(
                median_rt_max=200,
                p95_rt_max=500,
                success_rate_min=99.9,
            )
        )

        # 对比当前结果与基线
        result = manager.compare_with_baseline(
            baseline_id=baseline.baseline_id,
            current_run_id="20260514_110000",
        )

        if not result.passed:
            print(f"性能退化！发现 {len(result.issues)} 个问题")
            for issue in result.issues:
                print(f"  [{issue.level}] {issue.message}")

        # 趋势分析
        trend = manager.analyze_trend(
            run_ids=["run1", "run2", "run3", "run4"],
        )
    """

    def __init__(
        self,
        db_manager: Optional[DBManager] = None,
        baseline_dir: Optional[Path] = None,
    ):
        self.db = db_manager or DBManager()
        self.baseline_dir = baseline_dir or Path(__file__).parent.parent / "baselines"
        self.baseline_dir.mkdir(parents=True, exist_ok=True)

    def set_baseline(
        self,
        run_id: str,
        name: str,
        description: str = "",
        threshold: Optional[BaselineThreshold] = None,
    ) -> Optional[Baseline]:
        """
        设置性能基线

        Args:
            run_id: 测试运行ID
            name: 基线名称
            description: 描述
            threshold: 阈值配置

        Returns:
            创建的基线对象
        """
        # 获取测试运行数据
        test_run = self.db.get_test_run(run_id)
        if not test_run:
            logger.error(f"测试运行不存在: {run_id}")
            return None

        api_metrics = self.db.get_api_metrics(run_id)
        if not api_metrics:
            logger.error(f"测试运行 {run_id} 没有性能数据")
            return None

        # 构建基线指标
        baseline_metrics = []
        for metric in api_metrics:
            baseline_metrics.append(
                BaselineMetric(
                    api_name=metric.api_name,
                    median_rt=metric.median_response_time or 0,
                    p95_rt=metric.p95_response_time or 0,
                    p99_rt=metric.p99_response_time or 0,
                    avg_rt=metric.average_response_time or 0,
                    success_rate=100 - metric.failure_rate,
                    rps=metric.requests_per_second or 0,
                    request_count=metric.request_count,
                )
            )

        # 计算整体指标
        total_requests = sum(m.request_count for m in api_metrics)
        total_failures = sum(m.failure_count for m in api_metrics)

        overall_metrics = {
            "median_rt": self._weighted_avg(api_metrics, "median_response_time"),
            "p95_rt": self._weighted_avg(api_metrics, "p95_response_time"),
            "p99_rt": self._weighted_avg(api_metrics, "p99_response_time"),
            "avg_rt": self._weighted_avg(api_metrics, "average_response_time"),
            "success_rate": (
                (1 - total_failures / total_requests) * 100 if total_requests > 0 else 100
            ),
            "total_rps": sum(m.requests_per_second or 0 for m in api_metrics),
        }

        # 创建基线
        baseline = Baseline(
            baseline_id=f"baseline_{run_id}",
            name=name,
            description=description,
            created_at=datetime.now(),
            run_id=run_id,
            threshold=threshold or BaselineThreshold(),
            metrics=baseline_metrics,
            overall_metrics=overall_metrics,
        )

        # 保存到文件
        self._save_baseline(baseline)

        logger.info(f"✅ 基线已设置: {baseline.name} (ID: {baseline.baseline_id})")
        logger.info(f"   整体中位数响应时间: {overall_metrics['median_rt']:.2f}ms")
        logger.info(f"   整体 P95 响应时间: {overall_metrics['p95_rt']:.2f}ms")
        logger.info(f"   整体成功率: {overall_metrics['success_rate']:.2f}%")

        return baseline

    def get_baseline(self, baseline_id: str) -> Optional[Baseline]:
        """获取基线"""
        baseline_file = self.baseline_dir / f"{baseline_id}.json"
        if not baseline_file.exists():
            logger.warning(f"基线不存在: {baseline_id}")
            return None

        try:
            data = json.loads(baseline_file.read_text(encoding="utf-8"))
            return self._parse_baseline_from_dict(data)
        except Exception as e:
            logger.error(f"加载基线失败: {e}", exc_info=True)
            return None

    def list_baselines(self) -> List[Dict[str, str]]:
        """列出所有基线"""
        baselines = []
        for file in self.baseline_dir.glob("baseline_*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                baselines.append(
                    {
                        "baseline_id": data.get("baseline_id"),
                        "name": data.get("name"),
                        "description": data.get("description"),
                        "created_at": data.get("created_at"),
                        "run_id": data.get("run_id"),
                    }
                )
            except Exception as e:
                logger.warning(f"读取基线文件失败 {file}: {e}")
        return baselines

    def compare_with_baseline(
        self,
        baseline_id: str,
        current_run_id: str,
    ) -> Optional[BaselineComparisonResult]:
        """
        对比当前结果与基线

        Args:
            baseline_id: 基线ID
            current_run_id: 当前测试运行ID

        Returns:
            对比结果
        """
        # 加载基线
        baseline = self.get_baseline(baseline_id)
        if not baseline:
            return None

        # 获取当前测试数据
        current_metrics = self.db.get_api_metrics(current_run_id)
        if not current_metrics:
            logger.error(f"当前测试运行 {current_run_id} 没有性能数据")
            return None

        # 构建接口映射
        baseline_map = {m.api_name: m for m in baseline.metrics}
        current_map = {m.api_name: m for m in current_metrics}

        issues = []
        degraded_apis = []
        improved_apis = []
        new_apis = []
        removed_apis = []

        # 对比接口级指标
        for api_name, current_metric in current_map.items():
            if api_name not in baseline_map:
                new_apis.append(api_name)
                continue

            baseline_metric = baseline_map[api_name]

            # 计算变化百分比
            median_change = self._calc_change_pct(
                baseline_metric.median_rt,
                current_metric.median_response_time or 0,
            )
            p95_change = self._calc_change_pct(
                baseline_metric.p95_rt,
                current_metric.p95_response_time or 0,
            )

            current_success_rate = 100 - current_metric.failure_rate
            success_rate_change = self._calc_change_pct(
                baseline_metric.success_rate,
                current_success_rate,
            )

            # 检查是否退化
            is_degraded = False
            degradation_reasons = []

            if median_change and median_change > baseline.threshold.degradation_threshold:
                is_degraded = True
                degradation_reasons.append(f"中位数响应时间增加 {median_change:.1f}%")

            if p95_change and p95_change > baseline.threshold.degradation_threshold:
                is_degraded = True
                degradation_reasons.append(f"P95 响应时间增加 {p95_change:.1f}%")

            if (
                success_rate_change
                and success_rate_change < -baseline.threshold.degradation_threshold
            ):
                is_degraded = True
                degradation_reasons.append(f"成功率下降 {abs(success_rate_change):.1f}%")

            # 检查是否超过阈值
            if (
                baseline.threshold.median_rt_max
                and (current_metric.median_response_time or 0) > baseline.threshold.median_rt_max
            ):
                is_degraded = True
                degradation_reasons.append(
                    f"中位数响应时间 {current_metric.median_response_time:.1f}ms 超过阈值 {baseline.threshold.median_rt_max}ms"
                )

            if (
                baseline.threshold.p95_rt_max
                and (current_metric.p95_response_time or 0) > baseline.threshold.p95_rt_max
            ):
                is_degraded = True
                degradation_reasons.append(
                    f"P95 响应时间 {current_metric.p95_response_time:.1f}ms 超过阈值 {baseline.threshold.p95_rt_max}ms"
                )

            if current_success_rate < baseline.threshold.success_rate_min:
                is_degraded = True
                degradation_reasons.append(
                    f"成功率 {current_success_rate:.2f}% 低于阈值 {baseline.threshold.success_rate_min}%"
                )

            if is_degraded:
                degraded_apis.append(
                    {
                        "api_name": api_name,
                        "reasons": degradation_reasons,
                        "baseline_median_rt": baseline_metric.median_rt,
                        "current_median_rt": current_metric.median_response_time or 0,
                        "median_change_pct": median_change,
                        "baseline_p95_rt": baseline_metric.p95_rt,
                        "current_p95_rt": current_metric.p95_response_time or 0,
                        "p95_change_pct": p95_change,
                    }
                )

                issues.append(
                    ComparisonIssue(
                        level="error",
                        category="performance_degradation",
                        api_name=api_name,
                        message=f"接口 {api_name} 性能退化: " + "; ".join(degradation_reasons),
                        details={
                            "baseline_median_rt": baseline_metric.median_rt,
                            "current_median_rt": current_metric.median_response_time or 0,
                            "change_pct": median_change,
                        },
                    )
                )

            # 检查是否改进
            elif median_change and median_change < -baseline.threshold.improvement_threshold:
                improved_apis.append(
                    {
                        "api_name": api_name,
                        "baseline_median_rt": baseline_metric.median_rt,
                        "current_median_rt": current_metric.median_response_time or 0,
                        "improvement_pct": abs(median_change),
                    }
                )

        # 检查已删除的接口
        for api_name in baseline_map:
            if api_name not in current_map:
                removed_apis.append(api_name)

        # 计算整体性能变化
        current_overall = {
            "median_rt": self._weighted_avg(current_metrics, "median_response_time"),
            "p95_rt": self._weighted_avg(current_metrics, "p95_response_time"),
            "success_rate": (
                1
                - sum(m.failure_count for m in current_metrics)
                / sum(m.request_count for m in current_metrics)
            )
            * 100,
        }

        overall_median_change = self._calc_change_pct(
            baseline.overall_metrics["median_rt"],
            current_overall["median_rt"],
        )
        overall_p95_change = self._calc_change_pct(
            baseline.overall_metrics["p95_rt"],
            current_overall["p95_rt"],
        )
        overall_success_rate_change = self._calc_change_pct(
            baseline.overall_metrics["success_rate"],
            current_overall["success_rate"],
        )

        # 整体性能检查
        if (
            overall_median_change
            and overall_median_change > baseline.threshold.degradation_threshold
        ):
            issues.append(
                ComparisonIssue(
                    level="error",
                    category="overall_degradation",
                    api_name=None,
                    message=f"整体中位数响应时间增加 {overall_median_change:.1f}%",
                    details={
                        "baseline": baseline.overall_metrics["median_rt"],
                        "current": current_overall["median_rt"],
                    },
                )
            )

        # 判断是否通过
        passed = len([i for i in issues if i.level == "error"]) == 0

        result = BaselineComparisonResult(
            baseline=baseline,
            current_run_id=current_run_id,
            passed=passed,
            issues=issues,
            summary={
                "total_issues": len(issues),
                "errors": len([i for i in issues if i.level == "error"]),
                "warnings": len([i for i in issues if i.level == "warning"]),
                "degraded_apis_count": len(degraded_apis),
                "improved_apis_count": len(improved_apis),
                "new_apis_count": len(new_apis),
                "removed_apis_count": len(removed_apis),
            },
            overall_median_rt_change_pct=overall_median_change,
            overall_p95_rt_change_pct=overall_p95_change,
            overall_success_rate_change_pct=overall_success_rate_change,
            degraded_apis=degraded_apis,
            improved_apis=improved_apis,
            new_apis=new_apis,
            removed_apis=removed_apis,
        )

        return result

    def analyze_trend(
        self,
        run_ids: List[str],
        threshold: Optional[BaselineThreshold] = None,
    ) -> Optional[TrendAnalysisResult]:
        """
        趋势分析（连续多次测试）

        Args:
            run_ids: 测试运行ID列表（按时间顺序）
            threshold: 阈值配置

        Returns:
            趋势分析结果
        """
        if len(run_ids) < 2:
            logger.warning("至少需要 2 次测试记录才能进行趋势分析")
            return None

        threshold = threshold or BaselineThreshold()

        # 获取所有测试的整体指标
        metrics_trend = {
            "median_rt": [],
            "p95_rt": [],
            "p99_rt": [],
            "success_rate": [],
        }

        for run_id in run_ids:
            api_metrics = self.db.get_api_metrics(run_id)
            if not api_metrics:
                logger.warning(f"测试运行 {run_id} 没有数据，跳过")
                continue

            total_requests = sum(m.request_count for m in api_metrics)
            total_failures = sum(m.failure_count for m in api_metrics)

            metrics_trend["median_rt"].append(
                self._weighted_avg(api_metrics, "median_response_time")
            )
            metrics_trend["p95_rt"].append(self._weighted_avg(api_metrics, "p95_response_time"))
            metrics_trend["p99_rt"].append(self._weighted_avg(api_metrics, "p99_response_time"))
            metrics_trend["success_rate"].append(
                (1 - total_failures / total_requests) * 100 if total_requests > 0 else 100
            )

        # 检测连续退化
        consecutive_degradations = 0
        for i in range(1, len(metrics_trend["median_rt"])):
            prev = metrics_trend["median_rt"][i - 1]
            curr = metrics_trend["median_rt"][i]
            change = self._calc_change_pct(prev, curr)

            if change and change > threshold.degradation_threshold:
                consecutive_degradations += 1
            else:
                consecutive_degradations = 0

        # 判断趋势
        if len(metrics_trend["median_rt"]) >= 3:
            first_third = sum(
                metrics_trend["median_rt"][: len(metrics_trend["median_rt"]) // 3]
            ) / (len(metrics_trend["median_rt"]) // 3)
            last_third = sum(
                metrics_trend["median_rt"][-len(metrics_trend["median_rt"]) // 3 :]
            ) / (len(metrics_trend["median_rt"]) // 3)
            overall_change = self._calc_change_pct(first_third, last_third)

            if overall_change and overall_change > threshold.degradation_threshold:
                trend = "degrading"
            elif overall_change and overall_change < -threshold.improvement_threshold:
                trend = "improving"
            else:
                trend = "stable"
        else:
            trend = "unknown"

        # 生成问题
        issues = []
        if consecutive_degradations >= threshold.consecutive_degradation_count:
            issues.append(
                ComparisonIssue(
                    level="error",
                    category="consecutive_degradation",
                    api_name=None,
                    message=f"检测到连续 {consecutive_degradations} 次性能退化",
                    details={"consecutive_count": consecutive_degradations},
                )
            )

        if trend == "degrading":
            issues.append(
                ComparisonIssue(
                    level="warning",
                    category="trend_degrading",
                    api_name=None,
                    message=f"性能呈下降趋势，整体响应时间增加约 {overall_change:.1f}%",
                    details={"overall_change_pct": overall_change},
                )
            )

        return TrendAnalysisResult(
            run_ids=run_ids,
            trend=trend,
            consecutive_degradations=consecutive_degradations,
            issues=issues,
            metrics_trend=metrics_trend,
        )

    def _save_baseline(self, baseline: Baseline) -> None:
        """保存基线到文件"""
        baseline_file = self.baseline_dir / f"{baseline.baseline_id}.json"

        data = {
            "baseline_id": baseline.baseline_id,
            "name": baseline.name,
            "description": baseline.description,
            "created_at": baseline.created_at.isoformat(),
            "run_id": baseline.run_id,
            "threshold": {
                "median_rt_max": baseline.threshold.median_rt_max,
                "p95_rt_max": baseline.threshold.p95_rt_max,
                "p99_rt_max": baseline.threshold.p99_rt_max,
                "avg_rt_max": baseline.threshold.avg_rt_max,
                "success_rate_min": baseline.threshold.success_rate_min,
                "rps_min": baseline.threshold.rps_min,
                "degradation_threshold": baseline.threshold.degradation_threshold,
                "improvement_threshold": baseline.threshold.improvement_threshold,
                "consecutive_degradation_count": baseline.threshold.consecutive_degradation_count,
            },
            "metrics": [
                {
                    "api_name": m.api_name,
                    "median_rt": m.median_rt,
                    "p95_rt": m.p95_rt,
                    "p99_rt": m.p99_rt,
                    "avg_rt": m.avg_rt,
                    "success_rate": m.success_rate,
                    "rps": m.rps,
                    "request_count": m.request_count,
                }
                for m in baseline.metrics
            ],
            "overall_metrics": baseline.overall_metrics,
        }

        baseline_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _parse_baseline_from_dict(data: Dict) -> Baseline:
        """从字典解析基线"""
        threshold_data = data.get("threshold", {})
        threshold = BaselineThreshold(
            median_rt_max=threshold_data.get("median_rt_max"),
            p95_rt_max=threshold_data.get("p95_rt_max"),
            p99_rt_max=threshold_data.get("p99_rt_max"),
            avg_rt_max=threshold_data.get("avg_rt_max"),
            success_rate_min=threshold_data.get("success_rate_min", 99.0),
            rps_min=threshold_data.get("rps_min"),
            degradation_threshold=threshold_data.get("degradation_threshold", 10.0),
            improvement_threshold=threshold_data.get("improvement_threshold", 10.0),
            consecutive_degradation_count=threshold_data.get("consecutive_degradation_count", 3),
        )

        metrics = [
            BaselineMetric(
                api_name=m["api_name"],
                median_rt=m["median_rt"],
                p95_rt=m["p95_rt"],
                p99_rt=m["p99_rt"],
                avg_rt=m["avg_rt"],
                success_rate=m["success_rate"],
                rps=m["rps"],
                request_count=m["request_count"],
            )
            for m in data.get("metrics", [])
        ]

        return Baseline(
            baseline_id=data["baseline_id"],
            name=data["name"],
            description=data.get("description", ""),
            created_at=datetime.fromisoformat(data["created_at"]),
            run_id=data["run_id"],
            threshold=threshold,
            metrics=metrics,
            overall_metrics=data.get("overall_metrics", {}),
        )

    @staticmethod
    def _weighted_avg(metrics: List[ApiMetric], attr: str) -> float:
        """计算加权平均（按请求数加权）"""
        total_requests = sum(m.request_count for m in metrics)
        if total_requests == 0:
            return 0.0

        weighted_sum = 0
        for m in metrics:
            value = getattr(m, attr)
            if value is not None:
                weighted_sum += value * m.request_count

        return weighted_sum / total_requests

    @staticmethod
    def _calc_change_pct(baseline: float, current: float) -> Optional[float]:
        """计算变化百分比"""
        if baseline == 0:
            return None
        return ((current - baseline) / baseline) * 100

# -*- coding: utf-8 -*-
# @Time    : 2026/05/21
# @Author  : xuhaoo
# @File    : anomaly_detector.py
# @Software: PyCharm

"""
异常时段检测器

自动识别时间序列数据中的性能异常时段
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class AnomalyPeriod:
    """异常时段数据结构"""

    start_time: datetime
    end_time: datetime
    duration: int  # 秒
    severity: str  # critical/high/medium/low
    metrics: Dict  # 异常指标
    deviation: float  # 偏离度
    anomaly_type: str  # response_time/error_rate/throughput/resource


class AnomalyDetector:
    """
    异常时段检测器

    使用统计方法（3σ原则）识别时间序列中的异常点，
    并将连续异常点合并为异常时段

    使用示例：
        detector = AnomalyDetector()

        # 准备时间序列数据
        df = pd.DataFrame({
            'timestamp': [...],
            'response_time_p95': [...],
            'error_rate': [...],
            'qps': [...]
        })

        # 检测异常时段
        anomalies = detector.detect_anomaly_periods(df)

        for anomaly in anomalies:
            print(f"异常时段: {anomaly.start_time} - {anomaly.end_time}")
            print(f"严重程度: {anomaly.severity}")
            print(f"偏离度: {anomaly.deviation:.2%}")
    """

    def __init__(self, window_size: int = 5, sigma_threshold: float = 3.0, min_duration: int = 60):
        """
        初始化异常检测器

        Args:
            window_size: 滑动窗口大小（分钟）
            sigma_threshold: 异常判定阈值（σ倍数）
            min_duration: 最小异常时长（秒）
        """
        self.window_size = window_size
        self.sigma_threshold = sigma_threshold
        self.min_duration = min_duration

    def detect_anomaly_periods(
        self, time_series_data: pd.DataFrame, baseline_data: Optional[pd.DataFrame] = None
    ) -> List[AnomalyPeriod]:
        """
        检测异常时段

        Args:
            time_series_data: 时间序列数据，必须包含 timestamp 列
            baseline_data: 基线数据（可选），用于对比

        Returns:
            异常时段列表
        """
        if time_series_data.empty:
            logger.warning("时间序列数据为空，无法检测异常")
            return []

        logger.info(f"开始检测异常时段，数据点数: {len(time_series_data)}")

        all_anomalies = []

        # 检测响应时间异常
        if "response_time_p95" in time_series_data.columns:
            anomalies = self._detect_metric_anomalies(
                time_series_data,
                "response_time_p95",
                anomaly_type="response_time",
                baseline_data=baseline_data,
            )
            all_anomalies.extend(anomalies)

        # 检测错误率异常
        if "error_rate" in time_series_data.columns:
            anomalies = self._detect_error_rate_anomalies(
                time_series_data, baseline_data=baseline_data
            )
            all_anomalies.extend(anomalies)

        # 检测吞吐量异常
        if "qps" in time_series_data.columns:
            anomalies = self._detect_throughput_anomalies(
                time_series_data, baseline_data=baseline_data
            )
            all_anomalies.extend(anomalies)

        # 检测资源异常
        resource_metrics = ["cpu_usage", "memory_usage", "disk_usage"]
        for metric in resource_metrics:
            if metric in time_series_data.columns:
                anomalies = self._detect_resource_anomalies(
                    time_series_data, metric, baseline_data=baseline_data
                )
                all_anomalies.extend(anomalies)

        # 合并相邻异常时段
        merged_anomalies = self._merge_adjacent_anomalies(all_anomalies)

        # 过滤掉持续时间过短的异常
        filtered_anomalies = [a for a in merged_anomalies if a.duration >= self.min_duration]

        logger.info(f"检测到 {len(filtered_anomalies)} 个异常时段")

        return filtered_anomalies

    def _detect_metric_anomalies(
        self,
        data: pd.DataFrame,
        metric_name: str,
        anomaly_type: str,
        baseline_data: Optional[pd.DataFrame] = None,
    ) -> List[AnomalyPeriod]:
        """检测指标异常"""
        if metric_name not in data.columns:
            return []

        metric_values = data[metric_name].values
        timestamps = pd.to_datetime(data["timestamp"])

        # 计算基线统计量
        if baseline_data is not None and metric_name in baseline_data.columns:
            baseline_mean = baseline_data[metric_name].mean()
            baseline_std = baseline_data[metric_name].std()
        else:
            baseline_mean = np.mean(metric_values)
            baseline_std = np.std(metric_values)

        if baseline_std == 0:
            logger.warning(f"{metric_name} 标准差为0，无法检测异常")
            return []

        # 计算异常阈值
        upper_threshold = baseline_mean + self.sigma_threshold * baseline_std

        # 识别异常点
        anomaly_points = []
        for i, (value, ts) in enumerate(zip(metric_values, timestamps)):
            if value > upper_threshold:
                deviation = (value - baseline_mean) / baseline_mean
                anomaly_points.append(
                    {
                        "index": i,
                        "timestamp": ts,
                        "value": value,
                        "deviation": deviation,
                        "baseline": baseline_mean,
                        "threshold": upper_threshold,
                    }
                )

        # 将连续异常点组合成异常时段
        anomaly_periods = self._group_anomaly_points(anomaly_points, anomaly_type, metric_name)

        return anomaly_periods

    def _detect_error_rate_anomalies(
        self, data: pd.DataFrame, baseline_data: Optional[pd.DataFrame] = None
    ) -> List[AnomalyPeriod]:
        """检测错误率异常"""
        if "error_rate" not in data.columns:
            return []

        error_rates = data["error_rate"].values
        timestamps = pd.to_datetime(data["timestamp"])

        # 错误率异常判定标准
        # 1. 错误率 > 1%
        # 2. 错误率 > 基线5倍
        if baseline_data is not None and "error_rate" in baseline_data.columns:
            baseline_error_rate = baseline_data["error_rate"].mean()
        else:
            baseline_error_rate = np.mean(error_rates)

        anomaly_points = []
        for i, (rate, ts) in enumerate(zip(error_rates, timestamps)):
            is_anomaly = False

            # 条件1: 错误率超过1%
            if rate > 0.01:
                is_anomaly = True

            # 条件2: 错误率超过基线5倍
            if baseline_error_rate > 0 and rate > baseline_error_rate * 5:
                is_anomaly = True

            if is_anomaly:
                deviation = (rate - baseline_error_rate) / max(baseline_error_rate, 0.001)
                anomaly_points.append(
                    {
                        "index": i,
                        "timestamp": ts,
                        "value": rate,
                        "deviation": deviation,
                        "baseline": baseline_error_rate,
                    }
                )

        anomaly_periods = self._group_anomaly_points(anomaly_points, "error_rate", "error_rate")

        return anomaly_periods

    def _detect_throughput_anomalies(
        self, data: pd.DataFrame, baseline_data: Optional[pd.DataFrame] = None
    ) -> List[AnomalyPeriod]:
        """检测吞吐量异常（骤降）"""
        if "qps" not in data.columns:
            return []

        qps_values = data["qps"].values
        timestamps = pd.to_datetime(data["timestamp"])

        # 计算基线
        if baseline_data is not None and "qps" in baseline_data.columns:
            baseline_mean = baseline_data["qps"].mean()
            baseline_std = baseline_data["qps"].std()
        else:
            baseline_mean = np.mean(qps_values)
            baseline_std = np.std(qps_values)

        if baseline_std == 0:
            return []

        # 吞吐量骤降阈值
        lower_threshold = baseline_mean - self.sigma_threshold * baseline_std

        anomaly_points = []
        for i, (value, ts) in enumerate(zip(qps_values, timestamps)):
            if value < lower_threshold:
                deviation = (baseline_mean - value) / baseline_mean
                anomaly_points.append(
                    {
                        "index": i,
                        "timestamp": ts,
                        "value": value,
                        "deviation": deviation,
                        "baseline": baseline_mean,
                        "threshold": lower_threshold,
                    }
                )

        anomaly_periods = self._group_anomaly_points(anomaly_points, "throughput", "qps")

        return anomaly_periods

    def _detect_resource_anomalies(
        self, data: pd.DataFrame, metric_name: str, baseline_data: Optional[pd.DataFrame] = None
    ) -> List[AnomalyPeriod]:
        """检测资源使用率异常"""
        if metric_name not in data.columns:
            return []

        values = data[metric_name].values
        timestamps = pd.to_datetime(data["timestamp"])

        # 资源使用率阈值：85%
        threshold = 0.85

        anomaly_points = []
        for i, (value, ts) in enumerate(zip(values, timestamps)):
            if value > threshold:
                deviation = value - threshold
                anomaly_points.append(
                    {
                        "index": i,
                        "timestamp": ts,
                        "value": value,
                        "deviation": deviation,
                        "baseline": threshold,
                    }
                )

        anomaly_periods = self._group_anomaly_points(anomaly_points, "resource", metric_name)

        return anomaly_periods

    def _group_anomaly_points(
        self, anomaly_points: List[Dict], anomaly_type: str, metric_name: str
    ) -> List[AnomalyPeriod]:
        """将连续异常点组合成异常时段"""
        if not anomaly_points:
            return []

        periods = []
        current_group = [anomaly_points[0]]

        for i in range(1, len(anomaly_points)):
            prev_point = anomaly_points[i - 1]
            curr_point = anomaly_points[i]

            # 如果时间间隔小于窗口大小，认为是连续的
            time_diff = (curr_point["timestamp"] - prev_point["timestamp"]).total_seconds()

            if time_diff <= self.window_size * 60:
                current_group.append(curr_point)
            else:
                # 创建异常时段
                period = self._create_anomaly_period(current_group, anomaly_type, metric_name)
                if period:
                    periods.append(period)
                current_group = [curr_point]

        # 处理最后一组
        if current_group:
            period = self._create_anomaly_period(current_group, anomaly_type, metric_name)
            if period:
                periods.append(period)

        return periods

    def _create_anomaly_period(
        self, anomaly_points: List[Dict], anomaly_type: str, metric_name: str
    ) -> Optional[AnomalyPeriod]:
        """创建异常时段对象"""
        if not anomaly_points:
            return None

        start_time = anomaly_points[0]["timestamp"]
        end_time = anomaly_points[-1]["timestamp"]
        duration = int((end_time - start_time).total_seconds())

        # 计算平均偏离度
        avg_deviation = np.mean([p["deviation"] for p in anomaly_points])

        # 计算严重程度
        severity = self._calculate_severity(avg_deviation, anomaly_type)

        # 收集指标数据
        metrics = {
            "metric_name": metric_name,
            "avg_value": np.mean([p["value"] for p in anomaly_points]),
            "max_value": max([p["value"] for p in anomaly_points]),
            "baseline": anomaly_points[0].get("baseline", 0),
            "point_count": len(anomaly_points),
        }

        return AnomalyPeriod(
            start_time=start_time,
            end_time=end_time,
            duration=duration,
            severity=severity,
            metrics=metrics,
            deviation=avg_deviation,
            anomaly_type=anomaly_type,
        )

    def _calculate_severity(self, deviation: float, anomaly_type: str) -> str:
        """
        计算严重程度

        Args:
            deviation: 偏离度
            anomaly_type: 异常类型

        Returns:
            严重程度: critical/high/medium/low
        """
        if anomaly_type == "error_rate":
            # 错误率异常更严重
            if deviation > 5.0:
                return "critical"
            elif deviation > 2.0:
                return "high"
            elif deviation > 1.0:
                return "medium"
            else:
                return "low"
        else:
            # 其他指标
            if deviation > 1.0:  # 100%偏离
                return "critical"
            elif deviation > 0.5:  # 50%偏离
                return "high"
            elif deviation > 0.2:  # 20%偏离
                return "medium"
            else:
                return "low"

    def _merge_adjacent_anomalies(self, anomalies: List[AnomalyPeriod]) -> List[AnomalyPeriod]:
        """
        合并相邻的异常时段

        如果两个异常时段的时间间隔小于窗口大小，则合并
        """
        if not anomalies:
            return []

        # 按开始时间排序
        sorted_anomalies = sorted(anomalies, key=lambda x: x.start_time)

        merged = [sorted_anomalies[0]]

        for current in sorted_anomalies[1:]:
            last = merged[-1]

            # 计算时间间隔
            gap = (current.start_time - last.end_time).total_seconds()

            # 如果间隔小于窗口大小且类型相同，则合并
            if gap <= self.window_size * 60 and current.anomaly_type == last.anomaly_type:
                # 合并时段
                merged[-1] = AnomalyPeriod(
                    start_time=last.start_time,
                    end_time=current.end_time,
                    duration=int((current.end_time - last.start_time).total_seconds()),
                    severity=max(
                        last.severity,
                        current.severity,
                        key=lambda s: ["low", "medium", "high", "critical"].index(s),
                    ),
                    metrics={
                        **last.metrics,
                        "merged_from": [
                            last.metrics.get("metric_name"),
                            current.metrics.get("metric_name"),
                        ],
                    },
                    deviation=max(last.deviation, current.deviation),
                    anomaly_type=last.anomaly_type,
                )
            else:
                merged.append(current)

        return merged

# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : models.py
# @Software: PyCharm

"""
数据模型定义
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional


@dataclass
class TestRun:
    """测试运行记录"""

    run_id: str
    run_time: datetime
    har_file_path: Optional[str] = None
    locust_file_path: Optional[str] = None
    report_file_path: Optional[str] = None
    users: Optional[int] = None
    spawn_rate: Optional[int] = None
    duration: Optional[int] = None
    gateway_host: Optional[str] = None
    version_tag: Optional[str] = None
    weight_strategy: Optional[str] = "mixed"
    recording_method: Optional[str] = None  # 录制方式: 'auto' 或 'manual'
    notes: Optional[str] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def to_dict(self):
        """转换为字典（用于数据库插入）"""
        return {
            "run_id": self.run_id,
            "run_time": self.run_time,
            "har_file_path": self.har_file_path,
            "locust_file_path": self.locust_file_path,
            "report_file_path": self.report_file_path,
            "users": self.users,
            "spawn_rate": self.spawn_rate,
            "duration": self.duration,
            "gateway_host": self.gateway_host,
            "version_tag": self.version_tag,
            "weight_strategy": self.weight_strategy,
            "recording_method": self.recording_method,
            "notes": self.notes,
        }


@dataclass
class ApiMetric:
    """接口性能指标"""

    run_id: str
    api_name: str
    api_url: str
    method: Optional[str] = None
    request_count: int = 0
    failure_count: int = 0
    median_response_time: Optional[float] = None
    average_response_time: Optional[float] = None
    min_response_time: Optional[float] = None
    max_response_time: Optional[float] = None
    p90_response_time: Optional[float] = None
    p95_response_time: Optional[float] = None
    p99_response_time: Optional[float] = None
    requests_per_second: Optional[float] = None
    failures_per_second: Optional[float] = None
    average_content_size: Optional[int] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def to_dict(self):
        """转换为字典（用于数据库插入）"""
        return {
            "run_id": self.run_id,
            "api_name": self.api_name,
            "api_url": self.api_url,
            "method": self.method,
            "request_count": self.request_count,
            "failure_count": self.failure_count,
            "median_response_time": self.median_response_time,
            "average_response_time": self.average_response_time,
            "min_response_time": self.min_response_time,
            "max_response_time": self.max_response_time,
            "p90_response_time": self.p90_response_time,
            "p95_response_time": self.p95_response_time,
            "p99_response_time": self.p99_response_time,
            "requests_per_second": self.requests_per_second,
            "failures_per_second": self.failures_per_second,
            "average_content_size": self.average_content_size,
        }

    @property
    def failure_rate(self) -> float:
        """失败率"""
        if self.request_count == 0:
            return 0.0
        return (self.failure_count / self.request_count) * 100


@dataclass
class ServiceMonitorMetric:
    """服务监控指标（Grafana数据）"""

    run_id: str
    service_name: str
    metric_name: str  # cpu_usage, memory_usage, network_receive, network_transmit
    timestamps: str  # JSON数组：时间戳列表（毫秒）
    values: str  # JSON数组：指标值列表
    unit: str = ""  # 单位（%, MB, KB/s 等）
    namespace: Optional[str] = None
    avg_value: Optional[float] = None
    max_value: Optional[float] = None
    min_value: Optional[float] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def to_dict(self):
        """转换为字典（用于数据库插入）"""
        return {
            "run_id": self.run_id,
            "service_name": self.service_name,
            "metric_name": self.metric_name,
            "timestamps": self.timestamps,
            "values": self.values,
            "unit": self.unit,
            "namespace": self.namespace,
            "avg_value": self.avg_value,
            "max_value": self.max_value,
            "min_value": self.min_value,
        }

    def get_timestamps_list(self) -> List[int]:
        """获取时间戳列表"""
        try:
            return json.loads(self.timestamps)
        except:
            return []

    def get_values_list(self) -> List[float]:
        """获取值列表"""
        try:
            return json.loads(self.values)
        except:
            return []


@dataclass
class SkyWalkingMetric:
    """SkyWalking APM 监控数据"""

    run_id: str
    data_json: str  # 完整的 SkyWalking 数据（JSON 格式）
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def to_dict(self):
        """转换为字典（用于数据库插入）"""
        return {
            "run_id": self.run_id,
            "data_json": self.data_json,
        }

    def get_data(self) -> dict:
        """获取解析后的数据"""
        try:
            return json.loads(self.data_json)
        except:
            return {}

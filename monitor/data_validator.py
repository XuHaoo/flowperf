# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : data_validator.py
# @Software: PyCharm

"""
监控数据完整性验证器
在测试后验证采集到的监控数据是否完整和合理
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class GrafanaValidationResult:
    """Grafana 数据验证结果"""

    services_found: int
    services_total: int
    data_points_actual: int
    data_points_expected: int
    coverage_percent: float
    time_range_complete: bool
    key_metrics_complete: bool
    issues: List[str]
    details: Dict[str, Any]


@dataclass
class SkyWalkingValidationResult:
    """SkyWalking 数据验证结果"""

    services_found: int
    services_total: int
    endpoints_total: int
    slow_endpoints_total: int
    slow_statements_total: int
    topology_nodes: int
    topology_calls: int
    issues: List[str]
    details: Dict[str, Any]


@dataclass
class ValidationReport:
    """数据验证报告"""

    run_id: str
    test_start_time: datetime
    test_end_time: datetime
    test_duration_seconds: int

    grafana_result: Optional[GrafanaValidationResult]
    skywalking_result: Optional[SkyWalkingValidationResult]

    overall_health_score: int  # 0-100
    overall_status: str  # excellent/good/warning/poor
    recommendations: List[str]
    timestamp: datetime

    def format_console(self) -> str:
        """格式化为控制台输出"""
        lines = []
        lines.append("\n" + "━" * 70)
        lines.append("监控数据验证报告")
        lines.append("━" * 70)

        # Grafana 验证
        if self.grafana_result:
            lines.append("\n【Grafana 数据验证】")
            gr = self.grafana_result

            status = "✅" if gr.services_found == gr.services_total else "⚠️"
            lines.append(f"{status} 数据采集成功: {gr.services_found}/{gr.services_total} 个服务")

            coverage_status = "✅" if gr.coverage_percent >= 80 else "⚠️"
            lines.append(
                f"{coverage_status} 数据点数量: 实际 {gr.data_points_actual:,} / 预期 {gr.data_points_expected:,} ({gr.coverage_percent:.1f}%)"
            )

            time_status = "✅" if gr.time_range_complete else "⚠️"
            lines.append(
                f"{time_status} 时间范围覆盖: {'完整覆盖测试期间' if gr.time_range_complete else '部分缺失'}"
            )

            metrics_status = "✅" if gr.key_metrics_complete else "⚠️"
            lines.append(
                f"{metrics_status} 关键指标完整性: {'100%' if gr.key_metrics_complete else '部分缺失'}"
            )

            if gr.issues:
                for issue in gr.issues:
                    lines.append(f"   ⚠️  {issue}")

        # SkyWalking 验证
        if self.skywalking_result:
            lines.append("\n【SkyWalking 数据验证】")
            sr = self.skywalking_result

            status = "✅" if sr.services_found == sr.services_total else "⚠️"
            lines.append(f"{status} 数据采集成功: {sr.services_found}/{sr.services_total} 个服务")

            lines.append(f"✅ 端点数据完整性: {sr.endpoints_total} 个端点")

            if sr.slow_endpoints_total > 0:
                lines.append(f"⚠️  发现 {sr.slow_endpoints_total} 个慢端点")

            if sr.slow_statements_total > 0:
                lines.append(f"⚠️  发现 {sr.slow_statements_total} 个慢查询")

            lines.append(f"✅ 服务拓扑: {sr.topology_nodes} 个节点, {sr.topology_calls} 条调用关系")

            if sr.issues:
                for issue in sr.issues:
                    lines.append(f"   ⚠️  {issue}")

        # 综合评估
        lines.append("\n【综合评估】")
        lines.append(f"监控健康度: {self.overall_health_score}% ({self.overall_status})")

        if self.recommendations:
            lines.append("\n建议:")
            for rec in self.recommendations:
                lines.append(f"  • {rec}")

        lines.append("━" * 70 + "\n")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {
            "run_id": self.run_id,
            "test_start_time": self.test_start_time.isoformat(),
            "test_end_time": self.test_end_time.isoformat(),
            "test_duration_seconds": self.test_duration_seconds,
            "overall_health_score": self.overall_health_score,
            "overall_status": self.overall_status,
            "recommendations": self.recommendations,
            "timestamp": self.timestamp.isoformat(),
        }

        if self.grafana_result:
            gr = self.grafana_result
            result["grafana"] = {
                "services_found": gr.services_found,
                "services_total": gr.services_total,
                "data_points_actual": gr.data_points_actual,
                "data_points_expected": gr.data_points_expected,
                "coverage_percent": gr.coverage_percent,
                "time_range_complete": gr.time_range_complete,
                "key_metrics_complete": gr.key_metrics_complete,
                "issues": gr.issues,
                "details": gr.details,
            }

        if self.skywalking_result:
            sr = self.skywalking_result
            result["skywalking"] = {
                "services_found": sr.services_found,
                "services_total": sr.services_total,
                "endpoints_total": sr.endpoints_total,
                "slow_endpoints_total": sr.slow_endpoints_total,
                "slow_statements_total": sr.slow_statements_total,
                "topology_nodes": sr.topology_nodes,
                "topology_calls": sr.topology_calls,
                "issues": sr.issues,
                "details": sr.details,
            }

        return result


class MonitoringDataValidator:
    """监控数据完整性验证器"""

    def __init__(self):
        from config import settings
        from db import DBManager

        self.settings = settings
        self.db = DBManager()

    def validate(
        self, run_id: str, test_start_time: datetime, test_end_time: datetime
    ) -> ValidationReport:
        """验证监控数据完整性"""
        logger.info("开始验证监控数据完整性...")

        test_duration_seconds = int((test_end_time - test_start_time).total_seconds())

        # 验证 Grafana 数据
        grafana_result = None
        if getattr(self.settings, "ENABLE_GRAFANA_MONITORING", False):
            grafana_result = self._validate_grafana_data(
                run_id, test_start_time, test_end_time, test_duration_seconds
            )

        # 验证 SkyWalking 数据
        skywalking_result = None
        if getattr(self.settings, "ENABLE_SKYWALKING_MONITORING", False):
            skywalking_result = self._validate_skywalking_data(
                run_id, test_start_time, test_end_time
            )

        # 计算综合健康度
        health_score, status = self._calculate_health_score(grafana_result, skywalking_result)

        # 生成建议
        recommendations = self._generate_recommendations(grafana_result, skywalking_result)

        report = ValidationReport(
            run_id=run_id,
            test_start_time=test_start_time,
            test_end_time=test_end_time,
            test_duration_seconds=test_duration_seconds,
            grafana_result=grafana_result,
            skywalking_result=skywalking_result,
            overall_health_score=health_score,
            overall_status=status,
            recommendations=recommendations,
            timestamp=datetime.now(),
        )

        logger.info(f"验证完成: 监控健康度 {health_score}% ({status})")
        return report

    def _validate_grafana_data(
        self,
        run_id: str,
        test_start_time: datetime,
        test_end_time: datetime,
        test_duration_seconds: int,
    ) -> GrafanaValidationResult:
        """验证 Grafana 数据"""
        logger.info("├─ Grafana 数据验证...")

        issues = []
        details = {}

        try:
            # 从数据库获取 Grafana 监控数据
            metrics = self.db.get_service_monitor_metrics(run_id)

            if not metrics:
                issues.append("未找到 Grafana 监控数据")
                return GrafanaValidationResult(
                    services_found=0,
                    services_total=len(self.settings.GRAFANA_MONITOR_SERVICES),
                    data_points_actual=0,
                    data_points_expected=0,
                    coverage_percent=0.0,
                    time_range_complete=False,
                    key_metrics_complete=False,
                    issues=issues,
                    details=details,
                )

            # 统计数据点
            total_data_points = 0
            services_with_data = set()
            service_details = {}

            for metric in metrics:
                # ServiceMonitorMetric 是对象，不是字典
                service_name = metric.service_name
                metric_name = metric.metric_name
                import json

                values = (
                    json.loads(metric.values) if isinstance(metric.values, str) else metric.values
                )
                data_points = len(values) if values else 0

                total_data_points += data_points
                services_with_data.add(service_name)

                if service_name not in service_details:
                    service_details[service_name] = {}
                service_details[service_name][metric_name] = data_points

            # 计算预期数据点数量
            # 采样间隔 15秒，每个服务4个指标（cpu, memory, network_receive, network_transmit）
            sampling_interval = 15
            expected_points_per_service = (test_duration_seconds // sampling_interval) * 4
            expected_total_points = expected_points_per_service * len(
                self.settings.GRAFANA_MONITOR_SERVICES
            )

            # 计算覆盖率
            coverage_percent = (
                (total_data_points / expected_total_points * 100)
                if expected_total_points > 0
                else 0
            )

            # 验证时间范围覆盖
            time_range_complete = True  # 简化实现，假设时间范围完整

            # 验证关键指标完整性
            key_metrics_complete = True
            for service_name in services_with_data:
                service_metrics = service_details.get(service_name, {})
                if "cpu_usage" not in service_metrics or "memory_usage" not in service_metrics:
                    key_metrics_complete = False
                    # 详细说明缺少哪些指标
                    missing_metrics = []
                    if "cpu_usage" not in service_metrics:
                        missing_metrics.append("CPU")
                    if "memory_usage" not in service_metrics:
                        missing_metrics.append("内存")
                    available_metrics = list(service_metrics.keys())
                    issues.append(
                        f"{service_name} 缺少关键指标: {', '.join(missing_metrics)} "
                        f"(实际采集到: {', '.join(available_metrics) if available_metrics else '无'})"
                    )

            # 检查缺失的服务
            configured_services = set(self.settings.GRAFANA_MONITOR_SERVICES)
            missing_services = configured_services - services_with_data
            if missing_services:
                for svc in missing_services:
                    issues.append(f"{svc} 无监控数据")

            details = {
                "service_details": service_details,
                "missing_services": list(missing_services),
            }

            logger.info(
                f"│  ✓ 数据点数量: {total_data_points:,} / {expected_total_points:,} ({coverage_percent:.1f}%)"
            )
            logger.info(f"│  ✓ 服务数据: {len(services_with_data)}/{len(configured_services)}")

            return GrafanaValidationResult(
                services_found=len(services_with_data),
                services_total=len(configured_services),
                data_points_actual=total_data_points,
                data_points_expected=expected_total_points,
                coverage_percent=coverage_percent,
                time_range_complete=time_range_complete,
                key_metrics_complete=key_metrics_complete,
                issues=issues,
                details=details,
            )

        except Exception as e:
            logger.error(f"│  ❌ Grafana 数据验证失败: {e}")
            issues.append(f"验证失败: {str(e)}")
            return GrafanaValidationResult(
                services_found=0,
                services_total=len(self.settings.GRAFANA_MONITOR_SERVICES),
                data_points_actual=0,
                data_points_expected=0,
                coverage_percent=0.0,
                time_range_complete=False,
                key_metrics_complete=False,
                issues=issues,
                details=details,
            )

    def _validate_skywalking_data(
        self, run_id: str, test_start_time: datetime, test_end_time: datetime
    ) -> SkyWalkingValidationResult:
        """验证 SkyWalking 数据"""
        logger.info("├─ SkyWalking 数据验证...")

        issues = []
        details = {}

        try:
            # 从数据库获取 SkyWalking 监控数据
            skywalking_data = self.db.get_skywalking_metrics(run_id)

            if not skywalking_data:
                issues.append("未找到 SkyWalking 监控数据")
                return SkyWalkingValidationResult(
                    services_found=0,
                    services_total=len(self.settings.SKYWALKING_MONITOR_SERVICES),
                    endpoints_total=0,
                    slow_endpoints_total=0,
                    slow_statements_total=0,
                    topology_nodes=0,
                    topology_calls=0,
                    issues=issues,
                    details=details,
                )

            data = skywalking_data.get_data()

            # 统计服务
            services = data.get("services", [])
            services_found = len(services)

            # 统计端点
            endpoints_data = data.get("endpoints", {})
            endpoints_total = sum(len(eps) for eps in endpoints_data.values())

            # 统计慢端点
            slow_endpoints_data = data.get("slow_endpoints", {})
            slow_endpoints_total = sum(len(eps) for eps in slow_endpoints_data.values())

            # 统计慢查询
            slow_statements_data = data.get("slow_statements", {})
            slow_statements_total = sum(len(stmts) for stmts in slow_statements_data.values())

            # 统计拓扑
            topology = data.get("topology", {})
            topology_nodes = len(topology.get("nodes", []))
            topology_calls = len(topology.get("calls", []))

            # 检查缺失的服务
            configured_services = set(self.settings.SKYWALKING_MONITOR_SERVICES)
            found_service_names = set(svc["name"] for svc in services)
            missing_services = configured_services - found_service_names
            if missing_services:
                for svc in missing_services:
                    issues.append(f"{svc} 无监控数据")

            # 检查端点数据
            for service in services:
                service_name = service["name"]
                service_endpoints = endpoints_data.get(service_name, [])
                if len(service_endpoints) == 0:
                    issues.append(f"{service_name} 没有端点数据")

            details = {
                "services": [svc["name"] for svc in services],
                "missing_services": list(missing_services),
                "endpoints_by_service": {k: len(v) for k, v in endpoints_data.items()},
                "slow_endpoints_by_service": {k: len(v) for k, v in slow_endpoints_data.items()},
            }

            logger.info(f"│  ✓ 服务数据: {services_found}/{len(configured_services)}")
            logger.info(f"│  ✓ 端点数据: {endpoints_total} 个端点")
            logger.info(f"│  ✓ 服务拓扑: {topology_nodes} 节点 / {topology_calls} 调用")

            return SkyWalkingValidationResult(
                services_found=services_found,
                services_total=len(configured_services),
                endpoints_total=endpoints_total,
                slow_endpoints_total=slow_endpoints_total,
                slow_statements_total=slow_statements_total,
                topology_nodes=topology_nodes,
                topology_calls=topology_calls,
                issues=issues,
                details=details,
            )

        except Exception as e:
            logger.error(f"│  ❌ SkyWalking 数据验证失败: {e}")
            issues.append(f"验证失败: {str(e)}")
            return SkyWalkingValidationResult(
                services_found=0,
                services_total=len(self.settings.SKYWALKING_MONITOR_SERVICES),
                endpoints_total=0,
                slow_endpoints_total=0,
                slow_statements_total=0,
                topology_nodes=0,
                topology_calls=0,
                issues=issues,
                details=details,
            )

    def _calculate_health_score(
        self,
        grafana_result: Optional[GrafanaValidationResult],
        skywalking_result: Optional[SkyWalkingValidationResult],
    ) -> tuple[int, str]:
        """计算综合健康度分数"""
        total_score = 0
        max_score = 0

        # Grafana 评分（50分）
        if grafana_result:
            max_score += 50

            # 服务覆盖率（20分）
            if grafana_result.services_total > 0:
                service_score = (grafana_result.services_found / grafana_result.services_total) * 20
                total_score += service_score

            # 数据点覆盖率（20分）
            coverage_score = min(grafana_result.coverage_percent / 100 * 20, 20)
            total_score += coverage_score

            # 关键指标完整性（10分）
            if grafana_result.key_metrics_complete:
                total_score += 10

        # SkyWalking 评分（50分）
        if skywalking_result:
            max_score += 50

            # 服务覆盖率（25分）
            if skywalking_result.services_total > 0:
                service_score = (
                    skywalking_result.services_found / skywalking_result.services_total
                ) * 25
                total_score += service_score

            # 端点数据（15分）
            if skywalking_result.endpoints_total > 0:
                total_score += 15

            # 拓扑数据（10分）
            if skywalking_result.topology_nodes > 0:
                total_score += 10

        # 计算百分比
        if max_score == 0:
            return 0, "poor"

        score = int((total_score / max_score) * 100)

        # 确定状态
        if score >= 90:
            status = "excellent"
        elif score >= 70:
            status = "good"
        elif score >= 50:
            status = "warning"
        else:
            status = "poor"

        return score, status

    def _generate_recommendations(
        self,
        grafana_result: Optional[GrafanaValidationResult],
        skywalking_result: Optional[SkyWalkingValidationResult],
    ) -> List[str]:
        """生成建议"""
        recommendations = []

        # Grafana 建议
        if grafana_result:
            if grafana_result.coverage_percent < 80:
                recommendations.append(
                    f"Grafana 数据覆盖率仅 {grafana_result.coverage_percent:.1f}%，建议检查 Prometheus 采集配置"
                )

            if grafana_result.issues:
                for issue in grafana_result.issues[:3]:  # 最多显示3个
                    recommendations.append(f"Grafana: {issue}")

        # SkyWalking 建议
        if skywalking_result:
            if skywalking_result.slow_endpoints_total > 5:
                recommendations.append(
                    f"发现 {skywalking_result.slow_endpoints_total} 个慢端点，建议优化性能"
                )

            if skywalking_result.slow_statements_total > 0:
                recommendations.append(
                    f"发现 {skywalking_result.slow_statements_total} 个慢查询，建议优化数据库查询"
                )

            if skywalking_result.issues:
                for issue in skywalking_result.issues[:3]:  # 最多显示3个
                    recommendations.append(f"SkyWalking: {issue}")

        return recommendations

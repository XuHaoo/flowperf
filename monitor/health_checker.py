# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : health_checker.py
# @Software: PyCharm

"""
监控系统健康检查器
在测试前验证 Grafana 和 SkyWalking 的连接性和服务可用性
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ServiceCheckResult:
    """单个服务的检查结果"""

    service_name: str
    found_in_grafana: bool
    found_in_skywalking: bool
    grafana_namespace: Optional[str] = None
    skywalking_last_data: Optional[str] = None
    error_message: Optional[str] = None


@dataclass
class PrecheckReport:
    """预检查报告"""

    grafana_connected: bool
    grafana_datasource_available: bool
    skywalking_connected: bool
    service_results: List[ServiceCheckResult]
    total_services: int
    grafana_services_found: int
    skywalking_services_found: int
    has_issues: bool
    recommendations: List[str]
    timestamp: datetime

    def format_console(self) -> str:
        """格式化为控制台输出"""
        lines = []
        lines.append("\n" + "━" * 70)
        lines.append("监控系统预检查报告")
        lines.append("━" * 70)

        # Grafana 检查
        status = "✅" if self.grafana_connected else "❌"
        lines.append(f"{status} Grafana 连接: {'正常' if self.grafana_connected else '失败'}")

        if self.grafana_connected:
            ds_status = "✅" if self.grafana_datasource_available else "❌"
            lines.append(
                f"{ds_status} Prometheus 数据源: {'可用' if self.grafana_datasource_available else '不可用'}"
            )
            lines.append(
                f"✅ 服务检查: {self.grafana_services_found}/{self.total_services} 个服务在 Grafana 中找到"
            )

        # SkyWalking 检查
        status = "✅" if self.skywalking_connected else "❌"
        lines.append(f"{status} SkyWalking 连接: {'正常' if self.skywalking_connected else '失败'}")

        if self.skywalking_connected:
            lines.append(
                f"✅ 服务检查: {self.skywalking_services_found}/{self.total_services} 个服务在 SkyWalking 中找到"
            )

        # 服务详情
        if self.service_results:
            lines.append("\n服务详情:")
            for result in self.service_results:
                grafana_icon = "✅" if result.found_in_grafana else "⚠️"
                skywalking_icon = "✅" if result.found_in_skywalking else "⚠️"

                line = f"  {result.service_name}:"
                if result.found_in_grafana:
                    line += f" {grafana_icon} Grafana(ns:{result.grafana_namespace})"
                else:
                    line += f" {grafana_icon} Grafana(未找到)"

                if result.found_in_skywalking:
                    line += f" {skywalking_icon} SkyWalking(最近:{result.skywalking_last_data})"
                else:
                    line += f" {skywalking_icon} SkyWalking(未找到)"

                lines.append(line)

        # 建议
        if self.recommendations:
            lines.append("\n建议:")
            for rec in self.recommendations:
                lines.append(f"  • {rec}")

        lines.append("━" * 70 + "\n")
        return "\n".join(lines)

    def has_critical_issues(self) -> bool:
        """是否有严重问题（连接失败）"""
        return not self.grafana_connected or not self.skywalking_connected

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        # 确定状态
        grafana_status = (
            "healthy"
            if self.grafana_connected and self.grafana_datasource_available
            else "error" if not self.grafana_connected else "warning"
        )
        skywalking_status = "healthy" if self.skywalking_connected else "error"
        overall_status = (
            "healthy"
            if grafana_status == "healthy" and skywalking_status == "healthy"
            else "warning" if "error" not in [grafana_status, skywalking_status] else "error"
        )

        # 收集问题
        issues = []
        if not self.grafana_connected:
            issues.append("Grafana 连接失败")
        if not self.grafana_datasource_available:
            issues.append("Prometheus 数据源不可用")
        if not self.skywalking_connected:
            issues.append("SkyWalking 连接失败")

        return {
            "run_id": datetime.now().strftime("%Y%m%d_%H%M%S"),
            "grafana_status": grafana_status,
            "skywalking_status": skywalking_status,
            "overall_status": overall_status,
            "issues": issues,
            "recommendations": self.recommendations,
            "grafana_connected": self.grafana_connected,
            "grafana_datasource_available": self.grafana_datasource_available,
            "skywalking_connected": self.skywalking_connected,
            "total_services": self.total_services,
            "grafana_services_found": self.grafana_services_found,
            "skywalking_services_found": self.skywalking_services_found,
            "has_issues": self.has_issues,
            "timestamp": self.timestamp.isoformat(),
            "service_results": [
                {
                    "service_name": r.service_name,
                    "found_in_grafana": r.found_in_grafana,
                    "found_in_skywalking": r.found_in_skywalking,
                    "grafana_namespace": r.grafana_namespace,
                    "skywalking_last_data": r.skywalking_last_data,
                    "error_message": r.error_message,
                }
                for r in self.service_results
            ],
        }


class MonitoringHealthChecker:
    """监控系统健康检查器"""

    def __init__(self):
        from config import settings

        self.settings = settings
        self.grafana_client = None
        self.skywalking_client = None

    def run_precheck(self) -> PrecheckReport:
        """运行预检查"""
        logger.info("开始监控系统预检查...")

        # 检查是否启用监控
        grafana_enabled = getattr(self.settings, "ENABLE_GRAFANA_MONITORING", False)
        skywalking_enabled = getattr(self.settings, "ENABLE_SKYWALKING_MONITORING", False)

        if not grafana_enabled and not skywalking_enabled:
            logger.info("监控功能未启用，跳过预检查")
            return self._create_empty_report()

        # 初始化客户端
        grafana_connected = False
        grafana_datasource_available = False
        skywalking_connected = False

        if grafana_enabled:
            grafana_connected, grafana_datasource_available = self._check_grafana_connection()

        if skywalking_enabled:
            skywalking_connected = self._check_skywalking_connection()

        # 检查服务
        service_results = []
        if grafana_enabled or skywalking_enabled:
            service_results = self._check_services(
                grafana_enabled and grafana_connected, skywalking_enabled and skywalking_connected
            )

        # 统计结果
        total_services = len(service_results)
        grafana_services_found = sum(1 for r in service_results if r.found_in_grafana)
        skywalking_services_found = sum(1 for r in service_results if r.found_in_skywalking)

        # 生成建议
        recommendations = self._generate_recommendations(
            grafana_connected, skywalking_connected, service_results
        )

        has_issues = (
            (grafana_enabled and not grafana_connected)
            or (skywalking_enabled and not skywalking_connected)
            or len(recommendations) > 0
        )

        report = PrecheckReport(
            grafana_connected=grafana_connected,
            grafana_datasource_available=grafana_datasource_available,
            skywalking_connected=skywalking_connected,
            service_results=service_results,
            total_services=total_services,
            grafana_services_found=grafana_services_found,
            skywalking_services_found=skywalking_services_found,
            has_issues=has_issues,
            recommendations=recommendations,
            timestamp=datetime.now(),
        )

        logger.info("预检查完成")
        return report

    def _check_grafana_connection(self) -> tuple[bool, bool]:
        """检查 Grafana 连接"""
        logger.info("├─ Grafana 连接测试...")
        try:
            from monitor.grafana_client import GrafanaClient

            self.grafana_client = GrafanaClient(
                grafana_url=self.settings.GRAFANA_URL,
                username=self.settings.GRAFANA_USERNAME,
                password=self.settings.GRAFANA_PASSWORD,
                service_namespaces=getattr(self.settings, "GRAFANA_SERVICE_NAMESPACES", {}),
            )

            # 测试连接
            if not self.grafana_client.test_connection():
                logger.error("│  ❌ Grafana API 连接失败")
                return False, False

            logger.info("│  ✓ API 连接正常")

            # 测试数据源
            datasource_id = self.grafana_client.get_prometheus_datasource_id()
            if datasource_id is None:
                logger.error("│  ❌ Prometheus 数据源不可用")
                return True, False

            logger.info(f"│  ✓ Prometheus 数据源可用 (ID: {datasource_id})")
            return True, True

        except Exception as e:
            logger.error(f"│  ❌ Grafana 连接失败: {e}")
            return False, False

    def _check_skywalking_connection(self) -> bool:
        """检查 SkyWalking 连接"""
        logger.info("├─ SkyWalking 连接测试...")
        try:
            from monitor.skywalking_client import SkyWalkingClient

            self.skywalking_client = SkyWalkingClient(oap_url=self.settings.SKYWALKING_OAP_URL)

            # 尝试获取服务列表（最近5分钟）
            end_time = datetime.now()
            start_time = end_time - timedelta(minutes=5)
            services = self.skywalking_client.get_services(start_time, end_time)

            if services is None:
                logger.error("│  ❌ GraphQL 端点连接失败")
                return False

            logger.info(f"│  ✓ GraphQL 端点正常 (找到 {len(services)} 个服务)")
            return True

        except Exception as e:
            logger.error(f"│  ❌ SkyWalking 连接失败: {e}")
            return False

    def _check_services(
        self, check_grafana: bool, check_skywalking: bool
    ) -> List[ServiceCheckResult]:
        """检查配置的服务是否存在"""
        logger.info("├─ 服务存在性检查...")

        # 获取配置的服务列表
        service_names = set()
        if check_grafana:
            service_names.update(getattr(self.settings, "GRAFANA_MONITOR_SERVICES", []))
        if check_skywalking:
            service_names.update(getattr(self.settings, "SKYWALKING_MONITOR_SERVICES", []))

        if not service_names:
            logger.warning("│  ⚠️  未配置监控服务列表")
            return []

        results = []
        end_time = datetime.now()
        start_time = end_time - timedelta(minutes=5)

        for service_name in service_names:
            result = ServiceCheckResult(
                service_name=service_name, found_in_grafana=False, found_in_skywalking=False
            )

            # 检查 Grafana
            if check_grafana and self.grafana_client:
                try:
                    namespace = self.grafana_client._find_pod_namespace(
                        service_name, start_time, end_time
                    )
                    if namespace:
                        result.found_in_grafana = True
                        result.grafana_namespace = namespace
                        logger.info(f"│  ✓ {service_name} (Grafana: ns={namespace})")
                    else:
                        logger.warning(f"│  ⚠️  {service_name} (Grafana: 未找到)")
                except Exception as e:
                    logger.warning(f"│  ⚠️  {service_name} (Grafana: 检查失败 - {e})")

            # 检查 SkyWalking
            if check_skywalking and self.skywalking_client:
                try:
                    services = self.skywalking_client.get_services(start_time, end_time)
                    for svc in services:
                        if service_name.lower() in svc["name"].lower():
                            result.found_in_skywalking = True
                            result.skywalking_last_data = "最近5分钟内"
                            logger.info(f"│  ✓ {service_name} (SkyWalking: {svc['name']})")
                            break

                    if not result.found_in_skywalking:
                        logger.warning(f"│  ⚠️  {service_name} (SkyWalking: 未找到)")
                except Exception as e:
                    logger.warning(f"│  ⚠️  {service_name} (SkyWalking: 检查失败 - {e})")

            results.append(result)

        return results

    def _generate_recommendations(
        self,
        grafana_connected: bool,
        skywalking_connected: bool,
        service_results: List[ServiceCheckResult],
    ) -> List[str]:
        """生成建议"""
        recommendations = []

        # 连接问题
        if not grafana_connected:
            recommendations.append("Grafana 连接失败，请检查 GRAFANA_URL 和认证信息")

        if not skywalking_connected:
            recommendations.append("SkyWalking 连接失败，请检查 SKYWALKING_OAP_URL")

        # 服务问题
        for result in service_results:
            if not result.found_in_grafana and not result.found_in_skywalking:
                recommendations.append(
                    f"{result.service_name} 在两个监控系统中都未找到，请检查服务部署状态"
                )
            elif not result.found_in_grafana:
                recommendations.append(
                    f"{result.service_name} 在 Grafana 中未找到，可能服务未部署或命名不匹配"
                )
            elif not result.found_in_skywalking:
                recommendations.append(
                    f"{result.service_name} 在 SkyWalking 中未找到，可能未配置 Agent"
                )

        return recommendations

    def _create_empty_report(self) -> PrecheckReport:
        """创建空报告（监控未启用）"""
        return PrecheckReport(
            grafana_connected=False,
            grafana_datasource_available=False,
            skywalking_connected=False,
            service_results=[],
            total_services=0,
            grafana_services_found=0,
            skywalking_services_found=0,
            has_issues=False,
            recommendations=[],
            timestamp=datetime.now(),
        )

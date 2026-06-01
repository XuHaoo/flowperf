# -*- coding: utf-8 -*-
# @Time    : 2026/05/21
# @Author  : xuhaoo
# @File    : production_analyzer.py
# @Software: PyCharm

"""
生产环境诊断分析器

用于分析生产环境的性能数据，无需运行压测
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd

from analyzer.anomaly_detector import AnomalyDetector, AnomalyPeriod
from analyzer.bottleneck_detector import BottleneckDetector
from analyzer.suggestion_generator import SuggestionGenerator
from config import settings
from db import DBManager
from monitor.grafana_client import GrafanaClient
from monitor.skywalking_client import SkyWalkingClient
from utils.logger import get_logger

logger = get_logger(__name__)


class ProductionAnalyzer:
    """
    生产环境诊断分析器

    分析生产环境的监控数据，识别性能问题和异常时段

    使用示例：
        analyzer = ProductionAnalyzer()

        # 分析指定时间段
        report = analyzer.analyze(
            start_time=datetime(2026, 5, 20, 14, 0, 0),
            end_time=datetime(2026, 5, 20, 15, 0, 0),
            services=['user-biz', 'order-biz']
        )

        print(f"健康度评分: {report['health_score']}")
        print(f"发现 {len(report['anomalies'])} 个异常时段")

        # 分析最近1小时
        report = analyzer.analyze_recent(hours=1)

        # 分析昨天全天
        report = analyzer.analyze_yesterday()
    """

    def __init__(self, db_manager: DBManager = None):
        """
        初始化生产分析器

        Args:
            db_manager: 数据库管理器（可选）
        """
        self.db = db_manager or DBManager()
        self.skywalking_client = SkyWalkingClient()
        self.grafana_client = GrafanaClient(
            grafana_url=settings.GRAFANA_URL,
            username=settings.GRAFANA_USERNAME,
            password=settings.GRAFANA_PASSWORD,
            service_namespaces=getattr(settings, "GRAFANA_SERVICE_NAMESPACES", {}),
        )
        self.anomaly_detector = AnomalyDetector()
        self.bottleneck_detector = BottleneckDetector()
        self.suggestion_generator = SuggestionGenerator()

    def analyze(
        self,
        start_time: datetime,
        end_time: datetime,
        services: List[str],
        auto_detect: bool = True,
    ) -> Dict:
        """
        分析指定时间段的生产环境性能

        Args:
            start_time: 开始时间
            end_time: 结束时间
            services: 服务列表
            auto_detect: 是否自动检测异常时段

        Returns:
            分析报告字典
        """
        logger.info(f"开始分析生产环境: {start_time} - {end_time}, 服务: {services}")

        # 1. 采集监控数据
        monitoring_data = self._collect_monitoring_data(start_time, end_time, services)

        if not monitoring_data:
            logger.warning("未采集到监控数据")
            return self._create_empty_report(start_time, end_time, services)

        # 2. 检测异常时段
        anomalies = []
        if auto_detect:
            anomalies = self._detect_anomalies(monitoring_data)
            logger.info(f"检测到 {len(anomalies)} 个异常时段")

        # 3. 根因分析
        root_causes = []
        for anomaly in anomalies:
            root_cause = self._analyze_root_cause(anomaly, monitoring_data)
            if root_cause:
                root_causes.append(root_cause)

        # 4. 瓶颈检测
        bottlenecks = self._detect_bottlenecks(monitoring_data)

        # 5. 生成优化建议
        suggestions = self._generate_suggestions(anomalies, bottlenecks)

        # 6. 计算健康度评分
        health_score = self._calculate_health_score(anomalies, bottlenecks, monitoring_data)

        # 7. 生成报告
        report = {
            "analysis_mode": "production",
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "services": services,
            "health_score": health_score,
            "anomalies": [self._anomaly_to_dict(a) for a in anomalies],
            "root_causes": root_causes,
            "bottlenecks": [self._bottleneck_to_dict(b) for b in bottlenecks],
            "suggestions": suggestions,
            "monitoring_data": monitoring_data,
            "summary": self._generate_summary(anomalies, bottlenecks, health_score),
        }

        # 8. 保存到数据库
        self._save_report(report)

        logger.info(f"生产环境分析完成，健康度评分: {health_score}")

        return report

    def analyze_recent(self, hours: int = 1, services: Optional[List[str]] = None) -> Dict:
        """
        分析最近N小时的性能

        Args:
            hours: 小时数
            services: 服务列表（可选，默认分析所有服务）

        Returns:
            分析报告
        """
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        if services is None:
            services = self._get_all_services()

        return self.analyze(start_time, end_time, services)

    def analyze_yesterday(self, services: Optional[List[str]] = None) -> Dict:
        """
        分析昨天全天的性能

        Args:
            services: 服务列表（可选）

        Returns:
            分析报告
        """
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday_start = today - timedelta(days=1)
        yesterday_end = today

        if services is None:
            services = self._get_all_services()

        return self.analyze(yesterday_start, yesterday_end, services)

    def analyze_time_range(
        self, start_str: str, end_str: str, services: Optional[List[str]] = None
    ) -> Dict:
        """
        分析指定时间范围（字符串格式）

        Args:
            start_str: 开始时间字符串，格式: "2026-05-20 14:00:00"
            end_str: 结束时间字符串
            services: 服务列表

        Returns:
            分析报告
        """
        start_time = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
        end_time = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")

        if services is None:
            services = self._get_all_services()

        return self.analyze(start_time, end_time, services)

    def _collect_monitoring_data(
        self, start_time: datetime, end_time: datetime, services: List[str]
    ) -> Dict:
        """采集监控数据"""
        logger.info("开始采集监控数据...")

        monitoring_data = {
            "time_range": {"start": start_time.isoformat(), "end": end_time.isoformat()},
            "services": services,
            "metrics": {},
            "traces": {},
            "service_metrics": {},
        }

        try:
            # 先获取所有服务列表
            all_services = self.skywalking_client.get_services(start_time, end_time)
            monitoring_data["services"] = all_services

            # 采集 SkyWalking 数据
            for service in services:
                logger.info(f"采集服务 {service} 的 SkyWalking 数据")

                # 服务指标
                service_metrics = self.skywalking_client.get_service_metrics(
                    service_name=service, start_time=start_time, end_time=end_time
                )
                monitoring_data["service_metrics"][service] = service_metrics

                # 端点指标
                # 先获取服务ID
                service_id = None
                for svc in monitoring_data.get("services", []):
                    if svc.get("name") == service:
                        service_id = svc.get("id")
                        break

                if service_id:
                    endpoints = self.skywalking_client.get_service_endpoints(
                        service_id, start_time, end_time
                    )
                    for endpoint in endpoints[:20]:  # 限制前20个端点
                        endpoint_metrics = self.skywalking_client.get_endpoint_metrics(
                            endpoint_id=endpoint.get("id"), start_time=start_time, end_time=end_time
                        )
                        if endpoint_metrics:
                            monitoring_data["metrics"][endpoint.get("name")] = endpoint_metrics

            # 采集 Grafana 数据
            logger.info("采集 Grafana 监控数据")
            grafana_metrics = self.grafana_client.query_range(
                start_time=start_time, end_time=end_time, services=services
            )
            monitoring_data["grafana_metrics"] = grafana_metrics

        except Exception as e:
            logger.error(f"采集监控数据失败: {e}", exc_info=True)

        return monitoring_data

    def _detect_anomalies(self, monitoring_data: Dict) -> List[AnomalyPeriod]:
        """检测异常时段"""
        logger.info("开始检测异常时段...")

        # 构建时间序列数据
        time_series_data = self._build_time_series(monitoring_data)

        if time_series_data.empty:
            logger.warning("时间序列数据为空，无法检测异常")
            return []

        # 使用异常检测器
        anomalies = self.anomaly_detector.detect_anomaly_periods(time_series_data)

        return anomalies

    def _build_time_series(self, monitoring_data: Dict) -> pd.DataFrame:
        """构建时间序列数据"""
        records = []

        # 从服务指标构建时间序列
        for service, metrics in monitoring_data.get("service_metrics", {}).items():
            if not metrics:
                continue

            # 提取时间序列数据
            for metric_name, values in metrics.items():
                if isinstance(values, list):
                    for item in values:
                        if isinstance(item, dict) and "timestamp" in item:
                            records.append(
                                {
                                    "timestamp": item["timestamp"],
                                    "service": service,
                                    "metric": metric_name,
                                    "value": item.get("value", 0),
                                }
                            )

        if not records:
            return pd.DataFrame()

        df = pd.DataFrame(records)

        # 透视表：将不同指标转换为列
        pivot_df = df.pivot_table(
            index="timestamp", columns="metric", values="value", aggfunc="mean"
        ).reset_index()

        return pivot_df

    def _analyze_root_cause(self, anomaly: AnomalyPeriod, monitoring_data: Dict) -> Optional[Dict]:
        """根因分析"""
        logger.info(f"分析异常时段根因: {anomaly.start_time} - {anomaly.end_time}")

        root_cause = {
            "anomaly_period": {
                "start_time": anomaly.start_time.isoformat(),
                "end_time": anomaly.end_time.isoformat(),
                "duration": anomaly.duration,
                "severity": anomaly.severity,
            },
            "type": "unknown",
            "confidence": 0.0,
            "evidence": [],
            "description": "",
        }

        # 根据异常类型分析根因
        if anomaly.anomaly_type == "response_time":
            root_cause.update(self._analyze_response_time_root_cause(anomaly, monitoring_data))
        elif anomaly.anomaly_type == "error_rate":
            root_cause.update(self._analyze_error_rate_root_cause(anomaly, monitoring_data))
        elif anomaly.anomaly_type == "throughput":
            root_cause.update(self._analyze_throughput_root_cause(anomaly, monitoring_data))
        elif anomaly.anomaly_type == "resource":
            root_cause.update(self._analyze_resource_root_cause(anomaly, monitoring_data))

        return root_cause

    def _analyze_response_time_root_cause(
        self, anomaly: AnomalyPeriod, monitoring_data: Dict
    ) -> Dict:
        """分析响应时间异常的根因"""
        evidence = []
        root_type = "unknown"
        confidence = 0.5

        # 检查数据库指标
        db_metrics = monitoring_data.get("grafana_metrics", {}).get("database", {})
        if db_metrics:
            # 检查慢查询
            slow_queries = db_metrics.get("slow_queries", 0)
            if slow_queries > 10:
                evidence.append(f"检测到 {slow_queries} 个慢查询")
                root_type = "database"
                confidence = 0.8

        # 检查下游服务
        service_metrics = monitoring_data.get("service_metrics", {})
        for service, metrics in service_metrics.items():
            response_time = metrics.get("response_time", 0)
            if response_time > 1000:
                evidence.append(f"下游服务 {service} 响应时间 {response_time}ms")
                root_type = "downstream"
                confidence = 0.7

        return {
            "type": root_type,
            "confidence": confidence,
            "evidence": evidence,
            "description": f"响应时间异常，可能原因: {root_type}",
        }

    def _analyze_error_rate_root_cause(self, anomaly: AnomalyPeriod, monitoring_data: Dict) -> Dict:
        """分析错误率异常的根因"""
        return {
            "type": "application",
            "confidence": 0.6,
            "evidence": ["错误率突增"],
            "description": "应用程序错误率异常",
        }

    def _analyze_throughput_root_cause(self, anomaly: AnomalyPeriod, monitoring_data: Dict) -> Dict:
        """分析吞吐量异常的根因"""
        return {
            "type": "traffic",
            "confidence": 0.6,
            "evidence": ["吞吐量骤降"],
            "description": "流量异常或服务降级",
        }

    def _analyze_resource_root_cause(self, anomaly: AnomalyPeriod, monitoring_data: Dict) -> Dict:
        """分析资源异常的根因"""
        metric_name = anomaly.metrics.get("metric_name", "")
        return {
            "type": "resource",
            "confidence": 0.7,
            "evidence": [f"{metric_name} 使用率过高"],
            "description": f"资源不足: {metric_name}",
        }

    def _detect_bottlenecks(self, monitoring_data: Dict) -> List:
        """检测性能瓶颈"""
        logger.info("开始检测性能瓶颈...")

        # 构建分析数据
        analysis_data = {"api_metrics": []}

        # 从监控数据提取 API 指标
        for endpoint, metrics in monitoring_data.get("metrics", {}).items():
            if metrics:
                analysis_data["api_metrics"].append(
                    {
                        "name": endpoint,
                        "response_time_p95": metrics.get("response_time_p95", 0),
                        "response_time_avg": metrics.get("response_time_avg", 0),
                        "request_count": metrics.get("request_count", 0),
                        "error_rate": metrics.get("error_rate", 0),
                    }
                )

        # 使用瓶颈检测器
        bottlenecks = self.bottleneck_detector.detect(analysis_data, monitoring_data)

        return bottlenecks

    def _generate_suggestions(
        self, anomalies: List[AnomalyPeriod], bottlenecks: List
    ) -> List[Dict]:
        """生成优化建议"""
        suggestions = []

        # 为每个瓶颈生成建议
        for bottleneck in bottlenecks:
            suggestion = self.suggestion_generator.generate_from_bottleneck(bottleneck)
            if suggestion:
                suggestions.append(suggestion)

        return suggestions

    def _calculate_health_score(
        self, anomalies: List[AnomalyPeriod], bottlenecks: List, monitoring_data: Dict
    ) -> int:
        """
        计算健康度评分 (0-100)

        评分规则:
        - 基础分: 100
        - 每个 critical 异常: -20
        - 每个 high 异常: -10
        - 每个 medium 异常: -5
        - 每个 low 异常: -2
        - 每个 critical 瓶颈: -15
        - 每个 high 瓶颈: -8
        """
        score = 100

        # 异常扣分
        for anomaly in anomalies:
            if anomaly.severity == "critical":
                score -= 20
            elif anomaly.severity == "high":
                score -= 10
            elif anomaly.severity == "medium":
                score -= 5
            elif anomaly.severity == "low":
                score -= 2

        # 瓶颈扣分
        for bottleneck in bottlenecks:
            severity = getattr(bottleneck, "severity", "medium")
            if severity == "critical":
                score -= 15
            elif severity == "high":
                score -= 8

        # 确保分数在 0-100 范围内
        score = max(0, min(100, score))

        return score

    def _generate_summary(
        self, anomalies: List[AnomalyPeriod], bottlenecks: List, health_score: int
    ) -> str:
        """生成分析摘要"""
        summary_parts = []

        summary_parts.append(f"健康度评分: {health_score}/100")

        if anomalies:
            critical_count = sum(1 for a in anomalies if a.severity == "critical")
            high_count = sum(1 for a in anomalies if a.severity == "high")
            summary_parts.append(f"检测到 {len(anomalies)} 个异常时段")
            if critical_count > 0:
                summary_parts.append(f"其中 {critical_count} 个严重异常")
        else:
            summary_parts.append("未检测到异常时段")

        if bottlenecks:
            summary_parts.append(f"发现 {len(bottlenecks)} 个性能瓶颈")
        else:
            summary_parts.append("未发现明显瓶颈")

        return "；".join(summary_parts)

    def _get_all_services(self) -> List[str]:
        """获取所有服务列表"""
        try:
            services = self.skywalking_client.get_all_services()
            return [s.get("name") for s in services if s.get("name")]
        except Exception as e:
            logger.error(f"获取服务列表失败: {e}")
            return []

    def _anomaly_to_dict(self, anomaly: AnomalyPeriod) -> Dict:
        """将异常对象转换为字典"""
        return {
            "start_time": anomaly.start_time.isoformat(),
            "end_time": anomaly.end_time.isoformat(),
            "duration": anomaly.duration,
            "severity": anomaly.severity,
            "metrics": anomaly.metrics,
            "deviation": anomaly.deviation,
            "anomaly_type": anomaly.anomaly_type,
        }

    def _bottleneck_to_dict(self, bottleneck) -> Dict:
        """将瓶颈对象转换为字典"""
        return {
            "type": bottleneck.type,
            "severity": bottleneck.severity,
            "target": bottleneck.target,
            "metrics": bottleneck.metrics,
            "evidence": bottleneck.evidence,
            "suggestion": bottleneck.suggestion,
        }

    def _save_report(self, report: Dict):
        """保存分析报告到数据库"""
        try:
            import json
            from decimal import Decimal

            # 生成 run_id
            run_id = f"prod_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            # 准备数据
            insert_data = {
                "run_id": run_id,
                "analysis_mode": "production",
                "health_score": report["health_score"],
                "total_issues": len(report["anomalies"]) + len(report["bottlenecks"]),
                "critical_issues": sum(
                    1 for a in report["anomalies"] if a["severity"] == "critical"
                ),
                "analysis_data": json.dumps(report, default=str, ensure_ascii=False),
            }

            # 插入数据库
            self.db.execute(
                """
                INSERT INTO intelligent_analysis_reports
                (run_id, analysis_mode, health_score, total_issues, critical_issues, analysis_data)
                VALUES (%(run_id)s, %(analysis_mode)s, %(health_score)s, %(total_issues)s, %(critical_issues)s, %(analysis_data)s)
                """,
                insert_data,
            )

            logger.info(f"分析报告已保存: {run_id}")

        except Exception as e:
            logger.error(f"保存分析报告失败: {e}", exc_info=True)

    def _create_empty_report(
        self, start_time: datetime, end_time: datetime, services: List[str]
    ) -> Dict:
        """创建空报告"""
        return {
            "analysis_mode": "production",
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "services": services,
            "health_score": 100,
            "anomalies": [],
            "root_causes": [],
            "bottlenecks": [],
            "suggestions": [],
            "monitoring_data": {},
            "summary": "未采集到监控数据",
        }

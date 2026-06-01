# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : production_analysis.py
# @Software: PyCharm

"""
生产监控分析模块
负责生产环境的监控数据采集、智能分析和报告生成
"""
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

from analyzer.intelligent_analyzer import IntelligentAnalyzer
from runner.production_report_generator import generate_production_report
from services.monitoring_service import MonitoringService
from utils.logger import get_logger

logger = get_logger(__name__)


class ProductionAnalyzer:
    """生产监控分析器"""

    def __init__(
        self,
        skywalking_url: Optional[str] = None,
        grafana_url: Optional[str] = None,
        grafana_token: Optional[str] = None,
    ):
        """
        初始化生产监控分析器

        Args:
            skywalking_url: SkyWalking OAP 地址
            grafana_url: Grafana 地址
            grafana_token: Grafana API Token
        """
        self.monitoring_service = MonitoringService(
            skywalking_url=skywalking_url,
            grafana_url=grafana_url,
            grafana_token=grafana_token,
        )
        self.analyzer = IntelligentAnalyzer()

    def analyze_by_hours(
        self,
        hours: int = 3,
        services: Optional[List[str]] = None,
        namespace: Optional[str] = None,
    ) -> Optional[Path]:
        """
        分析最近几小时的生产监控数据

        Args:
            hours: 最近几小时
            services: 服务名称列表（可选）
            namespace: Kubernetes 命名空间（可选）

        Returns:
            报告文件路径
        """
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        return self.analyze_by_time_range(
            start_time=start_time,
            end_time=end_time,
            services=services,
            namespace=namespace,
        )

    def analyze_by_time_range(
        self,
        start_time: datetime,
        end_time: datetime,
        services: Optional[List[str]] = None,
        namespace: Optional[str] = None,
    ) -> Optional[Path]:
        """
        分析指定时间范围的生产监控数据

        Args:
            start_time: 开始时间
            end_time: 结束时间
            services: 服务名称列表（可选）
            namespace: Kubernetes 命名空间（可选）

        Returns:
            报告文件路径
        """
        logger.info("=" * 80)
        logger.info("生产监控分析")
        logger.info("=" * 80)
        logger.info(f"时间范围: {start_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if services:
            logger.info(f"目标服务: {', '.join(services)}")
        if namespace:
            logger.info(f"命名空间: {namespace}")
        logger.info("=" * 80)

        # 步骤 1: 健康检查
        logger.info("\n📋 步骤 1: 监控系统健康检查")
        health_status = self.monitoring_service.health_check()
        self._print_health_status(health_status)

        if not any(v for v in health_status.values() if v is True):
            logger.error("✗ 所有监控系统都不可用，无法继续")
            return None

        # 步骤 2: 采集监控数据
        logger.info("\n📊 步骤 2: 采集监控数据")

        # 加载配置
        try:
            from config.settings import SLOW_SQL_CONFIG
            config = {"slow_sql": SLOW_SQL_CONFIG}
        except Exception as e:
            logger.warning(f"⚠ 无法加载配置，使用默认值: {e}")
            config = None

        monitoring_data = self.monitoring_service.collect_all_data(
            start_time=start_time,
            end_time=end_time,
            services=services,
            namespace=namespace,
            config=config,
        )

        if not monitoring_data.get("skywalking") and not monitoring_data.get("grafana"):
            logger.error("✗ 未采集到任何监控数据")
            return None

        # 步骤 3: 智能分析
        logger.info("\n🧠 步骤 3: 智能分析")
        analysis_result = self._analyze_data(monitoring_data)

        if not analysis_result:
            logger.error("✗ 智能分析失败")
            return None

        # 步骤 4: 生成报告
        logger.info("\n📝 步骤 4: 生成报告")
        report_path = self._generate_report(
            monitoring_data=monitoring_data.get("skywalking", {}),
            analysis_result=analysis_result,
            start_time=start_time,
            end_time=end_time,
        )

        if report_path:
            logger.info("\n" + "=" * 80)
            logger.info("✅ 生产监控分析完成")
            logger.info("=" * 80)
            logger.info(f"健康度评分: {analysis_result['health_score']}/100")
            logger.info(f"检测到瓶颈: {len(analysis_result['bottlenecks'])} 个")
            logger.info(f"优化建议: {len(analysis_result['suggestions'])} 条")
            logger.info(f"报告路径: {report_path}")
            logger.info("=" * 80)

        return report_path

    def _print_health_status(self, health_status: Dict[str, Optional[bool]]):
        """打印健康检查状态"""
        for system, status in health_status.items():
            if status is None:
                logger.info(f"  ⊝ {system.upper()}: 未配置")
            elif status:
                logger.info(f"  ✓ {system.upper()}: 正常")
            else:
                logger.warning(f"  ✗ {system.upper()}: 异常")

    def _analyze_data(self, monitoring_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        智能分析监控数据

        Args:
            monitoring_data: 监控数据

        Returns:
            分析结果
        """
        try:
            # 提取 SkyWalking 数据
            skywalking_data = monitoring_data.get("skywalking", {})

            if not skywalking_data:
                logger.warning("⚠ 没有 SkyWalking 数据，跳过智能分析")
                return None

            # 包装数据（与 run.py 中的修复一致）
            wrapped_monitor_data = {"trace_data": skywalking_data}

            # 生成运行 ID
            run_id = f"production_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            # 执行智能分析
            analysis_result = self.analyzer.analyze(
                run_id=run_id,
                analysis_data={},  # 生产模式没有压测数据
                monitor_data=wrapped_monitor_data,
                performance_analysis=None,
            )

            logger.info(f"✓ 智能分析完成")
            logger.info(f"  健康度评分: {analysis_result['health_score']}/100")
            logger.info(f"  检测到瓶颈: {len(analysis_result['bottlenecks'])} 个")
            logger.info(f"  优化建议: {len(analysis_result['suggestions'])} 条")

            return analysis_result

        except Exception as e:
            logger.error(f"✗ 智能分析失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _generate_report(
        self,
        monitoring_data: Dict[str, Any],
        analysis_result: Dict[str, Any],
        start_time: datetime,
        end_time: datetime,
    ) -> Optional[Path]:
        """
        生成生产监控报告

        Args:
            monitoring_data: 监控数据
            analysis_result: 分析结果
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            报告文件路径
        """
        try:
            report_path = generate_production_report(
                monitoring_data=monitoring_data,
                intelligent_analysis=analysis_result,
                start_time=start_time,
                end_time=end_time,
            )

            logger.info(f"✓ 报告生成成功: {report_path}")
            return report_path

        except Exception as e:
            logger.error(f"✗ 报告生成失败: {e}")
            import traceback
            traceback.print_exc()
            return None


def analyze_production(
    hours: Optional[int] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    services: Optional[List[str]] = None,
    namespace: Optional[str] = None,
    skywalking_url: Optional[str] = None,
    grafana_url: Optional[str] = None,
    grafana_token: Optional[str] = None,
) -> Optional[Path]:
    """
    生产监控分析的便捷函数

    Args:
        hours: 最近几小时（与 start_time/end_time 互斥）
        start_time: 开始时间
        end_time: 结束时间
        services: 服务名称列表
        namespace: Kubernetes 命名空间
        skywalking_url: SkyWalking OAP 地址
        grafana_url: Grafana 地址
        grafana_token: Grafana API Token

    Returns:
        报告文件路径
    """
    analyzer = ProductionAnalyzer(
        skywalking_url=skywalking_url,
        grafana_url=grafana_url,
        grafana_token=grafana_token,
    )

    if start_time and end_time:
        return analyzer.analyze_by_time_range(
            start_time=start_time,
            end_time=end_time,
            services=services,
            namespace=namespace,
        )
    else:
        return analyzer.analyze_by_hours(
            hours=hours or 3,
            services=services,
            namespace=namespace,
        )
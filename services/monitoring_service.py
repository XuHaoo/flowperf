# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : monitoring_service.py
# @Software: PyCharm

"""
监控服务模块
统一的监控数据采集接口，支持 SkyWalking 和 Grafana
"""
from datetime import datetime
from typing import Dict, List, Optional, Any

from monitor.skywalking_client import SkyWalkingClient
from monitor.grafana_client import GrafanaClient
from utils.logger import get_logger

logger = get_logger(__name__)


class MonitoringService:
    """监控服务 - 统一的监控数据采集接口"""

    def __init__(
        self,
        skywalking_url: Optional[str] = None,
        grafana_url: Optional[str] = None,
        grafana_token: Optional[str] = None,
    ):
        """
        初始化监控服务

        Args:
            skywalking_url: SkyWalking OAP 地址
            grafana_url: Grafana 地址
            grafana_token: Grafana API Token
        """
        self.skywalking_url = skywalking_url
        self.grafana_url = grafana_url
        self.grafana_token = grafana_token

        # 延迟初始化客户端
        self._skywalking_client = None
        self._grafana_client = None

    @property
    def skywalking_client(self) -> Optional[SkyWalkingClient]:
        """获取 SkyWalking 客户端（延迟初始化）"""
        if self._skywalking_client is None and self.skywalking_url:
            try:
                self._skywalking_client = SkyWalkingClient(oap_url=self.skywalking_url)
                logger.info(f"✓ SkyWalking 客户端初始化成功: {self.skywalking_url}")
            except Exception as e:
                logger.error(f"✗ SkyWalking 客户端初始化失败: {e}")
        return self._skywalking_client

    @property
    def grafana_client(self) -> Optional[GrafanaClient]:
        """获取 Grafana 客户端（延迟初始化）"""
        if self._grafana_client is None and self.grafana_url:
            try:
                # GrafanaClient 需要 username 和 password，不是 api_token
                from config.settings import GRAFANA_USERNAME, GRAFANA_PASSWORD
                self._grafana_client = GrafanaClient(
                    grafana_url=self.grafana_url,
                    username=GRAFANA_USERNAME,
                    password=GRAFANA_PASSWORD,
                )
                logger.info(f"✓ Grafana 客户端初始化成功: {self.grafana_url}")
            except Exception as e:
                logger.error(f"✗ Grafana 客户端初始化失败: {e}")
        return self._grafana_client

    def health_check(self) -> Dict[str, bool]:
        """
        健康检查

        Returns:
            {"skywalking": True/False, "grafana": True/False}
        """
        result = {}

        # 检查 SkyWalking
        if self.skywalking_url:
            try:
                if self.skywalking_client:
                    # 尝试获取服务列表
                    end_time = datetime.now()
                    start_time = end_time
                    services = self.skywalking_client.get_services(start_time, end_time)
                    result["skywalking"] = True
                    logger.info(f"✓ SkyWalking 健康检查通过")
                else:
                    result["skywalking"] = False
            except Exception as e:
                logger.warning(f"✗ SkyWalking 健康检查失败: {e}")
                result["skywalking"] = False
        else:
            result["skywalking"] = None  # 未配置

        # 检查 Grafana
        if self.grafana_url:
            try:
                if self.grafana_client:
                    # 尝试获取数据源列表
                    self.grafana_client.get_datasources()
                    result["grafana"] = True
                    logger.info(f"✓ Grafana 健康检查通过")
                else:
                    result["grafana"] = False
            except Exception as e:
                logger.warning(f"✗ Grafana 健康检查失败: {e}")
                result["grafana"] = False
        else:
            result["grafana"] = None  # 未配置

        return result

    def collect_skywalking_data(
        self,
        start_time: datetime,
        end_time: datetime,
        services: Optional[List[str]] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        采集 SkyWalking 监控数据

        Args:
            start_time: 开始时间
            end_time: 结束时间
            services: 服务名称列表（可选）
            config: 配置字典，包含 slow_sql 等配置（可选）

        Returns:
            监控数据字典
        """
        if not self.skywalking_client:
            logger.error("SkyWalking 客户端未初始化")
            return {}

        logger.info(f"📊 开始采集 SkyWalking 监控数据...")
        logger.info(f"   时间范围: {start_time} ~ {end_time}")

        try:
            # 如果传入了服务名称列表，需要先获取完整的服务信息（包含 id）
            service_list = None
            if services:
                # 获取所有服务
                all_services = self.skywalking_client.get_services(start_time, end_time)
                # 过滤出指定的服务
                service_list = [s for s in all_services if s.get("name") in services]
                logger.info(f"   过滤服务: {len(service_list)}/{len(all_services)}")

            # 使用 SkyWalkingClient 的综合采集方法
            monitoring_data = self.skywalking_client.collect_production_metrics(
                start_time=start_time,
                end_time=end_time,
                services=service_list,  # 传入字典列表或 None
                config=config,  # 传入配置
            )

            logger.info(f"✓ SkyWalking 数据采集完成")
            logger.info(f"   服务数量: {len(monitoring_data.get('services', []))}")
            logger.info(f"   慢请求数: {len(monitoring_data.get('traces', {}).get('slow', []))}")
            logger.info(f"   错误请求数: {len(monitoring_data.get('traces', {}).get('error', []))}")
            logger.info(f"   告警数量: {len(monitoring_data.get('alarms', {}).get('msgs', []))}")
            logger.info(f"   慢SQL数量: {len(monitoring_data.get('slow_sqls', []))}")

            return monitoring_data

        except Exception as e:
            logger.error(f"✗ SkyWalking 数据采集失败: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def collect_grafana_data(
        self,
        start_time: datetime,
        end_time: datetime,
        namespace: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        采集 Grafana 监控数据

        Args:
            start_time: 开始时间
            end_time: 结束时间
            namespace: Kubernetes 命名空间（可选）

        Returns:
            监控数据字典
        """
        if not self.grafana_client:
            logger.error("Grafana 客户端未初始化")
            return {}

        logger.info(f"📊 开始采集 Grafana 监控数据...")
        logger.info(f"   时间范围: {start_time} ~ {end_time}")
        if namespace:
            logger.info(f"   命名空间: {namespace}")

        try:
            # Grafana 数据采集（生产监控分析中为可选项）
            # 注意：GrafanaClient 使用 get_service_metrics 方法，不是 collect_metrics
            logger.warning("Grafana 数据采集功能暂未在生产监控分析中实现")
            logger.info("提示: 生产监控分析主要依赖 SkyWalking 数据，Grafana 为可选补充")

            # TODO: 实现 Grafana 数据采集
            # 需要遍历服务列表，调用 get_service_metrics 方法

            return {}

        except Exception as e:
            logger.error(f"✗ Grafana 数据采集失败: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def collect_all_data(
        self,
        start_time: datetime,
        end_time: datetime,
        services: Optional[List[str]] = None,
        namespace: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        采集所有监控数据（SkyWalking + Grafana）

        Args:
            start_time: 开始时间
            end_time: 结束时间
            services: 服务名称列表（可选）
            namespace: Kubernetes 命名空间（可选）
            config: 配置字典，包含 slow_sql 等配置（可选）

        Returns:
            {
                "skywalking": {...},
                "grafana": {...},
                "time_range": {"start": ..., "end": ...}
            }
        """
        result = {
            "time_range": {
                "start": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                "end": end_time.strftime("%Y-%m-%d %H:%M:%S"),
            }
        }

        # 采集 SkyWalking 数据
        if self.skywalking_url:
            result["skywalking"] = self.collect_skywalking_data(
                start_time=start_time,
                end_time=end_time,
                services=services,
                config=config,
            )
        else:
            logger.warning("⚠ SkyWalking 未配置，跳过数据采集")
            result["skywalking"] = {}

        # 采集 Grafana 数据
        if self.grafana_url:
            result["grafana"] = self.collect_grafana_data(
                start_time=start_time,
                end_time=end_time,
                namespace=namespace,
            )
        else:
            logger.warning("⚠ Grafana 未配置，跳过数据采集")
            result["grafana"] = {}

        return result
# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 17:03
# @Author  : xuhaoo
# @File    : grafana_client.py
# @Software: PyCharm
"""
Grafana 监控数据采集客户端

功能：
1. 连接 Grafana API
2. 查询指定 Dashboard 的监控数据
3. 在压测期间采集服务监控指标
"""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class GrafanaMetric:
    """Grafana 监控指标"""

    metric_name: str  # 指标名称（如 cpu_usage, memory_usage）
    service_name: str  # 服务名称
    timestamps: List[int]  # 时间戳列表（毫秒）
    values: List[float]  # 指标值列表
    unit: str = ""  # 单位（%, MB, ms 等）


class GrafanaClient:
    """Grafana API 客户端"""

    def __init__(
        self,
        grafana_url: str,
        username: str,
        password: str,
        verify_ssl: bool = False,
        service_namespaces: dict = None,
    ):
        """
        初始化 Grafana 客户端

        Args:
            grafana_url: Grafana 地址（如 http://192.0.2.1:3001）
            username: 用户名
            password: 密码
            verify_ssl: 是否验证 SSL 证书
            service_namespaces: 服务 namespace 映射（可选）
        """
        self.grafana_url = grafana_url.rstrip("/")
        self.verify_ssl = verify_ssl
        self.service_namespaces = service_namespaces or {}
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.headers.update(
            {
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

        # 禁用 SSL 警告
        if not verify_ssl:
            import urllib3

            urllib3.disable_warnings()

        logger.info(f"Grafana 客户端初始化: {grafana_url}")

        # 自动获取 Prometheus 数据源 ID
        self.prometheus_datasource_id = None

    def test_connection(self) -> bool:
        """测试 Grafana 连接"""
        try:
            url = f"{self.grafana_url}/api/health"
            response = self.session.get(url, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            logger.info("Grafana 连接测试成功")
            return True
        except Exception as e:
            logger.error(f"Grafana 连接测试失败: {e}")
            return False

    def get_datasources(self) -> List[Dict[str, Any]]:
        """
        获取所有数据源

        Returns:
            数据源列表
        """
        try:
            url = f"{self.grafana_url}/api/datasources"
            response = self.session.get(url, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            datasources = response.json()
            logger.info(f"找到 {len(datasources)} 个数据源")
            return datasources
        except Exception as e:
            logger.error(f"获取数据源失败: {e}")
            return []

    def get_prometheus_datasource_id(self) -> Optional[int]:
        """
        获取 Prometheus 数据源 ID

        Returns:
            Prometheus 数据源 ID，如果未找到返回 None
        """
        # 方法1: 尝试从数据源列表获取（需要权限）
        try:
            datasources = self.get_datasources()
            # 优先使用 Prometheus-k8s 数据源（包含 K8S Pod 监控数据）
            for ds in datasources:
                if ds.get("type") == "prometheus" and "k8s" in ds.get("name", "").lower():
                    ds_id = ds.get("id")
                    logger.info(f"找到 Prometheus K8S 数据源: {ds.get('name')} (ID: {ds_id})")
                    return ds_id
            # 如果没有 k8s 数据源，使用第一个 prometheus 数据源
            for ds in datasources:
                if ds.get("type") == "prometheus":
                    ds_id = ds.get("id")
                    logger.info(f"找到 Prometheus 数据源: {ds.get('name')} (ID: {ds_id})")
                    return ds_id
        except Exception as e:
            logger.warning(f"无法从数据源列表获取: {e}")

        # 方法2: 从 Dashboard 中提取数据源名称，然后通过名称获取 ID
        try:
            dashboards = self.search_dashboards("K8S")
            if dashboards:
                # 获取第一个 Dashboard 的详情
                dashboard_uid = dashboards[0].get("uid")
                dashboard = self.get_dashboard_by_uid(dashboard_uid)

                if dashboard:
                    # 从 Panel 中提取数据源
                    panels = dashboard.get("dashboard", {}).get("panels", [])
                    for panel in panels:
                        datasource = panel.get("datasource")
                        if datasource:
                            # 数据源可能是字符串（名称）或字典
                            if isinstance(datasource, str):
                                # 通过名称获取数据源 ID
                                ds_id = self._get_datasource_id_by_name(datasource)
                                if ds_id:
                                    logger.info(
                                        f"从 Dashboard 中找到 Prometheus 数据源: {datasource} (ID: {ds_id})"
                                    )
                                    return ds_id
                            elif isinstance(datasource, dict):
                                ds_uid = datasource.get("uid")
                                ds_type = datasource.get("type")
                                if ds_type == "prometheus":
                                    logger.info(
                                        f"从 Dashboard 中找到 Prometheus 数据源 UID: {ds_uid}"
                                    )
                                    # 尝试通过 UID 获取 ID
                                    ds_id = self._get_datasource_id_by_uid(ds_uid)
                                    if ds_id:
                                        return ds_id
        except Exception as e:
            logger.warning(f"无法从 Dashboard 提取数据源: {e}")

        # 方法3: 尝试常见的数据源 ID
        logger.info("尝试常见的数据源 ID...")
        for ds_id in [8, 9, 1, 2, 3, 4, 5]:  # 优先尝试 8 (Prometheus-k8s)
            if self._test_datasource_id(ds_id):
                logger.info(f"找到可用的 Prometheus 数据源 ID: {ds_id}")
                return ds_id

        logger.warning("未找到 Prometheus 数据源")
        return None

    def _get_datasource_id_by_name(self, name: str) -> Optional[int]:
        """通过名称获取数据源 ID"""
        try:
            url = f"{self.grafana_url}/api/datasources/name/{name}"
            response = self.session.get(url, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            data = response.json()
            return data.get("id")
        except Exception as e:
            logger.warning(f"无法通过名称获取数据源 ID: {e}")
            return None

    def _get_datasource_id_by_uid(self, uid: str) -> Optional[int]:
        """通过 UID 获取数据源 ID"""
        try:
            url = f"{self.grafana_url}/api/datasources/uid/{uid}"
            response = self.session.get(url, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            data = response.json()
            return data.get("id")
        except Exception as e:
            logger.warning(f"无法通过 UID 获取数据源 ID: {e}")
            return None

    def _test_datasource_id(self, ds_id: int) -> bool:
        """测试数据源 ID 是否可用"""
        try:
            url = f"{self.grafana_url}/api/datasources/proxy/{ds_id}/api/v1/label/__name__/values"
            response = self.session.get(url, verify=self.verify_ssl, timeout=5)
            return response.status_code == 200
        except:
            return False

    def get_dashboard_by_uid(self, uid: str) -> Optional[Dict[str, Any]]:
        """
        根据 UID 获取 Dashboard

        Args:
            uid: Dashboard UID

        Returns:
            Dashboard 详情
        """
        try:
            url = f"{self.grafana_url}/api/dashboards/uid/{uid}"
            response = self.session.get(url, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"获取 Dashboard 失败: {e}")
            return None

    def search_dashboards(self, query: str = "") -> List[Dict[str, Any]]:
        """
        搜索 Dashboard

        Args:
            query: 搜索关键词

        Returns:
            Dashboard 列表
        """
        try:
            url = f"{self.grafana_url}/api/search"
            params = {"query": query, "type": "dash-db"}
            response = self.session.get(url, params=params, verify=self.verify_ssl, timeout=10)
            response.raise_for_status()
            dashboards = response.json()
            logger.info(f"找到 {len(dashboards)} 个 Dashboard")
            return dashboards
        except Exception as e:
            logger.error(f"搜索 Dashboard 失败: {e}")
            return []

    def query_prometheus(
        self,
        query: str,
        start_time: datetime,
        end_time: datetime,
        step: str = "15s",
    ) -> List[Dict[str, Any]]:
        """
        查询 Prometheus 数据（通过 Grafana 代理）

        Args:
            query: PromQL 查询语句
            start_time: 开始时间
            end_time: 结束时间
            step: 采样间隔

        Returns:
            查询结果列表
        """
        try:
            # 自动获取 Prometheus 数据源 ID
            if self.prometheus_datasource_id is None:
                self.prometheus_datasource_id = self.get_prometheus_datasource_id()
                if self.prometheus_datasource_id is None:
                    logger.error("未找到 Prometheus 数据源")
                    return []

            # 使用 Grafana 的 Prometheus 数据源代理
            url = f"{self.grafana_url}/api/datasources/proxy/{self.prometheus_datasource_id}/api/v1/query_range"

            params = {
                "query": query,
                "start": int(start_time.timestamp()),
                "end": int(end_time.timestamp()),
                "step": step,
            }

            response = self.session.get(url, params=params, verify=self.verify_ssl, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "success":
                return data.get("data", {}).get("result", [])
            else:
                logger.warning(f"Prometheus 查询失败: {data}")
                return []

        except Exception as e:
            logger.error(f"查询 Prometheus 数据失败: {e}")
            return []

    def get_service_metrics(
        self,
        service_name: str,
        start_time: datetime,
        end_time: datetime,
        namespace: str = None,
    ) -> Dict[str, GrafanaMetric]:
        """
        获取服务的监控指标

        Args:
            service_name: 服务名称（如 agent-biz）
            start_time: 开始时间
            end_time: 结束时间
            namespace: K8S namespace（可选，如果不指定则自动查找）

        Returns:
            {metric_type: GrafanaMetric} 字典
        """
        metrics = {}

        # 如果没有指定 namespace，先查找 Pod 所在的 namespace
        if not namespace:
            namespace = self._find_pod_namespace(service_name, start_time, end_time)
            if not namespace:
                logger.warning(
                    f"未找到服务 {service_name} 的 Pod，无法采集监控数据。"
                    f"请检查：1) 服务名称是否正确 2) Pod 是否在运行 3) Grafana 连接是否正常"
                )
                return metrics

        logger.info(f"查询服务 {service_name} (namespace: {namespace}) 的监控数据")

        # 定义要查询的指标（K8S 容器指标 + JVM 指标）
        queries = {
            "cpu_usage": f'rate(container_cpu_usage_seconds_total{{namespace="{namespace}",pod=~".*{service_name}.*",container!=""}}[1m]) * 100',
            "memory_usage": f'container_memory_working_set_bytes{{namespace="{namespace}",pod=~".*{service_name}.*",container!=""}} / 1024 / 1024',
            "network_receive": f'rate(container_network_receive_bytes_total{{namespace="{namespace}",pod=~".*{service_name}.*"}}[1m]) / 1024',
            "network_transmit": f'rate(container_network_transmit_bytes_total{{namespace="{namespace}",pod=~".*{service_name}.*"}}[1m]) / 1024',
            # JVM 指标
            "jvm_heap_used": f'jvm_memory_bytes_used{{namespace="{namespace}",pod=~".*{service_name}.*",area="heap"}} / 1024 / 1024',
            "jvm_heap_max": f'jvm_memory_bytes_max{{namespace="{namespace}",pod=~".*{service_name}.*",area="heap"}} / 1024 / 1024',
            "jvm_gc_count": f'rate(jvm_gc_collection_seconds_count{{namespace="{namespace}",pod=~".*{service_name}.*"}}[1m]) * 60',
            "jvm_gc_duration": f'rate(jvm_gc_collection_seconds_sum{{namespace="{namespace}",pod=~".*{service_name}.*"}}[1m]) * 1000',
        }

        for metric_name, query in queries.items():
            try:
                results = self.query_prometheus(query, start_time, end_time)

                if results:
                    # 聚合所有 Pod 的数据（如果有多个副本）
                    all_timestamps = []
                    all_values = []

                    for result in results:
                        values_data = result.get("values", [])
                        if values_data:
                            for timestamp, value in values_data:
                                all_timestamps.append(int(timestamp * 1000))
                                all_values.append(float(value))

                    if all_timestamps:
                        # 按时间戳排序
                        sorted_data = sorted(zip(all_timestamps, all_values))
                        timestamps, values = zip(*sorted_data)

                        metrics[metric_name] = GrafanaMetric(
                            metric_name=metric_name,
                            service_name=service_name,
                            timestamps=list(timestamps),
                            values=list(values),
                            unit=self._get_unit(metric_name),
                        )
                        logger.info(
                            f"采集到 {service_name} 的 {metric_name} 指标: {len(values)} 个数据点"
                        )
                    else:
                        logger.warning(
                            f"{service_name} 的 {metric_name} 查询返回了结果但没有有效数据点"
                        )
                else:
                    logger.warning(
                        f"{service_name} 的 {metric_name} 查询未返回任何结果"
                    )
            except Exception as e:
                logger.warning(f"采集 {service_name} 的 {metric_name} 失败: {e}")

        # 汇总日志
        if metrics:
            logger.info(
                f"服务 {service_name} 采集完成: {len(metrics)} 个指标 "
                f"({', '.join(metrics.keys())})"
            )
        else:
            logger.warning(
                f"服务 {service_name} 未采集到任何指标数据，可能原因："
                f"1) Pod 不存在或已停止 2) Prometheus 查询失败 3) 时间范围内无数据"
            )

        return metrics

    def _find_pod_namespace(
        self, service_name: str, start_time: datetime, end_time: datetime
    ) -> Optional[str]:
        """
        查找 Pod 所在的 namespace（尝试多种方式）

        Args:
            service_name: 服务名称
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            namespace 名称，如果未找到返回 None
        """
        # 方式0: 优先使用配置的 namespace
        if service_name in self.service_namespaces:
            namespace = self.service_namespaces[service_name]
            logger.info(f"使用配置的 namespace: {service_name} -> {namespace}")
            return namespace

        # 方式1: 通过 kube_pod_info 查找
        try:
            query = f'kube_pod_info{{pod=~".*{service_name}.*"}}'
            results = self.query_prometheus(query, start_time, end_time, step="5m")

            if results:
                namespace = results[0].get("metric", {}).get("namespace")
                if namespace:
                    logger.info(f"找到服务 {service_name} 在 namespace: {namespace}")
                    return namespace
        except Exception as e:
            logger.debug(f"方式1查找 namespace 失败: {e}")

        # 方式2: 通过 container_cpu_usage 查找
        try:
            query = f'container_cpu_usage_seconds_total{{pod=~".*{service_name}.*",container!=""}}'
            results = self.query_prometheus(query, start_time, end_time, step="5m")

            if results:
                namespace = results[0].get("metric", {}).get("namespace")
                if namespace:
                    logger.info(f"找到服务 {service_name} 在 namespace: {namespace} (通过CPU指标)")
                    return namespace
        except Exception as e:
            logger.debug(f"方式2查找 namespace 失败: {e}")

        # 方式3: 尝试常见的 namespace
        common_namespaces = ["default", "production", "prod", "staging", "test", "dev"]
        for ns in common_namespaces:
            try:
                query = f'container_cpu_usage_seconds_total{{namespace="{ns}",pod=~".*{service_name}.*",container!=""}}'
                results = self.query_prometheus(query, start_time, end_time, step="5m")
                if results:
                    logger.info(f"找到服务 {service_name} 在 namespace: {ns} (通过常见namespace)")
                    return ns
            except Exception:
                continue

        logger.warning(f"所有方式均未找到服务 {service_name} 的 namespace")
        return None

    def discover_services(
        self, start_time: datetime, end_time: datetime, namespace: str = None
    ) -> List[str]:
        """
        自动发现服务列表

        Args:
            start_time: 开始时间
            end_time: 结束时间
            namespace: K8S namespace（可选）

        Returns:
            服务名称列表
        """
        try:
            # 查询所有 Pod
            if namespace:
                query = f'kube_pod_info{{namespace="{namespace}"}}'
            else:
                query = "kube_pod_info"

            results = self.query_prometheus(query, start_time, end_time, step="5m")

            services = set()
            for result in results:
                pod_name = result.get("metric", {}).get("pod", "")
                if pod_name:
                    # 提取服务名称（去掉 Pod 后缀，如 agent-biz-7d8f9c5b4d-x7k2m -> agent-biz）
                    # 通常格式为: service-name-hash-random
                    parts = pod_name.rsplit("-", 2)
                    if len(parts) >= 3:
                        service_name = parts[0]
                        services.add(service_name)

            service_list = sorted(list(services))
            logger.info(f"发现 {len(service_list)} 个服务: {service_list}")
            return service_list

        except Exception as e:
            logger.error(f"自动发现服务失败: {e}")
            return []

    @staticmethod
    def _get_unit(metric_name: str) -> str:
        """获取指标单位"""
        units = {
            "cpu_usage": "%",
            "memory_usage": "MB",
            "network_receive": "KB/s",
            "network_transmit": "KB/s",
            "jvm_heap_used": "MB",
            "jvm_heap_max": "MB",
            "jvm_gc_count": "times/min",
            "jvm_gc_duration": "ms/s",
        }
        return units.get(metric_name, "")

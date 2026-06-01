# -*- coding: utf-8 -*-
# @Time    : 2026/05/15
# @Author  : xuhaoo
# @File    : skywalking_client.py
# @Software: PyCharm

"""
SkyWalking 客户端
用于从 SkyWalking OAP 获取 APM 监控数据
"""

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests


class SkyWalkingClient:
    """SkyWalking GraphQL 客户端"""

    def __init__(self, oap_url: str, timeout: int = 30):
        """
        初始化 SkyWalking 客户端

        Args:
            oap_url: SkyWalking OAP 地址（如 http://192.0.2.2:9080 或 https://skywalking.example.com/graphql）
            timeout: 请求超时时间（秒）
        """
        from utils.logger import get_logger

        self.logger = get_logger(__name__)
        self.oap_url = oap_url.rstrip("/")
        self.timeout = timeout

        # 如果 URL 已经包含 /graphql 路径，直接使用
        if self.oap_url.endswith("/graphql"):
            self.graphql_url = self.oap_url
        else:
            # 否则添加 /graphql 路径
            self.graphql_url = f"{self.oap_url}/graphql"

        self.logger.info(f"初始化 SkyWalking 客户端: {self.graphql_url}")

    def _execute_query(self, query: str, variables: Optional[Dict] = None) -> Dict[str, Any]:
        """
        执行 GraphQL 查询

        Args:
            query: GraphQL 查询语句
            variables: 查询变量

        Returns:
            查询结果

        Raises:
            Exception: 查询失败时抛出异常
        """
        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        try:
            self.logger.debug(f"执行 GraphQL 查询: {self.graphql_url}")
            self.logger.debug(f"查询语句: {query[:200]}...")  # 只显示前200个字符

            response = requests.post(
                self.graphql_url,
                json=payload,
                timeout=self.timeout,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()

            result = response.json()

            if "errors" in result:
                error_msg = "; ".join([e.get("message", str(e)) for e in result["errors"]])
                self.logger.error(f"GraphQL 查询错误: {error_msg}")
                raise Exception(f"GraphQL query error: {error_msg}")

            return result.get("data", {})

        except requests.exceptions.Timeout:
            self.logger.error(f"SkyWalking 查询超时 (超过 {self.timeout}s)")
            self.logger.error(f"请求地址: {self.graphql_url}")
            raise Exception(f"SkyWalking query timeout after {self.timeout}s")
        except requests.exceptions.ConnectionError as e:
            self.logger.error(f"无法连接到 SkyWalking OAP: {self.graphql_url}")
            self.logger.error(f"错误详情: {e}")
            raise Exception(f"Cannot connect to SkyWalking OAP: {e}")
        except requests.exceptions.RequestException as e:
            self.logger.error(f"SkyWalking 查询失败: {e}")
            self.logger.error(f"请求地址: {self.graphql_url}")
            raise Exception(f"SkyWalking query failed: {e}")
        except json.JSONDecodeError as e:
            self.logger.error(f"无法解析 SkyWalking 响应: {e}")
            raise Exception(f"Failed to parse SkyWalking response: {e}")

    def _format_duration(
        self, start_time: datetime, end_time: datetime, step: str = "MINUTE"
    ) -> Dict:
        """
        格式化时间范围

        Args:
            start_time: 开始时间
            end_time: 结束时间
            step: 时间步长（SECOND/MINUTE/HOUR/DAY）

        Returns:
            SkyWalking duration 格式
        """
        return {
            "start": start_time.strftime("%Y-%m-%d %H%M"),
            "end": end_time.strftime("%Y-%m-%d %H%M"),
            "step": step,
        }

    def get_services(self, start_time: datetime, end_time: datetime) -> List[Dict[str, str]]:
        """
        获取服务列表

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            服务列表 [{"id": "xxx", "name": "service-name"}, ...]
        """
        # 使用正确的 API: getAllServices
        query = """
        query getAllServices($duration: Duration!) {
            getAllServices(duration: $duration) {
                key: id
                label: name
            }
        }
        """

        variables = {"duration": self._format_duration(start_time, end_time)}

        try:
            result = self._execute_query(query, variables)
            services = result.get("getAllServices", [])
            # 转换字段名 key->id, label->name
            return [{"id": svc["key"], "name": svc["label"]} for svc in services]
        except Exception as e:
            print(f"获取服务列表失败: {e}")
            return []

    def get_service_endpoints(
        self, service_id: str, start_time: datetime, end_time: datetime
    ) -> List[Dict[str, str]]:
        """
        获取服务的端点列表

        Args:
            service_id: 服务 ID
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            端点列表 [{"id": "xxx", "name": "/api/user/list"}, ...]
        """
        query = """
        query searchEndpoint($serviceId: ID!, $keyword: String!, $limit: Int!) {
            searchEndpoint(serviceId: $serviceId, keyword: $keyword, limit: $limit) {
                key: id
                label: name
            }
        }
        """

        variables = {
            "serviceId": service_id,
            "keyword": "",  # 空字符串表示获取所有端点
            "limit": 1000,
        }

        result = self._execute_query(query, variables)
        endpoints = result.get("searchEndpoint", [])
        # 转换字段名 key->id, label->name
        return [{"id": ep["key"], "name": ep["label"]} for ep in endpoints]

    def get_endpoint_metrics(
        self, endpoint_id: str, start_time: datetime, end_time: datetime
    ) -> Dict[str, Any]:
        """
        获取端点性能指标

        Args:
            endpoint_id: 端点 ID
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            端点指标数据
            {
                "cpm": [{"value": 100}, ...],  # 每分钟调用次数
                "response_time": [{"value": 125}, ...],  # 平均响应时间（毫秒）
                "sla": [{"value": 99.8}, ...],  # 成功率（百分比）
                "p99": [{"value": 500}, ...],  # P99 响应时间
                "p95": [{"value": 300}, ...],  # P95 响应时间
                "p90": [{"value": 200}, ...],  # P90 响应时间
                "p75": [{"value": 150}, ...],  # P75 响应时间
                "p50": [{"value": 100}, ...]   # P50 响应时间（中位数）
            }
        """
        query = """
        query getEndpointMetrics($endpointId: ID!, $duration: Duration!) {
            cpm: readMetricsValues(
                condition: {name: "endpoint_cpm", entity: {scope: Endpoint, serviceName: "", normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            responseTime: readMetricsValues(
                condition: {name: "endpoint_resp_time", entity: {scope: Endpoint, serviceName: "", normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            sla: readMetricsValues(
                condition: {name: "endpoint_sla", entity: {scope: Endpoint, serviceName: "", normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            p99: readMetricsValues(
                condition: {name: "endpoint_percentile", entity: {scope: Endpoint, serviceName: "", normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
        }
        """

        variables = {
            "endpointId": endpoint_id,
            "duration": self._format_duration(start_time, end_time),
        }

        result = self._execute_query(query, variables)

        # 解析结果
        metrics = {}
        for key in ["cpm", "responseTime", "sla", "p99"]:
            data = result.get(key, {})
            if data and "values" in data:
                values = data["values"].get("values", [])
                metrics[key] = [{"value": v.get("value", 0)} for v in values]
            else:
                metrics[key] = []

        return metrics

    def get_slow_endpoints(
        self, service_id: str, start_time: datetime, end_time: datetime, top_n: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取慢端点 Top N

        Args:
            service_id: 服务 ID
            start_time: 开始时间
            end_time: 结束时间
            top_n: 返回前 N 个

        Returns:
            慢端点列表
            [
                {
                    "name": "/api/user/list",
                    "value": 1250,  # 平均响应时间（毫秒）
                    "id": "xxx"
                },
                ...
            ]
        """
        query = """
        query getEndpointTopN($serviceId: ID!, $duration: Duration!, $topN: Int!, $order: Order!) {
            getEndpointTopN(
                serviceId: $serviceId
                duration: $duration
                name: "endpoint_resp_time"
                topN: $topN
                order: $order
            ) {
                name
                value
                id
            }
        }
        """

        variables = {
            "serviceId": service_id,
            "duration": self._format_duration(start_time, end_time),
            "topN": top_n,
            "order": "DES",  # 降序
        }

        result = self._execute_query(query, variables)
        return result.get("getEndpointTopN", [])

    def get_database_slow_statements(
        self, service_id: str, start_time: datetime, end_time: datetime, top_n: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取数据库慢查询 Top N

        Args:
            service_id: 服务 ID
            start_time: 开始时间
            end_time: 结束时间
            top_n: 返回前 N 个

        Returns:
            慢查询列表
            [
                {
                    "statement": "SELECT * FROM users WHERE ...",
                    "latency": 1500,  # 平均延迟（毫秒）
                    "count": 100  # 执行次数
                },
                ...
            ]
        """
        query = """
        query queryData($condition: TopNCondition!, $duration: Duration!) {
            readSampledRecords(condition: $condition, duration: $duration) {
                name
                value
                refId
            }
        }
        """

        duration = self._format_duration(start_time, end_time)

        variables = {
            "condition": {
                "name": "top_n_database_statement",
                "parentService": service_id,
                "normal": False,
                "scope": "Service",
                "topN": top_n,
                "order": "DES",
            },
            "duration": duration,
        }

        try:
            result = self._execute_query(query, variables)
            records = result.get("readSampledRecords", [])

            self.logger.debug(f"    API returned {len(records)} records")

            # 转换为统一格式
            statements = []
            for record in records:
                statements.append({
                    "statement": record.get("name", ""),
                    "latency": record.get("value", 0),
                    "refId": record.get("refId", ""),
                })

            return statements
        except Exception as e:
            # 如果查询失败（可能是版本不支持），返回空列表
            self.logger.warning(f"Failed to get database slow statements for service {service_id}: {e}")
            return []

    def get_service_topology(
        self, service_ids: List[str], start_time: datetime, end_time: datetime
    ) -> Dict[str, Any]:
        """
        获取服务拓扑图

        Args:
            service_ids: 服务 ID 列表
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            拓扑数据
            {
                "nodes": [{"id": "xxx", "name": "service-name", "type": "xxx"}, ...],
                "calls": [{"source": "xxx", "target": "yyy", "callType": "http"}, ...]
            }
        """
        query = """
        query getServicesTopology($duration: Duration!, $serviceIds: [ID!]!) {
            topology: getServicesTopology(duration: $duration, serviceIds: $serviceIds) {
                nodes {
                    id
                    name
                    type
                    isReal
                }
                calls {
                    source
                    target
                    id
                    detectPoints
                }
            }
        }
        """

        variables = {
            "duration": self._format_duration(start_time, end_time),
            "serviceIds": service_ids,
        }

        result = self._execute_query(query, variables)
        return result.get("topology", {"nodes": [], "calls": []})

    def get_service_instances(
        self, service_id: str, start_time: datetime, end_time: datetime
    ) -> List[Dict[str, str]]:
        """
        获取服务实例列表

        Args:
            service_id: 服务 ID
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            实例列表 [{"id": "xxx", "name": "instance-name"}, ...]
        """
        query = """
        query getServiceInstances($serviceId: ID!, $duration: Duration!) {
            getServiceInstances(serviceId: $serviceId, duration: $duration) {
                id
                name
                attributes {
                    name
                    value
                }
            }
        }
        """

        variables = {
            "serviceId": service_id,
            "duration": self._format_duration(start_time, end_time),
        }

        result = self._execute_query(query, variables)
        return result.get("getServiceInstances", [])

    def get_service_metrics(
        self, service_name: str, start_time: datetime, end_time: datetime
    ) -> Dict[str, Any]:
        """
        获取服务级别性能指标

        Args:
            service_name: 服务名称
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            服务指标数据
            {
                "cpm": [{"value": 100, "timestamp": "..."}, ...],  # 每分钟调用次数
                "response_time": [{"value": 125, "timestamp": "..."}, ...],  # 平均响应时间（毫秒）
                "sla": [{"value": 99.8, "timestamp": "..."}, ...],  # 成功率（百分比）
                "p99": [{"value": 500, "timestamp": "..."}, ...],  # P99 响应时间
                "p95": [{"value": 300, "timestamp": "..."}, ...],  # P95 响应时间
                "p90": [{"value": 200, "timestamp": "..."}, ...],  # P90 响应时间
                "p75": [{"value": 150, "timestamp": "..."}, ...],  # P75 响应时间
                "p50": [{"value": 100, "timestamp": "..."}, ...]   # P50 响应时间（中位数）
            }
        """
        # 先获取服务 ID
        services = self.get_services(start_time, end_time)
        service_id = None
        for svc in services:
            if svc["name"] == service_name:
                service_id = svc["id"]
                break

        if not service_id:
            print(f"Warning: Service {service_name} not found")
            return {}

        query = """
        query getServiceMetrics($serviceId: ID!, $duration: Duration!) {
            cpm: readMetricsValues(
                condition: {name: "service_cpm", entity: {scope: Service, serviceId: $serviceId, normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            responseTime: readMetricsValues(
                condition: {name: "service_resp_time", entity: {scope: Service, serviceId: $serviceId, normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            sla: readMetricsValues(
                condition: {name: "service_sla", entity: {scope: Service, serviceId: $serviceId, normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
            p99: readMetricsValues(
                condition: {name: "service_percentile", entity: {scope: Service, serviceId: $serviceId, normal: true}}
                duration: $duration
            ) {
                label
                values {
                    values {
                        id
                        value
                    }
                }
            }
        }
        """

        variables = {
            "serviceId": service_id,
            "duration": self._format_duration(start_time, end_time),
        }

        try:
            result = self._execute_query(query, variables)

            # 解析结果
            metrics = {}
            for key in ["cpm", "responseTime", "sla", "p99"]:
                data = result.get(key, {})
                if data and "values" in data:
                    values = data["values"].get("values", [])
                    metrics[key] = [
                        {"value": v.get("value", 0), "id": v.get("id", "")} for v in values
                    ]
                else:
                    metrics[key] = []

            return metrics
        except Exception as e:
            print(f"Error getting service metrics for {service_name}: {e}")
            return {}

    def query_basic_traces(
        self,
        start_time: datetime,
        end_time: datetime,
        service_id: Optional[str] = None,
        service_name: Optional[str] = None,
        endpoint_name: Optional[str] = None,
        trace_state: str = "ALL",
        query_order: str = "BY_DURATION",
        min_duration: Optional[int] = None,
        max_duration: Optional[int] = None,
        page_num: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """
        查询调用链列表（不包含详细 Span）

        Args:
            start_time: 开始时间
            end_time: 结束时间
            service_id: 服务 ID（可选）
            service_name: 服务名称（可选，如果提供则自动查找 service_id）
            endpoint_name: 端点名称（可选）
            trace_state: 调用链状态 - ALL/SUCCESS/ERROR
            query_order: 排序方式 - BY_DURATION/BY_START_TIME
            min_duration: 最小耗时（毫秒）
            max_duration: 最大耗时（毫秒）
            page_num: 页码
            page_size: 每页数量

        Returns:
            {
                "traces": [
                    {
                        "key": "segment_id",
                        "endpointNames": ["/api/user/list"],
                        "duration": 1500,
                        "start": "1234567890000",
                        "isError": false,
                        "traceIds": ["trace_id_1"]
                    },
                    ...
                ],
                "total": 100
            }
        """
        # 如果提供了 service_name，先查找 service_id
        if service_name and not service_id:
            services = self.get_services(start_time, end_time, keyword=service_name)
            if services:
                service_id = services[0].get("id")
            else:
                return {"traces": [], "total": 0}

        query = """
        query queryBasicTraces($condition: TraceQueryCondition!) {
            queryBasicTraces(condition: $condition) {
                traces {
                    key: segmentId
                    endpointNames
                    duration
                    start
                    isError
                    traceIds
                }
                total
            }
        }
        """

        condition = {
            "queryDuration": self._format_duration(start_time, end_time),
            "traceState": trace_state,
            "queryOrder": query_order,
            "paging": {"pageNum": page_num, "pageSize": page_size},
        }

        if service_id:
            condition["serviceId"] = service_id
        if endpoint_name:
            condition["endpointName"] = endpoint_name
        if min_duration is not None:
            condition["minTraceDuration"] = min_duration
        if max_duration is not None:
            condition["maxTraceDuration"] = max_duration

        variables = {"condition": condition}

        try:
            result = self._execute_query(query, variables)
            return result.get("queryBasicTraces", {"traces": [], "total": 0})
        except Exception as e:
            print(f"Error querying basic traces: {e}")
            return {"traces": [], "total": 0}

    def get_trace_details(self, trace_id: str) -> Dict[str, Any]:
        """
        获取调用链详细信息

        Args:
            trace_id: Trace ID

        Returns:
            调用链详情
            {
                "spans": [
                    {
                        "traceId": "xxx",
                        "segmentId": "xxx",
                        "spanId": 0,
                        "parentSpanId": -1,
                        "serviceCode": "service-name",
                        "startTime": 1234567890,
                        "endTime": 1234567900,
                        "endpointName": "/api/user/list",
                        "type": "Entry",
                        "peer": "",
                        "component": "SpringMVC",
                        "isError": false,
                        "layer": "Http",
                        "tags": [{"key": "http.method", "value": "GET"}],
                        "logs": []
                    },
                    ...
                ]
            }
        """
        query = """
        query queryTrace($traceId: ID!) {
            trace: queryTrace(traceId: $traceId) {
                spans {
                    traceId
                    segmentId
                    spanId
                    parentSpanId
                    refs {
                        traceId
                        parentSegmentId
                        parentSpanId
                        type
                    }
                    serviceCode
                    startTime
                    endTime
                    endpointName
                    type
                    peer
                    component
                    isError
                    layer
                    tags {
                        key
                        value
                    }
                    logs {
                        time
                        data {
                            key
                            value
                        }
                    }
                }
            }
        }
        """

        variables = {"traceId": trace_id}

        try:
            result = self._execute_query(query, variables)
            return result.get("trace", {})
        except Exception as e:
            print(f"Error getting trace details for {trace_id}: {e}")
            return {}

    def get_all_services(self) -> List[Dict[str, str]]:
        """
        获取所有服务列表（不需要时间范围）

        Returns:
            服务列表 [{"id": "xxx", "name": "service-name"}, ...]
        """
        # 使用最近1小时作为默认时间范围
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=1)
        self.logger.info(f"正在获取服务列表 (时间范围: 最近1小时)")
        services = self.get_services(start_time, end_time)
        self.logger.info(f"获取到 {len(services)} 个服务")
        return services

    def collect_test_metrics(
        self, service_names: List[str], start_time: datetime, end_time: datetime, top_n: int = 10
    ) -> Dict[str, Any]:
        """
        采集测试期间的所有监控指标（便捷方法）

        Args:
            service_names: 服务名称列表
            start_time: 测试开始时间
            end_time: 测试结束时间
            top_n: Top N 数量

        Returns:
            完整的监控数据
            {
                "time_range": {"start": "...", "end": "..."},
                "services": {"list": [...]},
                "endpoints": {...},
                "slow_endpoints": {...},
                "slow_statements": {...},
                "topology": {...},
                "jvm_metrics": {...},
                "alarms": {"msgs": [...]},
                "traces": {"slow": [...], "error": [...], "total": 0},
                "databases": [...]
            }
        """
        print(f"Collecting SkyWalking metrics from {start_time} to {end_time}")

        result = {
            "time_range": {
                "start": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                "end": end_time.strftime("%Y-%m-%d %H:%M:%S"),
            },
            "services": {"list": []},
            "endpoints": {},
            "slow_endpoints": {},
            "slow_statements": {},
            "topology": {},
            "jvm_metrics": {},
            "alarms": {},
            "traces": {},
            "databases": [],
        }

        try:
            # 1. 获取所有服务
            all_services = self.get_services(start_time, end_time)
            print(f"Found {len(all_services)} services in SkyWalking")

            # 2. 过滤目标服务
            target_services = []
            if service_names:
                target_services = [
                    svc
                    for svc in all_services
                    if any(name.lower() in svc["name"].lower() for name in service_names)
                ]
            else:
                target_services = all_services

            result["services"]["list"] = [svc["name"] for svc in target_services]
            print(f"Monitoring {len(target_services)} target services")

            # 3. 对每个服务采集数据
            for service in target_services:
                service_id = service["id"]
                service_name = service["name"]

                print(f"Collecting metrics for service: {service_name}")

                # 3.1 获取端点列表
                endpoints = self.get_service_endpoints(service_id, start_time, end_time)
                result["endpoints"][service_name] = endpoints
                print(f"  - Found {len(endpoints)} endpoints")

                # 3.2 获取慢端点
                slow_endpoints = self.get_slow_endpoints(service_id, start_time, end_time, top_n)
                result["slow_endpoints"][service_name] = slow_endpoints
                print(f"  - Found {len(slow_endpoints)} slow endpoints")

                # 3.3 获取数据库慢查询
                slow_statements = self.get_database_slow_statements(
                    service_id, start_time, end_time, top_n
                )
                result["slow_statements"][service_name] = slow_statements
                print(f"  - Found {len(slow_statements)} slow SQL statements")

                # 3.4 获取服务实例
                try:
                    instances = self.get_service_instances(service_id, start_time, end_time)
                    print(f"  - Found {len(instances)} instances")

                    # 3.5 获取 JVM 监控数据
                    if instances:
                        result["jvm_metrics"][service_name] = {}
                        for instance in instances[:1]:  # 只采集第一个实例的 JVM 数据
                            instance_name = instance.get("name", "")
                            if instance_name:
                                try:
                                    jvm_data = self.get_service_instance_jvm_metrics(
                                        service_name, instance_name, start_time, end_time
                                    )
                                    if jvm_data:
                                        result["jvm_metrics"][service_name] = jvm_data
                                        print(
                                            f"  - Collected JVM metrics for instance: {instance_name}"
                                        )
                                        break
                                except Exception as e:
                                    print(f"  - Failed to collect JVM metrics: {e}")
                except Exception as e:
                    print(f"  - Failed to get instances: {e}")

            # 4. 获取服务拓扑
            if target_services:
                service_ids = [svc["id"] for svc in target_services]
                topology = self.get_service_topology(service_ids, start_time, end_time)
                result["topology"] = topology
                print(
                    f"Service topology: {len(topology.get('nodes', []))} nodes, {len(topology.get('calls', []))} calls"
                )

            # 5. 获取告警信息
            try:
                alarms = self.get_alarms(start_time, end_time)
                result["alarms"] = alarms
                alarm_count = len(alarms.get("msgs", []))
                print(f"Found {alarm_count} alarms")
            except Exception as e:
                print(f"Failed to get alarms: {e}")

            # 6. 获取调用链（慢请求和错误请求）
            try:
                # 6.1 查询慢请求
                slow_traces = self.query_basic_traces(
                    start_time=start_time,
                    end_time=end_time,
                    min_duration=1000,  # 慢请求阈值 1 秒
                    page_size=top_n,
                )
                result["traces"]["slow"] = slow_traces.get("traces", [])
                result["traces"]["total"] = slow_traces.get("total", 0)
                print(f"Found {len(result['traces']['slow'])} slow traces")

                # 6.2 查询错误请求
                error_traces = self.query_basic_traces(
                    start_time=start_time, end_time=end_time, trace_state="ERROR", page_size=top_n
                )
                result["traces"]["error"] = error_traces.get("traces", [])
                print(f"Found {len(result['traces']['error'])} error traces")
            except Exception as e:
                print(f"Failed to get traces: {e}")

            # 7. 获取数据库列表
            try:
                databases = self.get_all_databases(start_time, end_time)
                result["databases"] = databases
                print(f"Found {len(databases)} databases")
            except Exception as e:
                print(f"Failed to get databases: {e}")

        except Exception as e:
            print(f"Error collecting SkyWalking metrics: {e}")
            raise

        return result

    def collect_production_metrics(
        self,
        start_time: datetime,
        end_time: datetime,
        services: List[Dict[str, str]] = None,
        top_n: int = 20,
        config: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """
        采集生产环境的监控指标（用于生产监控分析）

        Args:
            start_time: 开始时间
            end_time: 结束时间
            services: 服务列表（包含 id 和 name），如果为 None 则获取所有服务
            top_n: Top N 数量
            config: 配置字典，包含 slow_sql 等配置

        Returns:
            完整的监控数据
            {
                "time_range": {"start": "...", "end": "..."},
                "services": [{"id": "...", "name": "..."}],
                "jvm_metrics": {service_name: {...}},
                "alarms": [{"message": "...", "startTime": "..."}],
                "traces": [{"traceId": "...", "duration": 123, ...}],
                "databases": [{"name": "...", "type": "..."}],
                "topology": {"nodes": [...], "calls": [...]}
            }
        """
        self.logger.info(f"开始采集生产监控指标")
        self.logger.info(
            f"  时间范围: {start_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}"
        )
        self.logger.info(f"  SkyWalking OAP: {self.graphql_url}")

        result = {
            "time_range": {
                "start": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                "end": end_time.strftime("%Y-%m-%d %H:%M:%S"),
            },
            "services": [],
            "jvm_metrics": {},
            "alarms": {"msgs": []},  # 保持与 collect_test_metrics 相同的结构
            "traces": {"slow": [], "error": [], "total": 0},
            "databases": [],
            "topology": {},
        }

        try:
            # 1. 获取服务列表
            if services is None:
                self.logger.info("  正在获取所有服务...")
                services = self.get_services(start_time, end_time)

            result["services"] = services
            self.logger.info(f"  将分析 {len(services)} 个服务")

            # 2. 对每个服务采集 JVM 监控数据
            for service in services:
                service_id = service["id"]
                service_name = service["name"]

                print(f"Collecting metrics for service: {service_name}")

                try:
                    # 获取服务实例
                    instances = self.get_service_instances(service_id, start_time, end_time)
                    print(f"  - Found {len(instances)} instances")

                    # 获取 JVM 监控数据（只采集第一个实例）
                    if instances:
                        for instance in instances[:1]:
                            instance_name = instance.get("name", "")
                            if instance_name:
                                try:
                                    jvm_data = self.get_service_instance_jvm_metrics(
                                        service_name, instance_name, start_time, end_time
                                    )
                                    if jvm_data:
                                        result["jvm_metrics"][service_name] = jvm_data
                                        print(
                                            f"  - Collected JVM metrics for instance: {instance_name}"
                                        )
                                        break
                                except Exception as e:
                                    print(f"  - Failed to collect JVM metrics: {e}")
                except Exception as e:
                    print(f"  - Failed to get instances: {e}")

            # 3. 获取告警信息
            try:
                alarms_data = self.get_alarms(start_time, end_time)
                # 保持与 collect_test_metrics 相同的结构
                result["alarms"] = alarms_data  # 保留完整的 {"msgs": [...]} 结构
                alarm_count = len(alarms_data.get("msgs", []))
                print(f"Found {alarm_count} alarms")
            except Exception as e:
                print(f"Failed to get alarms: {e}")

            # 4. 获取调用链（慢请求和错误请求）
            # 为每个服务单独查询，以便添加服务名称信息
            try:
                all_slow_traces = []
                all_error_traces = []
                total_count = 0

                for service in services:
                    service_id = service["id"]
                    service_name = service["name"]

                    # 4.1 查询该服务的慢请求（超过 1 秒）
                    slow_traces = self.query_basic_traces(
                        start_time=start_time,
                        end_time=end_time,
                        service_id=service_id,
                        min_duration=1000,
                        page_size=top_n,
                    )
                    slow_list = slow_traces.get("traces", [])
                    # 为每个 trace 添加服务名称
                    for trace in slow_list:
                        trace["service_name"] = service_name
                    all_slow_traces.extend(slow_list)

                    # 4.2 查询该服务的错误请求
                    error_traces = self.query_basic_traces(
                        start_time=start_time,
                        end_time=end_time,
                        service_id=service_id,
                        trace_state="ERROR",
                        page_size=top_n,
                    )
                    error_list = error_traces.get("traces", [])
                    # 为每个 trace 添加服务名称
                    for trace in error_list:
                        trace["service_name"] = service_name
                    all_error_traces.extend(error_list)

                    total_count += slow_traces.get("total", 0)

                print(f"Found {len(all_slow_traces)} slow traces")
                print(f"Found {len(all_error_traces)} error traces")

                # 使用与 collect_test_metrics 相同的结构
                result["traces"] = {
                    "slow": all_slow_traces,
                    "error": all_error_traces,
                    "total": total_count,
                }
            except Exception as e:
                print(f"Failed to get traces: {e}")

            # 5. 获取慢SQL（按数据库查询）
            slow_sqls = []
            if config is None:
                config = {}

            from config.settings import SLOW_SQL_CONFIG
            slow_sql_config = config.get("slow_sql", SLOW_SQL_CONFIG)
            self.logger.info(f"Slow SQL config: enabled={slow_sql_config.get('enabled', True)}, top_n={slow_sql_config.get('top_n', 10)}")

            if slow_sql_config.get("enabled", True):
                top_n_sql = slow_sql_config.get("top_n", 10)

                # 获取数据库列表
                try:
                    databases = self.get_all_databases(start_time, end_time)
                    result["databases"] = databases
                    self.logger.info(f"Found {len(databases)} databases")

                    # 按数据库查询慢SQL
                    self.logger.info(f"Querying slow SQL for {len(databases)} databases...")

                    for db in databases:
                        db_name = db["name"]

                        try:
                            self.logger.debug(f"  - Querying slow SQL for database: {db_name}")
                            statements = self.get_database_slow_statements(
                                service_id=db_name,  # 使用数据库名称而非ID
                                start_time=start_time,
                                end_time=end_time,
                                top_n=top_n_sql
                            )
                            self.logger.debug(f"    Found {len(statements)} slow SQL statements")
                            # 为每个慢SQL添加数据库名称
                            for stmt in statements:
                                stmt["database"] = db_name
                                # 转换latency为int
                                stmt["latency"] = int(stmt.get("latency", 0))
                                slow_sqls.append(stmt)
                        except Exception as e:
                            self.logger.warning(f"  - Failed to get slow SQL for {db_name}: {e}")

                    result["slow_sqls"] = slow_sqls
                    self.logger.info(f"✓ Total slow SQL statements collected: {len(slow_sqls)}")

                except Exception as e:
                    self.logger.error(f"Failed to get databases: {e}")
                    result["databases"] = []
                    result["slow_sqls"] = []
            else:
                result["slow_sqls"] = []
                result["databases"] = []
                self.logger.info("Slow SQL detection is disabled")

            # 6. 获取全局拓扑
            try:
                topology = self.get_global_topology(start_time, end_time)
                result["topology"] = topology
                node_count = len(topology.get("nodes", []))
                call_count = len(topology.get("calls", []))
                print(f"Global topology: {node_count} nodes, {call_count} calls")
            except Exception as e:
                print(f"Failed to get topology: {e}")

        except Exception as e:
            print(f"Error collecting production metrics: {e}")
            raise

        return result

    def get_all_databases(self, start_time: datetime, end_time: datetime) -> List[Dict[str, str]]:
        """
        获取所有数据库列表

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            数据库列表
            [
                {
                    "id": "database_id",
                    "name": "192.0.2.4:3306"
                },
                ...
            ]
        """
        query = """
        query getAllDatabases($duration: Duration!) {
            services: getAllDatabases(duration: $duration) {
                id
                name
            }
        }
        """

        variables = {"duration": self._format_duration(start_time, end_time)}

        try:
            result = self._execute_query(query, variables)
            return result.get("services", [])
        except Exception as e:
            print(f"Error getting all databases: {e}")
            return []

    def get_alarms(
        self,
        start_time: datetime,
        end_time: datetime,
        scope: Optional[str] = None,
        page_num: int = 1,
        page_size: int = 100,
    ) -> Dict[str, Any]:
        """
        获取告警信息

        Args:
            start_time: 开始时间
            end_time: 结束时间
            scope: 告警范围（可选）- Service/ServiceInstance/Endpoint/ServiceRelation等
            page_num: 页码
            page_size: 每页数量

        Returns:
            {
                "msgs": [
                    {
                        "id": "alarm_id",
                        "message": "Response time of service xxx is more than 1000ms",
                        "startTime": 1234567890000,
                        "scope": "Service"
                    },
                    ...
                ],
                "total": 10
            }
        """
        query = """
        query getAlarm($duration: Duration!, $paging: Pagination!, $scope: Scope) {
            getAlarm(duration: $duration, paging: $paging, scope: $scope) {
                msgs {
                    id
                    message
                    startTime
                    scope
                }
                total
            }
        }
        """

        variables = {
            "duration": self._format_duration(start_time, end_time),
            "paging": {"pageNum": page_num, "pageSize": page_size},
        }

        if scope:
            variables["scope"] = scope

        try:
            result = self._execute_query(query, variables)
            return result.get("getAlarm", {"msgs": [], "total": 0})
        except Exception as e:
            print(f"Error getting alarms: {e}")
            return {"msgs": [], "total": 0}

    def get_service_topn(
        self,
        start_time: datetime,
        end_time: datetime,
        metric_name: str = "service_resp_time",
        top_n: int = 10,
        order: str = "DES",
    ) -> List[Dict[str, Any]]:
        """
        获取服务 Top N 排行

        Args:
            start_time: 开始时间
            end_time: 结束时间
            metric_name: 指标名称
                - service_resp_time: 响应时间
                - service_cpm: 吞吐量（每分钟调用次数）
                - service_sla: 成功率
                - service_apdex: Apdex 指数
            top_n: Top N 数量
            order: 排序方式 - DES（降序）/ ASC（升序）

        Returns:
            [
                {
                    "name": "service-name",
                    "id": "service_id",
                    "value": 100
                },
                ...
            ]
        """
        query = """
        query sortMetrics($condition: TopNCondition!, $duration: Duration!) {
            sortMetrics: sortMetrics(condition: $condition, duration: $duration) {
                name
                id
                value
            }
        }
        """

        variables = {
            "condition": {
                "name": metric_name,
                "parentService": None,
                "normal": True,
                "scope": "Service",
                "topN": top_n,
                "order": order,
            },
            "duration": self._format_duration(start_time, end_time),
        }

        try:
            result = self._execute_query(query, variables)
            return result.get("sortMetrics", [])
        except Exception as e:
            print(f"Error getting service top N: {e}")
            return []

    def get_global_topology(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """
        获取全局服务拓扑图

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            {
                "nodes": [
                    {
                        "id": "service_id",
                        "name": "service_name",
                        "type": "kafka-consumer/USER/Mysql/Redis/...",
                        "isReal": true/false
                    }
                ],
                "calls": [
                    {
                        "id": "call_id",
                        "source": "source_service_id",
                        "target": "target_service_id",
                        "detectPoints": ["CLIENT", "SERVER"]
                    }
                ]
            }
        """
        query = """
        query getGlobalTopology($duration: Duration!) {
          getGlobalTopology(duration: $duration) {
            nodes {
              id
              name
              type
              isReal
            }
            calls {
              id
              source
              target
              detectPoints
            }
          }
        }
        """

        variables = {"duration": self._format_duration(start_time, end_time)}

        try:
            result = self._execute_query(query, variables)
            topology = result.get("getGlobalTopology", {})
            return {
                "nodes": topology.get("nodes", []),
                "calls": topology.get("calls", []),
                "node_count": len(topology.get("nodes", [])),
                "call_count": len(topology.get("calls", [])),
            }
        except Exception as e:
            print(f"Error getting global topology: {e}")
            return {"nodes": [], "calls": [], "node_count": 0, "call_count": 0}

    def get_service_instance_jvm_metrics(
        self,
        service_name: str,
        service_instance_name: str,
        start_time: datetime,
        end_time: datetime,
    ) -> Dict[str, Any]:
        """
        获取服务实例的 JVM 监控指标

        Args:
            service_name: 服务名称
            service_instance_name: 服务实例名称
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            {
                'heap_memory': {...},      # 堆内存
                'non_heap_memory': {...},  # 非堆内存
                'gc_time': {...},          # GC 耗时
                'gc_count': {...},         # GC 次数
                'thread_count': {...},     # 线程数
                'cpu_usage': {...}         # CPU 使用率
            }
        """
        # JVM 指标名称映射
        jvm_metrics = {
            "heap_memory": "instance_jvm_memory_heap",
            "non_heap_memory": "instance_jvm_memory_noheap",
            "heap_memory_max": "instance_jvm_memory_heap_max",
            "gc_time": "instance_jvm_gc_time",
            "gc_count": "instance_jvm_gc_count",
            "thread_count": "instance_jvm_thread_count",
            "thread_live_count": "instance_jvm_thread_live_count",
            "thread_daemon_count": "instance_jvm_thread_daemon_count",
            "thread_peak_count": "instance_jvm_thread_peak_count",
            "cpu_usage": "instance_jvm_cpu",
        }

        result = {}

        for metric_key, metric_name in jvm_metrics.items():
            query = """
            query queryMetrics($condition: MetricsCondition!, $duration: Duration!) {
              readMetricsValues(condition: $condition, duration: $duration) {
                label
                values {
                  values {
                    value
                  }
                }
              }
            }
            """

            variables = {
                "condition": {
                    "name": metric_name,
                    "entity": {
                        "scope": "ServiceInstance",
                        "serviceName": service_name,
                        "serviceInstanceName": service_instance_name,
                        "normal": True,
                    },
                },
                "duration": self._format_duration(start_time, end_time),
            }

            try:
                response = self._execute_query(query, variables)
                metrics_data = response.get("readMetricsValues", {})

                if metrics_data and metrics_data.get("values"):
                    values = []
                    for item in metrics_data["values"].get("values", []):
                        val = item.get("value", 0)
                        if val:
                            values.append(float(val))

                    if values:
                        result[metric_key] = {
                            "values": values,
                            "avg": sum(values) / len(values),
                            "max": max(values),
                            "min": min(values),
                            "latest": values[-1] if values else 0,
                        }
            except Exception as e:
                print(f"Error getting JVM metric {metric_key}: {e}")

        return result

    def get_endpoint_info(
        self,
        service_name: str,
        start_time: datetime,
        end_time: datetime,
        metric_name: str = "endpoint_cpm",
        top_n: int = 10,
        order: str = "DES",
    ) -> List[Dict[str, Any]]:
        """
        获取端点元数据和性能排行

        Args:
            service_name: 服务名称
            start_time: 开始时间
            end_time: 结束时间
            metric_name: 指标名称（endpoint_cpm, endpoint_resp_time, endpoint_sla 等）
            top_n: 返回前 N 个
            order: 排序方式（DES=降序, ASC=升序）

        Returns:
            [
                {
                    'name': 'endpoint_name',
                    'id': 'endpoint_id',
                    'value': 123.45
                }
            ]
        """
        query = """
        query sortMetrics($condition: TopNCondition!) {
          sortMetrics(condition: $condition) {
            name
            id
            value
          }
        }
        """

        variables = {
            "condition": {
                "name": metric_name,
                "parentService": service_name,
                "normal": True,
                "scope": "Endpoint",
                "topN": top_n,
                "order": order,
            },
            "duration": self._format_duration(start_time, end_time),
        }

        try:
            result = self._execute_query(query, variables)
            endpoints = result.get("sortMetrics", [])
            return endpoints
        except Exception as e:
            print(f"Error getting endpoint info: {e}")
            return []


# 便捷函数
def collect_skywalking_metrics(
    oap_url: str,
    service_names: List[str],
    start_time: datetime,
    end_time: datetime,
    top_n: int = 10,
) -> Dict[str, Any]:
    """
    采集 SkyWalking 监控数据（便捷函数）

    Args:
        oap_url: SkyWalking OAP 地址
        service_names: 服务名称列表
        start_time: 开始时间
        end_time: 结束时间
        top_n: Top N 数量

    Returns:
        监控数据
    """
    client = SkyWalkingClient(oap_url)
    return client.collect_test_metrics(service_names, start_time, end_time, top_n)

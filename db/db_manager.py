# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : db_manager.py
# @Software: PyCharm

"""
数据库管理器
"""

from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

import pymysql
from pymysql.cursors import DictCursor

from db.models import ApiMetric, ServiceMonitorMetric, SkyWalkingMetric, TestRun
from utils.logger import get_logger

logger = get_logger(__name__)


class DBManager:
    """数据库管理器"""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 3306,
        user: str = "root",
        password: str = "XXX",  # 占位符，需从环境变量或配置文件读取
        database: str = "perf_flow",
    ):
        self.config = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "database": database,
            "charset": "utf8mb4",
            "cursorclass": DictCursor,
        }

    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        connection = None
        try:
            connection = pymysql.connect(**self.config)
            yield connection
        except pymysql.Error as e:
            logger.error(f"数据库连接错误: {e}")
            raise
        finally:
            if connection:
                connection.close()

    def save_test_run(self, test_run: TestRun) -> bool:
        """保存测试运行记录"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO test_runs
                    (run_id, run_time, har_file_path, locust_file_path, report_file_path,
                     users, spawn_rate, duration, gateway_host, version_tag, weight_strategy,
                     recording_method, notes)
                    VALUES (%(run_id)s, %(run_time)s, %(har_file_path)s, %(locust_file_path)s,
                            %(report_file_path)s, %(users)s, %(spawn_rate)s, %(duration)s,
                            %(gateway_host)s, %(version_tag)s, %(weight_strategy)s,
                            %(recording_method)s, %(notes)s)
                """
                cursor.execute(sql, test_run.to_dict())
                conn.commit()
                logger.info(f"✅ 测试运行记录已保存: {test_run.run_id}")
                return True
        except pymysql.IntegrityError as e:
            logger.warning(f"测试运行记录已存在: {test_run.run_id}")
            return False
        except Exception as e:
            logger.error(f"保存测试运行记录失败: {e}")
            return False

    def save_api_metrics(self, metrics: List[ApiMetric]) -> bool:
        """批量保存接口性能指标"""
        if not metrics:
            return True

        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO api_metrics
                    (run_id, api_name, api_url, method, request_count, failure_count,
                     median_response_time, average_response_time, min_response_time,
                     max_response_time, p90_response_time, p95_response_time, p99_response_time,
                     requests_per_second, failures_per_second, average_content_size)
                    VALUES (%(run_id)s, %(api_name)s, %(api_url)s, %(method)s, %(request_count)s,
                            %(failure_count)s, %(median_response_time)s, %(average_response_time)s,
                            %(min_response_time)s, %(max_response_time)s, %(p90_response_time)s,
                            %(p95_response_time)s, %(p99_response_time)s, %(requests_per_second)s,
                            %(failures_per_second)s, %(average_content_size)s)
                """
                for metric in metrics:
                    cursor.execute(sql, metric.to_dict())
                conn.commit()
                logger.info(f"✅ 已保存 {len(metrics)} 条接口性能数据")
                return True
        except Exception as e:
            logger.error(f"保存接口性能数据失败: {e}")
            return False

    def get_test_run(self, run_id: str) -> Optional[TestRun]:
        """获取指定的测试运行记录"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = "SELECT * FROM test_runs WHERE run_id = %s"
                cursor.execute(sql, (run_id,))
                row = cursor.fetchone()
                if row:
                    return TestRun(**row)
                return None
        except Exception as e:
            logger.error(f"查询测试运行记录失败: {e}")
            return None

    def get_latest_test_runs(self, limit: int = 10) -> List[TestRun]:
        """获取最近的测试运行记录"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = "SELECT * FROM test_runs ORDER BY run_time DESC LIMIT %s"
                cursor.execute(sql, (limit,))
                rows = cursor.fetchall()
                return [TestRun(**row) for row in rows]
        except Exception as e:
            logger.error(f"查询测试运行记录失败: {e}")
            return []

    def get_api_metrics(self, run_id: str) -> List[ApiMetric]:
        """获取指定运行的所有接口性能数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = "SELECT * FROM api_metrics WHERE run_id = %s ORDER BY api_name"
                cursor.execute(sql, (run_id,))
                rows = cursor.fetchall()
                return [ApiMetric(**row) for row in rows]
        except Exception as e:
            logger.error(f"查询接口性能数据失败: {e}")
            return []

    def get_test_runs_by_version(self, version_tag: str) -> List[TestRun]:
        """根据版本标签获取测试运行记录"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = "SELECT * FROM test_runs WHERE version_tag = %s ORDER BY run_time DESC"
                cursor.execute(sql, (version_tag,))
                rows = cursor.fetchall()
                return [TestRun(**row) for row in rows]
        except Exception as e:
            logger.error(f"查询测试运行记录失败: {e}")
            return []

    def get_test_runs_by_recording_method(
        self, recording_method: str, limit: int = 10
    ) -> List[TestRun]:
        """根据录制方式获取测试运行记录

        Args:
            recording_method: 录制方式 ('auto' 或 'manual')
            limit: 返回记录数量

        Returns:
            测试运行记录列表
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT * FROM test_runs
                    WHERE recording_method = %s
                    ORDER BY run_time DESC
                    LIMIT %s
                """
                cursor.execute(sql, (recording_method, limit))
                rows = cursor.fetchall()
                return [TestRun(**row) for row in rows]
        except Exception as e:
            logger.error(f"查询测试运行记录失败: {e}")
            return []

    def delete_test_run(self, run_id: str) -> bool:
        """删除测试运行记录（级联删除相关的接口数据）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = "DELETE FROM test_runs WHERE run_id = %s"
                cursor.execute(sql, (run_id,))
                conn.commit()
                logger.info(f"✅ 已删除测试运行记录: {run_id}")
                return True
        except Exception as e:
            logger.error(f"删除测试运行记录失败: {e}")
            return False

    def get_api_history(self, api_name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """获取指定接口的历史性能数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT m.*, r.run_time, r.version_tag
                    FROM api_metrics m
                    JOIN test_runs r ON m.run_id = r.run_id
                    WHERE m.api_name = %s
                    ORDER BY r.run_time DESC
                    LIMIT %s
                """
                cursor.execute(sql, (api_name, limit))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"查询接口历史数据失败: {e}")
            return []

    def get_performance_trend(
        self, limit: int = 10, weight_strategy: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取性能趋势数据（最近N次测试的整体性能指标）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 构建 WHERE 条件
                where_clause = ""
                params = []
                if weight_strategy:
                    where_clause = "WHERE r.weight_strategy = %s"
                    params.append(weight_strategy)

                sql = f"""
                    SELECT
                        r.run_id,
                        r.run_time,
                        r.version_tag,
                        r.users,
                        r.weight_strategy,
                        AVG(m.median_response_time) as avg_median_rt,
                        AVG(m.p95_response_time) as avg_p95_rt,
                        AVG(m.p99_response_time) as avg_p99_rt,
                        SUM(m.requests_per_second) as total_rps,
                        SUM(m.request_count) as total_requests,
                        SUM(m.failure_count) as total_failures,
                        COUNT(DISTINCT m.api_name) as api_count
                    FROM test_runs r
                    LEFT JOIN api_metrics m ON r.run_id = m.run_id
                    {where_clause}
                    GROUP BY r.run_id, r.run_time, r.version_tag, r.users, r.weight_strategy
                    ORDER BY r.run_time DESC
                    LIMIT %s
                """
                params.append(limit)

                cursor.execute(sql, tuple(params))
                results = cursor.fetchall()

                # 反转顺序，使时间从旧到新
                return list(reversed(results))
        except Exception as e:
            logger.error(f"查询性能趋势数据失败: {e}")
            return []

    def get_api_trend(self, api_name: str, limit: int = 10) -> List[Dict[str, Any]]:
        """获取指定接口的性能趋势数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT
                        r.run_id,
                        r.run_time,
                        r.version_tag,
                        m.median_response_time,
                        m.p95_response_time,
                        m.requests_per_second,
                        m.request_count,
                        m.failure_count
                    FROM api_metrics m
                    JOIN test_runs r ON m.run_id = r.run_id
                    WHERE m.api_name = %s
                    ORDER BY r.run_time DESC
                    LIMIT %s
                """
                cursor.execute(sql, (api_name, limit))
                results = cursor.fetchall()

                # 反转顺序，使时间从旧到新
                return list(reversed(results))
        except Exception as e:
            logger.error(f"查询接口趋势数据失败: {e}")
            return []

    def save_service_monitor_metrics(self, metrics: List[ServiceMonitorMetric]) -> bool:
        """批量保存服务监控指标"""
        if not metrics:
            return True

        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO service_monitor_metrics
                    (run_id, service_name, metric_name, timestamps, `values`, unit,
                     namespace, avg_value, max_value, min_value)
                    VALUES (%(run_id)s, %(service_name)s, %(metric_name)s, %(timestamps)s,
                            %(values)s, %(unit)s, %(namespace)s, %(avg_value)s,
                            %(max_value)s, %(min_value)s)
                """
                for metric in metrics:
                    cursor.execute(sql, metric.to_dict())
                conn.commit()
                logger.info(f"✅ 已保存 {len(metrics)} 条服务监控数据")
                return True
        except Exception as e:
            logger.error(f"保存服务监控数据失败: {e}")
            return False

    def get_service_monitor_metrics(self, run_id: str) -> List[ServiceMonitorMetric]:
        """获取指定运行的所有服务监控数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT * FROM service_monitor_metrics
                    WHERE run_id = %s
                    ORDER BY service_name, metric_name
                """
                cursor.execute(sql, (run_id,))
                rows = cursor.fetchall()
                return [ServiceMonitorMetric(**row) for row in rows]
        except Exception as e:
            logger.error(f"查询服务监控数据失败: {e}")
            return []

    def get_service_list(self, run_id: str) -> List[str]:
        """获取指定运行的服务列表"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT DISTINCT service_name
                    FROM service_monitor_metrics
                    WHERE run_id = %s
                    ORDER BY service_name
                """
                cursor.execute(sql, (run_id,))
                rows = cursor.fetchall()
                return [row["service_name"] for row in rows]
        except Exception as e:
            logger.error(f"查询服务列表失败: {e}")
            return []

    def save_skywalking_metrics(self, run_id: str, data_json: str) -> bool:
        """保存 SkyWalking 监控数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 先检查表是否存在，不存在则创建
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS skywalking_metrics (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        run_id VARCHAR(50) NOT NULL,
                        data_json LONGTEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE KEY uk_run_id (run_id),
                        INDEX idx_created_at (created_at)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)

                # 插入或更新数据
                sql = """
                    INSERT INTO skywalking_metrics (run_id, data_json)
                    VALUES (%s, %s)
                    ON DUPLICATE KEY UPDATE
                        data_json = VALUES(data_json),
                        created_at = CURRENT_TIMESTAMP
                """
                cursor.execute(sql, (run_id, data_json))
                conn.commit()
                logger.info(f"SkyWalking 数据已保存: {run_id}")
                return True
        except Exception as e:
            logger.error(f"保存 SkyWalking 数据失败: {e}")
            return False

    def get_skywalking_metrics(self, run_id: str) -> Optional[SkyWalkingMetric]:
        """获取 SkyWalking 监控数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    SELECT * FROM skywalking_metrics
                    WHERE run_id = %s
                """
                cursor.execute(sql, (run_id,))
                row = cursor.fetchone()
                if row:
                    return SkyWalkingMetric(**row)
                return None
        except Exception as e:
            logger.error(f"获取 SkyWalking 数据失败: {e}")
            return None

    def save_monitoring_precheck(self, precheck_data: Dict[str, Any]) -> bool:
        """保存监控预检查结果"""
        try:
            import json

            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO monitoring_precheck_reports (
                        run_id, grafana_status, skywalking_status,
                        overall_status, issues, recommendations,
                        data_json, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                """
                cursor.execute(
                    sql,
                    (
                        precheck_data.get("run_id", datetime.now().strftime("%Y%m%d_%H%M%S")),
                        precheck_data.get("grafana_status", "unknown"),
                        precheck_data.get("skywalking_status", "unknown"),
                        precheck_data.get("overall_status", "unknown"),
                        json.dumps(precheck_data.get("issues", []), ensure_ascii=False),
                        json.dumps(precheck_data.get("recommendations", []), ensure_ascii=False),
                        json.dumps(precheck_data, ensure_ascii=False),
                    ),
                )
                conn.commit()
                logger.debug("监控预检查结果已保存")
                return True
        except Exception as e:
            logger.error(f"保存监控预检查结果失败: {e}")
            return False

    def save_monitoring_validation(self, validation_data: Dict[str, Any]) -> bool:
        """保存监控数据验证结果"""
        try:
            import json

            with self.get_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO monitoring_validation_reports (
                        run_id, overall_health_score, overall_status,
                        grafana_services_found, grafana_services_total,
                        grafana_coverage_percent, skywalking_services_found,
                        skywalking_services_total, recommendations,
                        data_json, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """

                grafana_data = validation_data.get("grafana", {})
                skywalking_data = validation_data.get("skywalking", {})

                cursor.execute(
                    sql,
                    (
                        validation_data.get("run_id"),
                        validation_data.get("overall_health_score", 0),
                        validation_data.get("overall_status", "unknown"),
                        grafana_data.get("services_found", 0),
                        grafana_data.get("services_total", 0),
                        grafana_data.get("coverage_percent", 0.0),
                        skywalking_data.get("services_found", 0),
                        skywalking_data.get("services_total", 0),
                        json.dumps(validation_data.get("recommendations", []), ensure_ascii=False),
                        json.dumps(validation_data, ensure_ascii=False),
                    ),
                )
                conn.commit()
                logger.debug("监控数据验证结果已保存")
                return True
        except Exception as e:
            logger.error(f"保存监控数据验证结果失败: {e}")
            return False
            logger.error(f"查询 SkyWalking 数据失败: {e}")
            return None

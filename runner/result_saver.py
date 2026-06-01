# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : result_saver.py
# @Software: PyCharm

"""
测试结果保存器
将 Locust 测试结果保存到 MySQL 数据库
"""

import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from db import ApiMetric, DBManager, TestRun
from utils.encoding_utils import detect_encoding
from utils.logger import get_logger

logger = get_logger(__name__)


class ResultSaver:
    """测试结果保存器"""

    def __init__(self, db_manager: Optional[DBManager] = None):
        self.db = db_manager or DBManager()

    def save_test_result(
        self,
        run_id: str,
        run_time: datetime,
        stats_csv_path: Path,
        har_file_path: Optional[Path] = None,
        locust_file_path: Optional[Path] = None,
        report_file_path: Optional[Path] = None,
        users: Optional[int] = None,
        spawn_rate: Optional[int] = None,
        duration: Optional[int] = None,
        gateway_host: Optional[str] = None,
        version_tag: Optional[str] = None,
        weight_strategy: Optional[str] = "mixed",
        notes: Optional[str] = None,
    ) -> bool:
        """
        保存完整的测试结果到数据库

        Args:
            run_id: 运行ID（通常是时间戳，如 20260511_153020）
            run_time: 运行时间
            stats_csv_path: Locust 生成的 stats CSV 文件路径
            har_file_path: HAR 文件路径
            locust_file_path: Locust 脚本路径
            report_file_path: 报告文件路径
            users: 并发用户数
            spawn_rate: 启动速率
            duration: 持续时间
            gateway_host: 网关地址
            version_tag: 版本标签
            weight_strategy: 权重策略（uniform=统一权重, mixed=混合权重）
            notes: 备注

        Returns:
            是否保存成功
        """
        try:
            # 1. 保存测试运行记录
            test_run = TestRun(
                run_id=run_id,
                run_time=run_time,
                har_file_path=str(har_file_path) if har_file_path else None,
                locust_file_path=str(locust_file_path) if locust_file_path else None,
                report_file_path=str(report_file_path) if report_file_path else None,
                users=users,
                spawn_rate=spawn_rate,
                duration=duration,
                gateway_host=gateway_host,
                version_tag=version_tag,
                weight_strategy=weight_strategy,
                notes=notes,
            )

            if not self.db.save_test_run(test_run):
                logger.warning(f"测试运行记录保存失败或已存在: {run_id}")
                return False

            # 2. 解析并保存接口性能数据
            if stats_csv_path and stats_csv_path.exists():
                metrics = self._parse_stats_csv(run_id, stats_csv_path)
                if metrics:
                    self.db.save_api_metrics(metrics)
                    logger.info(f"✅ 测试结果已保存到数据库: {run_id}")
                    return True
                else:
                    logger.warning("未能解析到接口性能数据")
                    return False
            else:
                logger.warning(f"Stats CSV 文件不存在: {stats_csv_path}")
                return False

        except Exception as e:
            logger.error(f"保存测试结果失败: {e}", exc_info=True)
            return False

    def _parse_stats_csv(self, run_id: str, stats_csv_path: Path) -> List[ApiMetric]:
        """
        解析 Locust stats CSV 文件，提取每个接口的性能数据

        CSV 格式示例：
        Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,...
        GET,/api/user/list,100,0,50,55,...
        POST,/api/order/create,50,2,120,130,...
        Aggregated,Aggregated,150,2,60,70,...
        """
        metrics = []
        try:
            encoding = detect_encoding(stats_csv_path)
            logger.debug(f"解析 CSV 文件: {stats_csv_path}, 编码: {encoding}")

            with open(stats_csv_path, encoding=encoding, errors="replace", newline="") as f:
                reader = csv.DictReader(f)

                for row in reader:
                    # 跳过聚合行
                    row_type = row.get("Type", "").strip()
                    row_name = row.get("Name", "").strip()

                    if row_type == "Aggregated" or row_name == "Aggregated":
                        continue

                    # 提取数据
                    api_name = row_name
                    method = row_type

                    # 如果 Name 列包含完整的 "方法 路径" 格式，拆分它
                    if " " in api_name and not method:
                        parts = api_name.split(" ", 1)
                        if len(parts) == 2:
                            method, api_name = parts

                    def get_float(key: str, default: Optional[float] = None) -> Optional[float]:
                        """安全获取浮点数"""
                        try:
                            val = row.get(key, "").strip()
                            return float(val) if val and val != "N/A" else default
                        except (ValueError, TypeError):
                            return default

                    def get_int(key: str, default: int = 0) -> int:
                        """安全获取整数"""
                        try:
                            val = row.get(key, "").strip()
                            return int(val) if val and val != "N/A" else default
                        except (ValueError, TypeError):
                            return default

                    metric = ApiMetric(
                        run_id=run_id,
                        api_name=api_name,
                        api_url=api_name,  # 如果有 URL 映射可以在这里替换
                        method=method,
                        request_count=get_int("Request Count") or get_int("# requests"),
                        failure_count=get_int("Failure Count") or get_int("# failures"),
                        median_response_time=get_float("Median Response Time") or get_float("50%"),
                        average_response_time=get_float("Average Response Time")
                        or get_float("Average (ms)"),
                        min_response_time=get_float("Min Response Time") or get_float("Min (ms)"),
                        max_response_time=get_float("Max Response Time") or get_float("Max (ms)"),
                        p90_response_time=get_float("90%"),
                        p95_response_time=get_float("95%"),
                        p99_response_time=get_float("99%"),
                        requests_per_second=get_float("Requests/s") or get_float("req/s"),
                        failures_per_second=get_float("Failures/s") or get_float("fail/s"),
                        average_content_size=get_int("Average Content Size")
                        or get_int("Average size"),
                    )

                    metrics.append(metric)

            logger.info(f"从 CSV 解析到 {len(metrics)} 条接口数据")

        except Exception as e:
            logger.error(f"解析 stats CSV 失败: {e}", exc_info=True)

        return metrics

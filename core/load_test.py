# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : load_test.py
# @Software: PyCharm

"""
压测执行模块
负责 Locust 压测的执行、监控数据采集、结果保存和报告生成
"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from config import settings
from db import DBManager
from monitor import MonitoringDataValidator, MonitoringHealthChecker
from runner import LocustRunner, ResultSaver
from utils.logger import get_logger

logger = get_logger(__name__)


class LoadTestExecutor:
    """压测执行器"""

    def __init__(
        self,
        users: int,
        spawn_rate: int,
        run_time: int,
        save_to_db: bool = True,
        version_tag: Optional[str] = None,
        notes: Optional[str] = None,
    ):
        """
        初始化压测执行器

        Args:
            users: 并发用户数
            spawn_rate: 每秒启动用户数
            run_time: 压测持续时间（秒）
            save_to_db: 是否保存结果到数据库
            version_tag: 版本标签
            notes: 测试备注
        """
        self.users = users
        self.spawn_rate = spawn_rate
        self.run_time = run_time
        self.save_to_db = save_to_db
        self.version_tag = version_tag
        self.notes = notes

    def execute(
        self,
        locust_path: Path,
        har_path: Optional[Path] = None,
        gateway_host: Optional[str] = None,
        weight_strategy: str = "mixed",
    ):
        """
        执行压测

        Args:
            locust_path: Locust 脚本路径
            har_path: HAR 文件路径
            gateway_host: 网关地址
            weight_strategy: 权重策略

        Returns:
            压测结果对象
        """
        # 步骤 1: 测试前预检查监控系统
        precheck_report = self._precheck_monitoring_systems()

        # 记录测试开始时间
        test_start_time = datetime.now()

        # 步骤 2: 执行 Locust 压测
        logger.info("开始执行 Locust 压测...")
        runner = LocustRunner(
            users=self.users,
            spawn_rate=self.spawn_rate,
            run_time=self.run_time,
            har_path=har_path,
            gateway_host=gateway_host,
            skip_beauty_report=True,  # 先不生成美化报告
            enable_grafana=False,  # 先不采集 Grafana 数据，等保存到数据库后再采集
        )
        result = runner.run(locust_path)

        # 步骤 3: 保存测试结果到数据库
        if result.success and self.save_to_db:
            self._save_result_to_db(result, har_path, locust_path, gateway_host, weight_strategy)

            # 步骤 4: 数据保存后，采集 Grafana 监控数据
            self._collect_grafana_after_save(result, runner)

            # 步骤 5: 数据保存后，采集 SkyWalking 监控数据
            self._collect_skywalking_after_save(result)

            # 记录测试结束时间
            test_end_time = datetime.now()

            # 步骤 6: 验证监控数据完整性
            self._validate_monitoring_data(result, test_start_time, test_end_time, precheck_report)

            # 步骤 7: 数据保存后，重新生成包含历史对比的美化报告
            self._regenerate_beauty_report(result, locust_path, gateway_host)

        return result

    def _precheck_monitoring_systems(self):
        """测试前预检查监控系统"""
        try:
            # 检查是否启用了任何监控
            grafana_enabled = getattr(settings, "ENABLE_GRAFANA_MONITORING", False)
            skywalking_enabled = getattr(settings, "ENABLE_SKYWALKING_MONITORING", False)

            if not grafana_enabled and not skywalking_enabled:
                logger.debug("未启用监控系统，跳过预检查")
                return None

            logger.info("")
            logger.info("━" * 70)
            logger.info("监控系统预检查")
            logger.info("━" * 70)

            checker = MonitoringHealthChecker()
            precheck_report = checker.run_precheck()

            # 输出预检查结果
            print(precheck_report.format_console())

            # 保存预检查结果到数据库
            try:
                db = DBManager()
                db.save_monitoring_precheck(precheck_report.to_dict())
            except Exception as e:
                logger.warning(f"保存预检查结果失败: {e}")

            return precheck_report

        except Exception as e:
            logger.warning(f"监控系统预检查失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())
            return None

    def _save_result_to_db(self, result, har_path, locust_path, gateway_host, weight_strategy):
        """保存测试结果到数据库"""
        try:
            # 从报告路径提取 run_id（时间戳）
            if result.report_html:
                run_id = result.report_html.stem.replace("report_", "")
            else:
                run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            # 查找对应的 stats CSV 文件
            stats_csv_candidates = [
                result.report_csv_dir / "reports" / f"stats_{run_id}_stats.csv",
                result.report_csv_dir / f"stats_{run_id}_stats.csv",
            ]

            stats_csv = None
            for candidate in stats_csv_candidates:
                if candidate.exists():
                    stats_csv = candidate
                    break

            if not stats_csv:
                logger.warning("未找到 stats CSV 文件，尝试的路径:")
                for candidate in stats_csv_candidates:
                    logger.warning(f"  - {candidate}")
                return

            logger.debug(f"找到 stats CSV 文件: {stats_csv}")

            # 保存到数据库
            saver = ResultSaver(DBManager())
            success = saver.save_test_result(
                run_id=run_id,
                run_time=datetime.now(),
                stats_csv_path=stats_csv,
                har_file_path=har_path,
                locust_file_path=locust_path,
                report_file_path=result.beauty_report or result.report_html,
                users=result.users,
                spawn_rate=result.spawn_rate,
                duration=result.run_time,
                gateway_host=gateway_host,
                version_tag=self.version_tag,
                weight_strategy=weight_strategy,
                notes=self.notes,
            )

            if success:
                logger.info("")
                logger.info("=" * 55)
                logger.info("  数据库保存成功")
                logger.info(f"  运行ID: {run_id}")
                if self.version_tag:
                    logger.info(f"  版本标签: {self.version_tag}")
                logger.info("")
                logger.info("  查看历史记录: python compare.py --list")
                logger.info("  对比最近两次: python compare.py --compare latest")
                logger.info("=" * 55)

        except Exception as e:
            logger.warning(f"保存测试结果到数据库失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())
            logger.warning("测试结果未保存到数据库，但不影响测试执行")

    def _collect_grafana_after_save(self, result, runner):
        """在测试结果保存到数据库后，采集 Grafana 监控数据"""
        try:
            from monitor.grafana_client import GrafanaClient

            # 检查是否启用 Grafana 监控
            if not getattr(settings, "ENABLE_GRAFANA_MONITORING", False):
                return

            # 从报告路径提取 run_id
            if result.report_html:
                run_id = result.report_html.stem.replace("report_", "")
            else:
                run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            logger.info("开始采集 Grafana 监控数据...")

            # 初始化 Grafana 客户端
            grafana_client = GrafanaClient(
                grafana_url=settings.GRAFANA_URL,
                username=settings.GRAFANA_USERNAME,
                password=settings.GRAFANA_PASSWORD,
            )

            # 获取压测时间窗口
            test_end_time = datetime.now()
            test_start_time = test_end_time - timedelta(seconds=result.run_time + 60)

            # 调用 runner 的采集方法
            runner.grafana_client = grafana_client
            runner.enable_grafana = True
            runner._collect_grafana_metrics(run_id, test_start_time, test_end_time)

            logger.info("✅ Grafana 监控数据采集完成")

        except Exception as e:
            logger.warning(f"采集 Grafana 监控数据失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())

    def _collect_skywalking_after_save(self, result):
        """数据保存后采集 SkyWalking 监控数据"""
        try:
            from monitor.skywalking_client import collect_skywalking_metrics

            # 检查是否启用 SkyWalking 监控
            if not getattr(settings, "ENABLE_SKYWALKING_MONITORING", False):
                return

            # 从报告路径提取 run_id
            if result.report_html:
                run_id = result.report_html.stem.replace("report_", "")
            else:
                run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            logger.info("开始采集 SkyWalking 监控数据...")

            db = DBManager()

            # 获取测试时间范围
            test_run = db.get_test_run(run_id)
            if not test_run:
                logger.warning(f"未找到测试运行记录: {run_id}")
                return

            # 扩大监控数据采集时间范围：压测前后各扩展 5 分钟
            test_actual_start = test_run.run_time
            test_actual_end = test_actual_start + timedelta(seconds=test_run.duration or 60)

            # 监控数据采集时间范围：压测前 5 分钟 ~ 压测后 5 分钟
            monitor_buffer_minutes = 5
            test_start_time = test_actual_start - timedelta(minutes=monitor_buffer_minutes)
            test_end_time = test_actual_end + timedelta(minutes=monitor_buffer_minutes)

            logger.info(
                f"压测时间范围: {test_actual_start} ~ {test_actual_end} (持续 {test_run.duration}s)"
            )
            logger.info(
                f"监控数据采集范围: {test_start_time} ~ {test_end_time} (前后各扩展 {monitor_buffer_minutes} 分钟)"
            )

            # 采集 SkyWalking 数据
            try:
                skywalking_data = collect_skywalking_metrics(
                    oap_url=settings.SKYWALKING_OAP_URL,
                    service_names=settings.SKYWALKING_MONITOR_SERVICES,
                    start_time=test_start_time,
                    end_time=test_end_time,
                    top_n=10,
                )

                # 保存到数据库
                if skywalking_data and "services" in skywalking_data:
                    services_count = len(skywalking_data.get("services", []))
                    db.save_skywalking_metrics(run_id, json.dumps(skywalking_data, ensure_ascii=False))
                    logger.info(f"✅ SkyWalking 监控数据采集完成 (监控 {services_count} 个服务)")
                else:
                    logger.warning("SkyWalking 未采集到数据（可能服务未配置 Agent 或时间范围内无数据）")
            except Exception as e:
                logger.warning(f"SkyWalking 数据采集失败: {e}")
                logger.info("提示: 请确认目标服务已安装 SkyWalking Agent 并正确配置")

        except Exception as e:
            logger.warning(f"SkyWalking 监控数据采集失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())

    def _validate_monitoring_data(self, result, test_start_time, test_end_time, precheck_report):
        """验证监控数据完整性"""
        try:
            # 检查是否启用了任何监控
            grafana_enabled = getattr(settings, "ENABLE_GRAFANA_MONITORING", False)
            skywalking_enabled = getattr(settings, "ENABLE_SKYWALKING_MONITORING", False)

            if not grafana_enabled and not skywalking_enabled:
                logger.debug("未启用监控系统，跳过数据验证")
                return

            # 从报告路径提取 run_id
            if result.report_html:
                run_id = result.report_html.stem.replace("report_", "")
            else:
                run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            logger.info("")
            logger.info("━" * 70)
            logger.info("监控数据验证")
            logger.info("━" * 70)

            validator = MonitoringDataValidator()
            validation_report = validator.validate(
                run_id=run_id, test_start_time=test_start_time, test_end_time=test_end_time
            )

            # 输出验证结果
            print(validation_report.format_console())

            # 保存验证结果到数据库
            try:
                db = DBManager()
                db.save_monitoring_validation(validation_report.to_dict())
            except Exception as e:
                logger.warning(f"保存验证结果失败: {e}")

        except Exception as e:
            logger.warning(f"监控数据验证失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())

    def _regenerate_beauty_report(self, result, locust_path, gateway_host):
        """数据保存到数据库后，重新生成包含历史对比的美化报告"""
        try:
            from runner.report_generator import generate as generate_beauty_report

            # 从报告路径提取 run_id
            if result.report_html:
                run_id = result.report_html.stem.replace("report_", "")
            else:
                run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            # 查找 CSV 文件
            stats_csv = result.report_csv_dir / f"stats_{run_id}_stats.csv"
            history_csv = result.report_csv_dir / f"stats_{run_id}_stats_history.csv"

            if not stats_csv.exists() or not history_csv.exists():
                logger.warning("未找到 CSV 文件，无法重新生成美化报告")
                return

            # 测试配置
            test_config = {
                "users": result.users,
                "spawn_rate": result.spawn_rate,
                "run_time": result.run_time,
                "host": gateway_host or "",
            }

            # 找 name_url_map
            name_url_map_path = locust_path.with_suffix("").parent / (
                locust_path.stem + "_name_url_map.json"
            )

            # 重新生成报告
            beauty_path = generate_beauty_report(
                stats_csv,
                history_csv,
                har_path=result.har_path,
                test_config=test_config,
                name_url_map_path=name_url_map_path if name_url_map_path.exists() else None,
                current_run_id=run_id,
            )

            if beauty_path:
                result.beauty_report = beauty_path
                logger.info(f"✨ 美化报告已更新（含历史对比）: {beauty_path}")

        except Exception as e:
            logger.warning(f"重新生成美化报告失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())


def execute_load_test(
    locust_path: Path,
    users: int,
    spawn_rate: int,
    run_time: int,
    har_path: Optional[Path] = None,
    gateway_host: Optional[str] = None,
    weight_strategy: str = "mixed",
    save_to_db: bool = True,
    version_tag: Optional[str] = None,
    notes: Optional[str] = None,
):
    """
    执行压测的便捷函数

    Args:
        locust_path: Locust 脚本路径
        users: 并发用户数
        spawn_rate: 每秒启动用户数
        run_time: 压测持续时间（秒）
        har_path: HAR 文件路径
        gateway_host: 网关地址
        weight_strategy: 权重策略
        save_to_db: 是否保存结果到数据库
        version_tag: 版本标签
        notes: 测试备注

    Returns:
        压测结果对象
    """
    executor = LoadTestExecutor(
        users=users,
        spawn_rate=spawn_rate,
        run_time=run_time,
        save_to_db=save_to_db,
        version_tag=version_tag,
        notes=notes,
    )

    return executor.execute(
        locust_path=locust_path,
        har_path=har_path,
        gateway_host=gateway_host,
        weight_strategy=weight_strategy,
    )
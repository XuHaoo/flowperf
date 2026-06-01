# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:51
# @Author  : xuhaoo
# @File    : locust_runner.py
# @Software: PyCharm

"""
runner/locust_runner.py

Locust 压测执行器。
职责：
  1. 以无头模式启动 Locust 执行压测
  2. 实时打印进度（剩余时间倒计时）
  3. 生成 HTML 报告 + CSV 原始数据
  4. 打印报告摘要（TPS / 平均响应时间 / 错误率）

扩展说明：
  - 需要调整并发参数？修改 config/settings.py 中的 LOCUST_* 配置
  - 需要支持分布式压测？在此模块扩展 --master / --worker 启动逻辑
"""

import csv
import json
import shutil
import statistics
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import settings
from db.db_manager import DBManager
from db.models import ServiceMonitorMetric
from monitor.grafana_client import GrafanaClient
from runner.report_generator import generate as generate_beauty_report
from utils.encoding_utils import detect_encoding
from utils.file_utils import ensure_dir, timestamped_filename
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class RunResult:
    """压测执行结果"""

    success: bool
    locust_file: Path
    report_html: Optional[Path] = None
    report_csv_dir: Optional[Path] = None
    beauty_report: Optional[Path] = None  # 美化 HTML 报告
    har_path: Optional[Path] = None  # 关联 HAR 文件路径
    users: int = 0
    spawn_rate: int = 0
    run_time: int = 0
    summary: dict = field(default_factory=dict)  # 聚合统计数据


class LocustRunner:
    """
    Locust 无头压测执行器。

    使用示例：
        runner = LocustRunner()
        result = runner.run(locust_file_path)
    """

    def __init__(
        self,
        users: int = settings.LOCUST_USERS,
        spawn_rate: int = settings.LOCUST_SPAWN_RATE,
        run_time: int = settings.LOCUST_RUN_TIME,
        gateway_host: str = settings.GATEWAY_HOST,
        report_dir: Optional[Path] = None,
        har_path: Optional[Path] = None,
        skip_beauty_report: bool = False,
        enable_grafana: bool = True,
    ):
        """
        Args:
            users:        并发用户数
            spawn_rate:   每秒新增用户数
            run_time:     压测持续时长（秒）
            gateway_host: 压测目标 host
            report_dir:   报告输出目录
            skip_beauty_report: 跳过美化报告生成（用于先保存数据库再生成报告）
            enable_grafana: 是否启用Grafana监控数据采集
        """
        self.users = users
        self.spawn_rate = spawn_rate
        self.run_time = run_time
        self.gateway_host = gateway_host
        self.report_dir = report_dir or settings.LOCUST_REPORT_DIR
        self.har_path = har_path
        self.skip_beauty_report = skip_beauty_report
        self.enable_grafana = enable_grafana and getattr(
            settings, "ENABLE_GRAFANA_MONITORING", False
        )

        # 初始化Grafana客户端
        self.grafana_client = None
        if self.enable_grafana:
            try:
                self.grafana_client = GrafanaClient(
                    grafana_url=settings.GRAFANA_URL,
                    username=settings.GRAFANA_USERNAME,
                    password=settings.GRAFANA_PASSWORD,
                    service_namespaces=getattr(settings, "GRAFANA_SERVICE_NAMESPACES", {}),
                )
                logger.info("Grafana监控已启用")
            except Exception as e:
                logger.warning(f"Grafana客户端初始化失败: {e}")
                self.enable_grafana = False

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def run(self, locust_file: Path) -> RunResult:
        """
        执行压测全流程。

        Args:
            locust_file: 生成的 locustfile.py 路径

        Returns:
            RunResult 包含报告路径和统计摘要
        """
        if not locust_file.exists():
            raise FileNotFoundError(f"Locust 脚本不存在: {locust_file}")

        # 前置检测：确认 locust 可用，不可用时自动提示安装
        self._check_locust_installed()

        ensure_dir(self.report_dir)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_html = self.report_dir / f"report_{ts}.html"
        csv_prefix = str(self.report_dir / f"stats_{ts}")

        self._print_run_plan(locust_file, report_html)

        # 记录压测开始时间（用于Grafana数据采集）
        test_start_time = datetime.now()

        cmd = self._build_command(locust_file, report_html, csv_prefix)
        logger.info(f"执行命令: {' '.join(cmd)}")

        result = self._execute(cmd)

        # 记录压测结束时间
        test_end_time = datetime.now()

        # ── 快速失败检测 ──────────────────────────────────────────
        # 正常压测至少运行 run_time 秒，若进程 5 秒内就退出说明启动失败
        # returncode 非 0 且没有生成 HTML 报告 → 判定为启动失败
        started_ok = report_html.exists() or (result.returncode == 0)
        if not started_ok:
            stderr_hint = "".join(getattr(result, "_stderr_lines", [])).strip()
            logger.error("─" * 55)
            logger.error("  Locust 启动失败，未生成报告")
            logger.error("  常见原因：")
            logger.error("    1. locustfile.py 语法错误")
            logger.error("    2. HEADERS 中的 Token 值含特殊字符导致解析失败")
            logger.error("    3. --host 地址无法连接")
            if stderr_hint:
                logger.error(f"  错误详情: {stderr_hint[:300]}")
            logger.error("─" * 55)
            logger.error("  排查步骤：")
            logger.error(f"    python {locust_file} --headless -u 1 -r 1 -t 5s")
            logger.error("─" * 55)

        run_result = RunResult(
            success=started_ok and result.returncode == 0,
            locust_file=locust_file,
            report_html=report_html if report_html.exists() else None,
            report_csv_dir=self.report_dir,
            har_path=self.har_path,
            users=self.users,
            spawn_rate=self.spawn_rate,
            run_time=self.run_time,
        )

        # 解析 CSV 生成摘要
        stats_csv = Path(f"{csv_prefix}_stats.csv")
        history_csv = Path(f"{csv_prefix}_stats_history.csv")

        if stats_csv.exists():
            run_result.summary = self._parse_csv_summary(stats_csv)
        elif started_ok:
            logger.warning("未找到 CSV 统计文件，请查看 HTML 报告获取数据")

        # 采集Grafana监控数据
        if self.enable_grafana and self.grafana_client and started_ok:
            logger.info("开始采集Grafana监控数据...")
            try:
                # 扩展时间范围：前后各增加 1 分钟缓冲，确保覆盖整个压测期间
                # 因为 Locust 启动需要时间，实际压测开始时间会晚于 test_start_time
                from datetime import timedelta

                extended_start = test_start_time - timedelta(minutes=1)
                extended_end = test_end_time + timedelta(minutes=1)
                logger.info(
                    f"监控数据采集时间范围: {extended_start.strftime('%H:%M:%S')} ~ {extended_end.strftime('%H:%M:%S')}"
                )
                self._collect_grafana_metrics(ts, extended_start, extended_end)
            except Exception as e:
                logger.error(f"采集Grafana监控数据失败: {e}")

        # 生成美化 HTML 报告
        if (
            not self.skip_beauty_report
            and started_ok
            and stats_csv.exists()
            and history_csv.exists()
        ):
            test_config = {
                "users": self.users,
                "spawn_rate": self.spawn_rate,
                "run_time": self.run_time,
                "host": self.gateway_host,
            }
            # 找同名 _name_url_map.json（由 locust_generator 生成）
            name_url_map_path = locust_file.with_suffix("").parent / (
                locust_file.stem + "_name_url_map.json"
            )

            # 从报告文件名提取 run_id
            current_run_id = ts  # 使用时间戳作为 run_id

            beauty_path = generate_beauty_report(
                stats_csv,
                history_csv,
                har_path=self.har_path,
                test_config=test_config,
                name_url_map_path=name_url_map_path if name_url_map_path.exists() else None,
                current_run_id=current_run_id,
            )
            run_result.beauty_report = beauty_path
        else:
            run_result.beauty_report = None

        self._print_result(run_result)
        return run_result

    # ------------------------------------------------------------------ #
    #  私有方法
    # ------------------------------------------------------------------ #

    def _collect_grafana_metrics(
        self, run_id: str, start_time: datetime, end_time: datetime
    ) -> None:
        """
        采集Grafana监控数据并保存到数据库

        Args:
            run_id: 测试运行ID
            start_time: 压测开始时间
            end_time: 压测结束时间
        """
        try:
            # 定义需要监控的核心服务列表（根据压测目标配置）
            # 可以从配置文件或环境变量读取，这里先硬编码常见的业务服务
            target_services = [
                "user-biz",  # 用户服务
            ]

            # 从配置文件读取自定义监控服务列表（如果存在）
            custom_services = getattr(settings, "GRAFANA_MONITOR_SERVICES", None)
            if custom_services:
                target_services = custom_services
                logger.info(f"使用自定义监控服务列表: {target_services}")

            # 自动发现所有服务（用于验证目标服务是否存在）
            all_services = self.grafana_client.discover_services(start_time, end_time)

            if not all_services:
                logger.warning("未发现任何服务，跳过监控数据采集")
                return

            # 过滤出实际存在的目标服务
            services_to_monitor = [s for s in target_services if s in all_services]

            if not services_to_monitor:
                logger.warning(f"目标服务均不存在，跳过监控数据采集。目标: {target_services}")
                return

            logger.info(
                f"准备采集 {len(services_to_monitor)} 个服务的监控数据: {services_to_monitor}"
            )

            # 采集每个服务的监控指标
            all_metrics = []
            for service_name in services_to_monitor:
                logger.info(f"采集服务 {service_name} 的监控数据...")
                metrics_dict = self.grafana_client.get_service_metrics(
                    service_name=service_name,
                    start_time=start_time,
                    end_time=end_time,
                )

                # 转换为ServiceMonitorMetric
                for metric_name, grafana_metric in metrics_dict.items():
                    if grafana_metric.timestamps and grafana_metric.values:
                        # 计算统计值
                        avg_value = statistics.mean(grafana_metric.values)
                        max_value = max(grafana_metric.values)
                        min_value = min(grafana_metric.values)

                        service_metric = ServiceMonitorMetric(
                            run_id=run_id,
                            service_name=service_name,
                            metric_name=metric_name,
                            timestamps=json.dumps(grafana_metric.timestamps),
                            values=json.dumps(grafana_metric.values),
                            unit=grafana_metric.unit,
                            namespace=None,  # 可以从Grafana查询结果中提取
                            avg_value=round(avg_value, 2),
                            max_value=round(max_value, 2),
                            min_value=round(min_value, 2),
                        )
                        all_metrics.append(service_metric)

            # 保存到数据库
            if all_metrics:
                db_manager = DBManager()
                success = db_manager.save_service_monitor_metrics(all_metrics)
                if success:
                    logger.info(f"成功保存 {len(all_metrics)} 条监控数据")
                else:
                    logger.error("保存监控数据失败")
            else:
                logger.warning("未采集到任何监控数据")

        except Exception as e:
            logger.error(f"采集Grafana监控数据失败: {e}")
            import traceback

            logger.debug(traceback.format_exc())

    # ------------------------------------------------------------------ #
    #  私有方法
    # ------------------------------------------------------------------ #

    def _build_command(
        self,
        locust_file: Path,
        report_html: Path,
        csv_prefix: str,
    ) -> list:
        """
        构建 Locust 命令行参数。

        优先使用 locust 可执行文件直接启动（避免 -m locust 依赖模块查找路径）。
        找不到可执行文件时回退到 python -m locust。
        """
        locust_exec = self._find_locust_executable()
        if locust_exec:
            cmd_prefix = [locust_exec]
            logger.debug(f"使用 locust 可执行文件: {locust_exec}")
        else:
            cmd_prefix = [sys.executable, "-m", "locust"]
            logger.debug("未找到 locust 可执行文件，回退到 python -m locust")

        return [
            *cmd_prefix,
            "-f",
            str(locust_file),
            "--headless",
            "--host",
            self.gateway_host,
            "-u",
            str(self.users),
            "-r",
            str(self.spawn_rate),
            "-t",
            f"{self.run_time}s",
            "--html",
            str(report_html),
            "--csv",
            csv_prefix,
            "--csv-full-history",
            "--exit-code-on-error",
            "0",
        ]

    @staticmethod
    def _find_locust_executable() -> Optional[str]:
        """
        查找 locust 可执行文件路径，按以下顺序尝试：
          1. 与当前 Python 同目录的 locust / locust.exe（venv 场景）
          2. PATH 中的 locust
        """
        # 策略1：与 sys.executable 同目录（venv 安装 locust 后在此）
        python_dir = Path(sys.executable).parent
        for name in ("locust", "locust.exe"):
            candidate = python_dir / name
            if candidate.exists():
                return str(candidate)

        # 策略2：PATH 中查找
        found = shutil.which("locust")
        if found:
            return found

        return None

    def _check_locust_installed(self) -> None:
        """
        检测 locust 是否已安装，未安装时打印清晰提示并询问是否自动安装。
        """
        # 先尝试找可执行文件
        if self._find_locust_executable():
            return

        # 再尝试 python -m locust --version
        try:
            result = subprocess.run(
                [sys.executable, "-m", "locust", "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                return
        except Exception:
            pass

        # 未找到，提示安装
        logger.error("─" * 55)
        logger.error("  未检测到 locust，请先安装：")
        logger.error("")
        logger.error(f"      {sys.executable} -m pip install locust")
        logger.error("")
        logger.error("  或安装项目全部依赖：")
        logger.error("")
        logger.error("      pip install -r requirements.txt")
        logger.error("─" * 55)

        try:
            answer = input("是否现在自动安装 locust？(y/N): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "n"

        if answer == "y":
            logger.info("正在安装 locust，请稍候...")
            ret = subprocess.run(
                [sys.executable, "-m", "pip", "install", "locust"],
                check=False,
            )
            if ret.returncode == 0:
                logger.info("locust 安装成功 ✓")
            else:
                raise RuntimeError(
                    "locust 安装失败，请手动执行: " f"{sys.executable} -m pip install locust"
                )
        else:
            raise RuntimeError("locust 未安装。请执行: " f"{sys.executable} -m pip install locust")

    def _execute(self, cmd: list) -> subprocess.CompletedProcess:
        """
        执行 Locust 子进程，实时收集输出并显示倒计时。

        stdout / stderr 分开捕获：
          - stdout 收集统计行（Locust 的表格输出）
          - stderr 实时打印，确保启动错误立即可见
        倒计时线程与输出读取并行，互不干扰。
        """
        # 设置环境变量强制 Locust 子进程使用 UTF-8 编码
        # 这样可以避免 Windows 上 GBK 编码导致的 emoji 和中文注释解析错误
        import os
        env = os.environ.copy()
        env['PYTHONUTF8'] = '1'  # Python 3.7+ 强制 UTF-8 模式
        env['PYTHONIOENCODING'] = 'utf-8'  # 兼容旧版本

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,  # stderr 单独捕获，不再合并
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,  # 传递修改后的环境变量
        )

        # 倒计时线程
        stop_event = threading.Event()
        countdown_thread = threading.Thread(
            target=self._countdown,
            args=(self.run_time, stop_event),
            daemon=True,
        )
        countdown_thread.start()

        # stderr 实时打印线程（启动失败信息在 stderr）
        stderr_lines: list = []

        def _drain_stderr():
            for line in process.stderr:
                stderr_lines.append(line)
                stripped = line.strip()
                if stripped:
                    # 在倒计时行下方打印，加换行避免覆盖
                    print(f"\n  [locust] {stripped}", flush=True)

        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_thread.start()

        # stdout 收集
        stdout_lines: list = []
        for line in process.stdout:
            stdout_lines.append(line)

        process.wait()
        stderr_thread.join(timeout=3)
        stop_event.set()
        countdown_thread.join(timeout=2)
        print()  # 倒计时行换行

        # 诊断：进程异常退出时打印完整 stderr
        if process.returncode not in (0, None):
            logger.error(f"Locust 进程退出码: {process.returncode}")
            if stderr_lines:
                logger.error("── Locust 错误输出 ──")
                for line in stderr_lines:
                    stripped = line.rstrip()
                    if stripped:
                        logger.error(f"  {stripped}")
                logger.error("────────────────────")

        # 把 stdout + stderr 合并存到 process 上，供外部诊断
        process._stdout_lines = stdout_lines
        process._stderr_lines = stderr_lines
        return process

    def _countdown(self, total_seconds: int, stop_event: threading.Event) -> None:
        """在同一行显示倒计时"""
        start = time.time()
        while not stop_event.is_set():
            elapsed = int(time.time() - start)
            remaining = max(0, total_seconds - elapsed)
            bar_len = 30
            filled = int(bar_len * elapsed / total_seconds) if total_seconds > 0 else bar_len
            bar = "█" * filled + "░" * (bar_len - filled)
            print(
                f"\r  压测进度 [{bar}] "
                f"{elapsed}s / {total_seconds}s  "
                f"(剩余 {remaining}s)  ",
                end="",
                flush=True,
            )
            if remaining == 0:
                break
            time.sleep(1)

    @staticmethod
    def _detect_encoding(file_path: Path) -> str:
        """委托给公共 encoding_utils 模块处理"""
        return detect_encoding(file_path)

    @staticmethod
    def _parse_csv_summary(stats_csv: Path) -> dict:
        """
        解析 Locust CSV 统计文件，提取关键指标。
        返回聚合行（Type=Aggregated）的数据。

        兼容性：
          - 自动探测文件编码（兼容 Windows GBK / Linux UTF-8）
          - 兼容 utf-8-sig（带 BOM 的 UTF-8，Excel 导出常见）
          - 字段名容错：Locust 不同版本列名略有差异
        """
        summary = {}
        try:
            encoding = LocustRunner._detect_encoding(stats_csv)
            logger.debug(f"使用编码解析 CSV: {encoding}")

            with open(stats_csv, encoding=encoding, errors="replace", newline="") as f:
                reader = csv.DictReader(f)
                # 兼容不同版本的列名（有些版本首列叫 Type，有些叫 Name）
                for row in reader:
                    is_aggregated = (
                        row.get("Type", "").strip() == "Aggregated"
                        or row.get("Name", "").strip() == "Aggregated"
                    )
                    if not is_aggregated:
                        continue

                    def get(*keys, default="N/A"):
                        """按候选 key 列表取值，容忍列名变动"""
                        for k in keys:
                            v = row.get(k, "").strip()
                            if v:
                                return v
                        return default

                    summary = {
                        "total_requests": get("Request Count", "# requests"),
                        "failure_count": get("Failure Count", "# failures"),
                        "avg_response_ms": get("Average Response Time", "Average (ms)"),
                        "min_response_ms": get("Min Response Time", "Min (ms)"),
                        "max_response_ms": get("Max Response Time", "Max (ms)"),
                        "p50_ms": get("50%"),
                        "p90_ms": get("90%"),
                        "p95_ms": get("95%"),
                        "p99_ms": get("99%"),
                        "rps": get("Requests/s", "req/s"),
                        "failures_per_s": get("Failures/s", "fail/s"),
                    }
                    break

        except Exception as e:
            logger.warning(f"解析 CSV 失败: {e}")
        return summary

    def _print_run_plan(self, locust_file: Path, report_html: Path) -> None:
        logger.info("")
        logger.info("─" * 55)
        logger.info("  Locust 压测配置")
        logger.info("─" * 55)
        logger.info(f"  脚本文件  : {locust_file.name}")
        logger.info(f"  压测目标  : {self.gateway_host}")
        logger.info(f"  并发用户  : {self.users}")
        logger.info(f"  加压速率  : {self.spawn_rate} 用户/秒")
        logger.info(f"  持续时长  : {self.run_time} 秒")
        logger.info(f"  报告输出  : {report_html}")
        logger.info("─" * 55)
        logger.info("  开始压测，请稍候...")

    def _print_result(self, result: RunResult) -> None:
        status = "✅ 压测完成" if result.success else "⚠️  压测完成（含失败请求）"
        s = result.summary

        logger.info("")
        logger.info("═" * 55)
        logger.info(f"  {status}")
        logger.info("═" * 55)

        if s:
            total = s.get("total_requests", "N/A")
            failures = s.get("failure_count", "N/A")
            rps = s.get("rps", "N/A")
            avg = s.get("avg_response_ms", "N/A")
            p90 = s.get("p90_ms", "N/A")
            p99 = s.get("p99_ms", "N/A")
            fail_rate = "N/A"
            try:
                fail_rate = (
                    f"{int(failures) / int(total) * 100:.2f}%" if int(total) > 0 else "0.00%"
                )
            except Exception:
                pass

            logger.info(f"  总请求数    : {total}")
            logger.info(f"  失败请求数  : {failures}  ({fail_rate})")
            logger.info(f"  RPS         : {rps} 次/秒")
            logger.info(f"  平均响应时间: {avg} ms")
            logger.info(f"  P90 响应时间: {p90} ms")
            logger.info(f"  P99 响应时间: {p99} ms")
        else:
            logger.info("  （未能解析统计数据，请查看 HTML 报告）")

        logger.info("─" * 55)
        if result.report_html and result.report_html.exists():
            logger.info(f"  📊 Locust 原始报告 : {result.report_html}")
        if result.beauty_report and result.beauty_report.exists():
            logger.info(f"  ✨ 美化 HTML 报告   : {result.beauty_report}")
        if result.report_csv_dir:
            logger.info(f"  📁 CSV 数据        : {result.report_csv_dir}")
        failure_reports = (
            list(result.report_csv_dir.glob("failure_report_*.json"))
            if result.report_csv_dir
            else []
        )
        if failure_reports:
            latest = sorted(failure_reports)[-1]
            logger.info(f"  📄 失败详情 JSON   : {latest}")
        logger.info("═" * 55)

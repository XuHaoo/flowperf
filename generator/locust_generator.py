# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : locust_generator.py
# @Software: PyCharm

from datetime import datetime
from parser.har_parser import ApiEntry
from pathlib import Path
from typing import Dict, List, Optional

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from config import settings
from utils.file_utils import ensure_dir, timestamped_filename
from utils.logger import get_logger

logger = get_logger(__name__)

TEMPLATE_DIR = Path(__file__).parent / "templates"
LOCUST_TEMPLATE_NAME = "locustfile.py.jinja2"


class LocustGenerator:
    def __init__(
        self,
        output_dir: Optional[Path] = None,
        gateway_host: str = settings.GATEWAY_HOST,
        wait_min: float = 0.3,
        wait_max: float = 0.8,
        use_think_time: bool = True,  # True=模拟真实用户，False=纯压测
        locust_users: int = settings.LOCUST_USERS,
        locust_spawn_rate: int = 20,  # ← 新增重点：默认每秒启动20个用户
        locust_run_time: int = settings.LOCUST_RUN_TIME,
        weight_strategy: str = "mixed",  # "uniform"=统一权重1 | "mixed"=混合权重1-3
        enable_biz_error_check: bool = settings.ENABLE_BIZ_ERROR_CHECK,
        enable_detailed_failure_log: bool = settings.ENABLE_DETAILED_FAILURE_LOG,
        request_timeout: int = settings.REQUEST_TIMEOUT,
        connection_pool_size: int = None,
    ):
        self.output_dir = output_dir or settings.LOCUST_OUTPUT_DIR
        self.gateway_host = gateway_host
        self.wait_min = wait_min
        self.wait_max = wait_max
        self.use_think_time = use_think_time
        self.locust_users = locust_users
        self.locust_spawn_rate = locust_spawn_rate  # 每秒启动的用户数
        self.locust_run_time = locust_run_time
        self.weight_strategy = weight_strategy  # 权重策略
        self.enable_biz_error_check = enable_biz_error_check
        self.enable_detailed_failure_log = enable_detailed_failure_log
        self.request_timeout = request_timeout
        # 动态调整连接池大小：max(users, 50)
        self.connection_pool_size = connection_pool_size or max(locust_users, 50)

        self._jinja_env = Environment(
            loader=FileSystemLoader(str(TEMPLATE_DIR)),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def generate(
        self,
        headers: Dict[str, str],
        api_entries: List[ApiEntry],
        har_file_path: str | Path = "",
        output_path: Optional[Path] = None,
    ) -> Path:
        if not api_entries:
            raise ValueError("接口列表为空，无法生成 Locust 脚本")

        ensure_dir(self.output_dir)

        if output_path is None:
            filename = timestamped_filename("locustfile", ".py")
            output_path = self.output_dir / filename

        logger.info("正在渲染 Locust 压测脚本...")
        script_content = self._render(headers, api_entries, har_file_path, output_path.name)

        output_path.write_text(script_content, encoding="utf-8")
        self._save_name_url_map(api_entries, output_path)
        self._print_summary(output_path, api_entries)
        return output_path

    def _render(
        self,
        headers: Dict,
        api_entries: List[ApiEntry],
        har_file_path: str | Path,
        output_filename: str,
    ) -> str:
        template = self._jinja_env.get_template(LOCUST_TEMPLATE_NAME)
        return template.render(
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            har_file=str(har_file_path),
            output_filename=output_filename,
            gateway_host=self.gateway_host,
            headers=self._sanitize_headers(headers),
            tasks=api_entries,
            wait_min=self.wait_min,
            wait_max=self.wait_max,
            use_think_time=self.use_think_time,
            locust_users=self.locust_users,
            locust_spawn_rate=self.locust_spawn_rate,  # 传入模板（可在注释中使用）
            locust_run_time=self.locust_run_time,
            perf_login_api=settings.PERF_LOGIN_API,
            weight_strategy=self.weight_strategy,  # 传递权重策略到模板
            enable_biz_error_check=self.enable_biz_error_check,
            enable_detailed_failure_log=self.enable_detailed_failure_log,
            request_timeout=self.request_timeout,
            connection_pool_size=self.connection_pool_size,
        )

    @staticmethod
    def _sanitize_headers(headers: Dict[str, str]) -> Dict[str, str]:
        return {k: repr(str(v))[1:-1] for k, v in headers.items()}

    def _save_name_url_map(self, api_entries: List[ApiEntry], output_path: Path):
        import json

        name_url_map = {
            e.name: {
                "url": f"{e.host}{e.full_path}",
                "method": e.method,
                "har_status": e.har_status,
            }
            for e in api_entries
        }
        map_path = output_path.with_name(output_path.stem + "_name_url_map.json")
        map_path.write_text(
            json.dumps(name_url_map, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _print_summary(self, output_path: Path, api_entries: List[ApiEntry]):
        logger.info("=" * 75)
        logger.info("✅ Locust 压测脚本生成成功！")
        logger.info("=" * 75)
        logger.info(f"📁 文件路径   : {output_path}")
        logger.info(f"🔢 接口数量   : {len(api_entries)} 个")
        logger.info(f"👥 并发用户   : {self.locust_users} 个")
        logger.info(f"⚡ 启动速度   : 每秒 {self.locust_spawn_rate} 个用户")
        logger.info(f"⏱️  等待时间   : {self.wait_min}~{self.wait_max}s")
        logger.info(
            f"⚖️  权重策略   : {'统一权重(1)' if self.weight_strategy == 'uniform' else '混合权重(1-3)'}"
        )
        logger.info("-" * 75)
        logger.info("🚀 推荐运行命令：")
        logger.info(f"  # 1. Web UI 模式（推荐先调试）")
        logger.info(f"    locust -f {output_path}")
        logger.info(f"")
        logger.info(f"  # 2. 基准压测（1秒启动{self.locust_spawn_rate}个用户）")
        logger.info(
            f"    locust -f {output_path} --headless -u {self.locust_users} -r {self.locust_spawn_rate} -t 60s --reset-stats"
        )
        logger.info(f"")
        logger.info(f"  # 3. 高压测（快速起满）")
        logger.info(f"    locust -f {output_path} --headless -u 50 -r 30 -t 2m")
        logger.info("=" * 75)

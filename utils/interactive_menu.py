# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : interactive_menu.py
# @Software: PyCharm

"""
utils/interactive_menu.py

交互式启动菜单（优化版）
重点优化：加压速率默认等于并发用户数（1秒内启动全部用户）
"""

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class MenuResult:
    """用户交互选择的结果，传递给 run.py 主流程"""

    mode: str  # "record" | "existing_har" | "production_analysis" | "portal_analysis"
    target: str = "backend"  # "backend" | "portal"
    portal_env: str = "uat"  # "uat" | "prod" (仅 portal 模式)
    portal_need_login: bool = False  # 门户网站是否需要登录
    record_wait_seconds: int = 60  # 手动录制等待时长（秒）
    har_path: Optional[Path] = None  # 已有 HAR 路径
    users: int = 10  # 并发用户数
    spawn_rate: int = 10  # 每秒加压速率（默认与 users 一致）
    run_time: int = 60  # 压测时长（秒）
    skip_run: bool = False  # 是否跳过压测
    # 智能点击相关
    auto_click_mode: str = "manual"  # "manual" | "smart" | "hybrid"
    # 生产监控分析相关
    analysis_hours: int = 24  # 分析时间范围（小时）
    analysis_services: Optional[str] = None  # 分析的服务列表（逗号分隔）
    analysis_start_time: Optional[str] = None  # 手动指定开始时间（YYYY-MM-DD HH:MM）
    analysis_end_time: Optional[str] = None  # 手动指定结束时间（YYYY-MM-DD HH:MM）


class InteractiveMenu:

    W = 56  # 显示宽度
    _LAST_RUN_FILE = Path(__file__).parent.parent / ".last_run.json"

    def __init__(self):
        from config import settings

        self._settings = settings
        self._last = self._load_last_run()

    def _load_last_run(self) -> dict:
        try:
            if self._LAST_RUN_FILE.exists():
                return json.loads(self._LAST_RUN_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save_last_run(self, result: MenuResult) -> None:
        try:
            data = {
                "record_wait_seconds": result.record_wait_seconds,
                "users": result.users,
                "spawn_rate": result.spawn_rate,
                "run_time": result.run_time,
            }
            self._LAST_RUN_FILE.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def run(self) -> MenuResult:
        self._banner()
        result = MenuResult(mode="record")

        # Step 1：选择模式
        self._section("选择模式")
        print("  1. 自动登录后手动录制接口")
        print("  2. 使用已有 HAR 文件生成脚本")
        print("  3. 生产监控分析（不执行压测）")
        print("  4. 门户网站智能点击分析")
        print()
        mode_choice = self._pick("请选择", [1, 2, 3, 4], default=1)

        if mode_choice == 4:
            # 门户网站分析模式
            result.mode = "portal_analysis"
            result.target = "portal"

            # Step 1.1: 选择环境
            print()
            print("  选择环境：")
            print("  1. UAT 环境 (https://uat.example.com/)")
            print("  2. PROD 环境 (https://www.example.com/)")
            print()
            env_choice = self._pick("请选择", [1, 2], default=1)
            result.portal_env = "uat" if env_choice == 1 else "prod"

            # Step 1.2: 是否需要登录
            print()
            print("  是否需要登录：")
            print("  1. 不登录（仅扫描公开页面）")
            print("  2. 登录后扫描（访问更多页面）")
            print()
            login_choice = self._pick("请选择", [1, 2], default=1)
            result.portal_need_login = (login_choice == 2)

            # Step 1.3: 智能点击模式
            print()
            print("  智能点击模式：")
            print("  1. 纯智能点击（推荐，无需手动操作）")
            print("  2. 智能点击 + 手动补充（自动点击后可继续手动操作）")
            print("  3. 学习模式（人工点击，系统学习模式）")
            print()
            click_mode = self._pick("请选择", [1, 2, 3], default=1)

            if click_mode == 1:
                result.auto_click_mode = "smart"
                result.record_wait_seconds = 0
            elif click_mode == 2:
                result.auto_click_mode = "hybrid"
                result.record_wait_seconds = self._input_int(
                    "智能点击完成后手动补充时长（秒）",
                    default=30,
                    min_val=10,
                    max_val=600,
                )
            else:  # 学习模式
                result.auto_click_mode = "learn"
                result.record_wait_seconds = self._input_int(
                    "学习模式录制时长（秒）",
                    default=60,
                    min_val=30,
                    max_val=600,
                )

            result.skip_run = True  # 门户模式不执行压测

            # 配置确认
            self._print_summary(result)
            if not self._confirm("确认以上配置，开始执行", default=True):
                print("\n  已取消。\n")
                sys.exit(0)

            return result

        if mode_choice == 1:
            result.mode = "record"

            # 选择录制模式
            print()
            print("  录制模式：")
            print("  1. 纯手动录制（登录后手动点击菜单）")
            print("  2. 智能点击 + 手动补充（自动点击菜单后可继续手动操作）")
            print("  3. 纯智能点击（自动点击所有菜单，无需手动操作）")
            print()
            click_mode = self._pick("请选择", [1, 2, 3], default=1)

            if click_mode == 1:
                result.auto_click_mode = "manual"
                result.record_wait_seconds = self._input_int(
                    "登录成功后手动录制时长（秒）",
                    default=self._last.get("record_wait_seconds", self._settings.RECORD_WAIT_SECONDS),
                    min_val=10,
                    max_val=600,
                )
            elif click_mode == 2:
                result.auto_click_mode = "hybrid"
                result.record_wait_seconds = self._input_int(
                    "智能点击完成后手动补充时长（秒）",
                    default=30,
                    min_val=10,
                    max_val=600,
                )
            else:
                result.auto_click_mode = "smart"
                result.record_wait_seconds = 0  # 纯智能模式不需要等待
        elif mode_choice == 2:
            result.mode = "existing_har"
            result.har_path = self._pick_har()
        else:
            # 生产监控分析模式
            result.mode = "production_analysis"
            result.skip_run = True  # 不执行压测

            self._section("生产监控分析配置")

            # 选择时间范围方式
            print("  时间范围设置：")
            print("  1. 最近 N 小时（自动计算）")
            print("  2. 手动输入时间范围（精确到分钟）")
            print()
            time_mode = self._pick("请选择", [1, 2], default=1)

            if time_mode == 1:
                # 自动计算最近N小时
                result.analysis_hours = self._input_int(
                    "分析时间范围（小时）",
                    default=24,
                    min_val=1,
                    max_val=168,  # 最多7天
                )
            else:
                # 手动输入时间范围
                print()
                print("  请输入时间范围（格式：YYYY-MM-DD HH:MM）")
                print("  支持跨天查询，例如：")
                print("    开始时间: 2026-05-22 18:00")
                print("    结束时间: 2026-05-23 09:30")
                print()
                result.analysis_start_time = self._input_datetime("  开始时间")
                result.analysis_end_time = self._input_datetime("  结束时间")

                # 验证时间范围
                from datetime import datetime

                start = datetime.strptime(result.analysis_start_time, "%Y-%m-%d %H:%M")
                end = datetime.strptime(result.analysis_end_time, "%Y-%m-%d %H:%M")
                if end <= start:
                    print("  ❌ 结束时间必须晚于开始时间，请重新输入")
                    result.analysis_end_time = self._input_datetime("  结束时间")
                    end = datetime.strptime(result.analysis_end_time, "%Y-%m-%d %H:%M")
                    while end <= start:
                        print("  ❌ 结束时间必须晚于开始时间，请重新输入")
                        result.analysis_end_time = self._input_datetime("  结束时间")
                        end = datetime.strptime(result.analysis_end_time, "%Y-%m-%d %H:%M")

                result.analysis_hours = 0  # 标记为手动输入模式

            print()
            print("  指定要分析的服务（可选）：")
            print("  - 直接回车：分析所有服务")
            print("  - 输入服务名：多个服务用逗号分隔")
            print()
            services_input = input("  服务列表 [所有服务]: ").strip()
            result.analysis_services = services_input if services_input else None

            # 生产监控分析模式不需要压测配置，直接跳到确认
            self._print_summary(result)
            if not self._confirm("确认以上配置，开始分析", default=True):
                print("\n  已取消。\n")
                sys.exit(0)
            return result

        # Step 2：压测配置（仅在非生产监控分析模式下）
        self._section("压测配置")
        run_now = self._confirm("完成后立即执行压测", default=True)

        if run_now:
            # 并发用户数
            result.users = self._input_int(
                "并发用户数",
                default=self._last.get("users", self._settings.LOCUST_USERS),
                min_val=1,
                max_val=10000,
            )

            # 【重点优化】加压速率默认等于并发用户数（1秒内起满）
            default_spawn_rate = self._last.get("spawn_rate", result.users)

            result.spawn_rate = self._input_int(
                "每秒新增用户数（加压速率）",
                default=default_spawn_rate,
                min_val=1,
                max_val=result.users * 2,  # 允许稍微快一点
            )

            result.run_time = self._input_int(
                "压测持续时长（秒）",
                default=self._last.get("run_time", self._settings.LOCUST_RUN_TIME),
                min_val=10,
                max_val=3600,
            )
            result.skip_run = False
        else:
            result.skip_run = True

        # Step 3：配置确认
        self._print_summary(result)
        if not self._confirm("确认以上配置，开始执行", default=True):
            print("\n  已取消。\n")
            sys.exit(0)

        self._save_last_run(result)
        return result

    # ── 选择已有 HAR 文件 ─────────────────────────────────────
    def _pick_har(self) -> Path:
        candidates: list = []
        for search_dir in (self._settings.HAR_OUTPUT_DIR, self._settings.HAR_ARCHIVE_DIR):
            if search_dir.exists():
                candidates.extend(search_dir.rglob("*.har"))

        files = sorted(candidates, key=os.path.getmtime, reverse=True)

        self._section("选择 HAR 文件")

        if files:
            show = files[:10]
            for i, f in enumerate(show, 1):
                import datetime

                dt = datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d %H:%M")
                size = f.stat().st_size / 1024
                print(f"  {i}. {f.name:<42} {size:>6.1f} KB  {dt}")
            manual_idx = len(show) + 1
            print(f"  {manual_idx}. 手动输入路径")
            print()
            choice = self._pick("请选择", list(range(1, manual_idx + 1)), default=1)
            if choice < manual_idx:
                return show[choice - 1]

        # 手动输入路径
        while True:
            raw = input("  请输入 HAR 文件完整路径: ").strip().strip('"').strip("'")
            p = Path(raw)
            if p.exists() and p.suffix.lower() == ".har":
                return p
            print("  ❌ 路径不存在或不是 .har 文件，请重新输入")

    # ── 通用输入方法 ──────────────────────────────────────────
    def _input_int(self, prompt: str, default: int, min_val: int, max_val: int) -> int:
        while True:
            try:
                raw = input(f"  {prompt} [{default}]: ").strip()
                if not raw:
                    return default
                v = int(raw)
                if min_val <= v <= max_val:
                    return v
                print(f"  ❌ 请输入 {min_val}~{max_val} 之间的整数")
            except ValueError:
                print("  ❌ 请输入有效整数")
            except (EOFError, KeyboardInterrupt):
                return default

    def _input_datetime(self, prompt: str) -> str:
        """输入日期时间，格式：YYYY-MM-DD HH:MM"""
        from datetime import datetime

        while True:
            try:
                raw = input(f"{prompt} [YYYY-MM-DD HH:MM]: ").strip()
                if not raw:
                    print("  ❌ 时间不能为空")
                    continue
                # 验证格式
                datetime.strptime(raw, "%Y-%m-%d %H:%M")
                return raw
            except ValueError:
                print("  ❌ 格式错误，请使用 YYYY-MM-DD HH:MM 格式（例如：2026-05-23 10:30）")
            except (EOFError, KeyboardInterrupt):
                print("\n  已取消。\n")
                sys.exit(0)

    def _pick(self, prompt: str, choices: list, default: int) -> int:
        while True:
            try:
                raw = input(f"  {prompt} [{default}]: ").strip()
                if not raw:
                    return default
                v = int(raw)
                if v in choices:
                    return v
                print(f"  ❌ 请输入有效选项")
            except ValueError:
                print("  ❌ 请输入有效数字")
            except (EOFError, KeyboardInterrupt):
                return default

    def _confirm(self, prompt: str, default: bool = True) -> bool:
        hint = "Y/n" if default else "y/N"
        try:
            raw = input(f"  {prompt}？[{hint}]: ").strip().lower()
            if not raw:
                return default
            return raw in ("y", "yes", "是")
        except (EOFError, KeyboardInterrupt):
            return default

    # ── 显示方法 ──────────────────────────────────────────────
    def _banner(self):
        print()
        print("  ╔" + "═" * (self.W - 2) + "╗")
        print("  ║" + "  flowperf  自动化性能测试工具  ".center(self.W - 2) + "║")
        print("  ╚" + "═" * (self.W - 2) + "╝")
        print()

    def _section(self, title: str):
        print(f"\n  ── {title} " + "─" * max(0, self.W - len(title) - 6))

    def _print_summary(self, r: MenuResult):
        self._section("配置确认")
        if r.mode == "portal_analysis":
            print(f"  模式          : 门户网站智能点击分析")
            print(f"  目标网站      : 门户网站")
            print(f"  环境          : {r.portal_env.upper()}")
            print(f"  是否登录      : {'是' if r.portal_need_login else '否（仅扫描公开页面）'}")
            print(f"  智能点击模式  : {'纯智能点击' if r.auto_click_mode == 'smart' else '智能点击 + 手动补充'}")
            if r.auto_click_mode == "hybrid":
                print(f"  手动补充时长  : {r.record_wait_seconds} 秒")
        elif r.mode == "record":
            print(f"  模式          : 自动登录 + 手动录制")
            print(f"  录制时长      : {r.record_wait_seconds} 秒")
        elif r.mode == "existing_har":
            print(f"  模式          : 使用已有 HAR")
            print(f"  HAR 文件      : {r.har_path.name if r.har_path else '-'}")
        elif r.mode == "production_analysis":
            print(f"  模式          : 生产监控分析")
            if r.analysis_hours > 0:
                print(f"  分析时间范围  : 最近 {r.analysis_hours} 小时")
            else:
                print(f"  分析时间范围  : {r.analysis_start_time} ~ {r.analysis_end_time}")
            print(f"  分析服务      : {r.analysis_services or '所有服务'}")

        if not r.skip_run:
            print(f"  并发用户      : {r.users} 个")
            print(f"  加压速率      : {r.spawn_rate} 用户/秒  ← 1秒内启动")
            print(f"  压测时长      : {r.run_time} 秒")
        elif r.mode != "production_analysis":
            print(f"  压测执行      : 仅生成脚本（跳过压测）")
        print()


if __name__ == "__main__":
    # 测试用
    InteractiveMenu().run()

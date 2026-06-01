# -*- coding: utf-8 -*-
# @Time    : 2026/05/22
# @Author  : xuhaoo
# @File    : progress.py
# @Software: PyCharm

"""
进度条和友好提示工具
提供统一的进度显示和用户提示功能
"""

import sys
import time
from datetime import datetime
from typing import Callable, Optional


class ProgressBar:
    """进度条工具类"""

    def __init__(
        self,
        total: int,
        desc: str = "",
        bar_length: int = 50,
        show_percentage: bool = True,
        show_count: bool = True,
        show_time: bool = True,
    ):
        """
        初始化进度条

        Args:
            total: 总步骤数
            desc: 描述文本
            bar_length: 进度条长度
            show_percentage: 是否显示百分比
            show_count: 是否显示计数
            show_time: 是否显示耗时
        """
        self.total = total
        self.desc = desc
        self.bar_length = bar_length
        self.show_percentage = show_percentage
        self.show_count = show_count
        self.show_time = show_time
        self.current = 0
        self.start_time = time.time()
        self._last_print_time = 0

    def update(self, n: int = 1, desc: Optional[str] = None):
        """
        更新进度

        Args:
            n: 增加的步骤数
            desc: 更新描述文本
        """
        self.current += n
        if desc:
            self.desc = desc
        self._render()

    def set_description(self, desc: str):
        """设置描述文本"""
        self.desc = desc
        self._render()

    def _render(self):
        """渲染进度条"""
        # 避免过于频繁的刷新（最多每 0.1 秒刷新一次）
        current_time = time.time()
        if current_time - self._last_print_time < 0.1 and self.current < self.total:
            return
        self._last_print_time = current_time

        # 计算进度
        progress = min(self.current / self.total, 1.0) if self.total > 0 else 0
        filled_length = int(self.bar_length * progress)

        # 构建进度条
        bar = "=" * filled_length + "-" * (self.bar_length - filled_length)

        # 构建显示文本
        parts = []

        if self.desc:
            parts.append(self.desc)

        parts.append(f"[{bar}]")

        if self.show_percentage:
            parts.append(f"{progress * 100:.1f}%")

        if self.show_count:
            parts.append(f"{self.current}/{self.total}")

        if self.show_time:
            elapsed = time.time() - self.start_time
            if self.current > 0 and self.current < self.total:
                eta = elapsed / self.current * (self.total - self.current)
                parts.append(f"ETA: {self._format_time(eta)}")
            else:
                parts.append(f"Time: {self._format_time(elapsed)}")

        # 输出（使用 \r 实现同行刷新）
        line = " ".join(parts)
        sys.stdout.write(f"\r{line}")
        sys.stdout.flush()

        # 完成时换行
        if self.current >= self.total:
            sys.stdout.write("\n")
            sys.stdout.flush()

    def _format_time(self, seconds: float) -> str:
        """格式化时间"""
        if seconds < 60:
            return f"{seconds:.1f}s"
        elif seconds < 3600:
            minutes = int(seconds / 60)
            secs = int(seconds % 60)
            return f"{minutes}m{secs}s"
        else:
            hours = int(seconds / 3600)
            minutes = int((seconds % 3600) / 60)
            return f"{hours}h{minutes}m"

    def close(self):
        """关闭进度条"""
        if self.current < self.total:
            self.current = self.total
            self._render()


class Spinner:
    """旋转加载指示器"""

    FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    FRAMES_ASCII = ["|", "/", "-", "\\"]

    def __init__(self, desc: str = "Loading", use_ascii: bool = False):
        """
        初始化旋转指示器

        Args:
            desc: 描述文本
            use_ascii: 是否使用 ASCII 字符（Windows 兼容）
        """
        self.desc = desc
        self.frames = self.FRAMES_ASCII if use_ascii else self.FRAMES
        self.current_frame = 0
        self.running = False
        self.start_time = time.time()

    def start(self):
        """开始显示"""
        self.running = True
        self.start_time = time.time()
        self._render()

    def update(self, desc: Optional[str] = None):
        """更新描述"""
        if desc:
            self.desc = desc
        if self.running:
            self._render()

    def _render(self):
        """渲染旋转指示器"""
        frame = self.frames[self.current_frame % len(self.frames)]
        elapsed = time.time() - self.start_time
        sys.stdout.write(f"\r{frame} {self.desc} ({elapsed:.1f}s)")
        sys.stdout.flush()
        self.current_frame += 1

    def stop(self, final_message: Optional[str] = None):
        """停止显示"""
        self.running = False
        if final_message:
            sys.stdout.write(f"\r{final_message}\n")
        else:
            sys.stdout.write("\r" + " " * 80 + "\r")  # 清除行
        sys.stdout.flush()


class StepProgress:
    """步骤式进度显示"""

    def __init__(self, total_steps: int, desc: str = ""):
        """
        初始化步骤进度

        Args:
            total_steps: 总步骤数
            desc: 总体描述
        """
        self.total_steps = total_steps
        self.desc = desc
        self.current_step = 0
        self.start_time = time.time()

    def start_step(self, step_desc: str):
        """
        开始一个步骤

        Args:
            step_desc: 步骤描述
        """
        self.current_step += 1
        prefix = f"[{self.current_step}/{self.total_steps}]"
        print(f"\n{prefix} {step_desc}...")

    def finish_step(self, message: str = "完成", success: bool = True):
        """
        完成当前步骤

        Args:
            message: 完成消息
            success: 是否成功
        """
        status = "[OK]" if success else "[FAIL]"
        print(f"  {status} {message}")

    def finish(self, message: str = "所有步骤完成"):
        """完成所有步骤"""
        elapsed = time.time() - self.start_time
        print(f"\n{message} (耗时: {elapsed:.2f}s)")


def print_info(message: str):
    """打印信息"""
    print(f"[INFO] {message}")


def print_success(message: str):
    """打印成功消息"""
    print(f"[OK] {message}")


def print_warning(message: str):
    """打印警告消息"""
    print(f"[WARNING] {message}")


def print_error(message: str):
    """打印错误消息"""
    print(f"[ERROR] {message}")


def print_section(title: str, width: int = 60):
    """打印分隔标题"""
    print(f"\n{'=' * width}")
    print(f"{title}")
    print(f"{'=' * width}\n")


def confirm(message: str, default: bool = True) -> bool:
    """
    确认提示

    Args:
        message: 提示消息
        default: 默认值

    Returns:
        bool: 用户选择
    """
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        response = input(f"{message} {suffix}: ").strip().lower()
        if not response:
            return default
        if response in ["y", "yes"]:
            return True
        if response in ["n", "no"]:
            return False
        print("请输入 y 或 n")


def select_option(prompt: str, options: list, default: int = 0) -> int:
    """
    选项选择

    Args:
        prompt: 提示消息
        options: 选项列表
        default: 默认选项索引

    Returns:
        int: 选择的索引
    """
    print(f"\n{prompt}")
    for i, option in enumerate(options, 1):
        marker = "*" if i - 1 == default else " "
        print(f"  {marker} {i}. {option}")

    while True:
        response = input(f"\n请选择 (1-{len(options)}) [默认: {default + 1}]: ").strip()
        if not response:
            return default
        try:
            choice = int(response) - 1
            if 0 <= choice < len(options):
                return choice
            print(f"请输入 1 到 {len(options)} 之间的数字")
        except ValueError:
            print("请输入有效的数字")


def with_progress(
    items: list,
    process_func: Callable,
    desc: str = "Processing",
    show_items: bool = False,
):
    """
    带进度条的批量处理

    Args:
        items: 要处理的项目列表
        process_func: 处理函数
        desc: 描述
        show_items: 是否显示当前处理的项目

    Returns:
        list: 处理结果列表
    """
    results = []
    progress = ProgressBar(total=len(items), desc=desc)

    for i, item in enumerate(items):
        if show_items:
            item_desc = f"{desc}: {item}"
            progress.set_description(item_desc)

        result = process_func(item)
        results.append(result)
        progress.update(1)

    progress.close()
    return results


def show_summary(title: str, items: dict, width: int = 60):
    """
    显示摘要信息

    Args:
        title: 标题
        items: 项目字典 {key: value}
        width: 宽度
    """
    print(f"\n{'=' * width}")
    print(f"{title}")
    print(f"{'=' * width}")

    max_key_length = max(len(str(k)) for k in items.keys()) if items else 0

    for key, value in items.items():
        padding = " " * (max_key_length - len(str(key)))
        print(f"  {key}:{padding} {value}")

    print(f"{'=' * width}\n")


# 示例用法
if __name__ == "__main__":
    # 示例 1: 进度条
    print_section("示例 1: 进度条")
    progress = ProgressBar(total=100, desc="下载文件")
    for i in range(100):
        time.sleep(0.02)
        progress.update(1)
    progress.close()

    # 示例 2: 旋转指示器
    print_section("示例 2: 旋转指示器")
    spinner = Spinner("正在处理", use_ascii=True)
    spinner.start()
    for i in range(20):
        time.sleep(0.1)
        spinner.update()
    spinner.stop("[OK] 处理完成")

    # 示例 3: 步骤进度
    print_section("示例 3: 步骤进度")
    steps = StepProgress(total_steps=3, desc="部署流程")
    steps.start_step("准备环境")
    time.sleep(0.5)
    steps.finish_step("环境准备完成")

    steps.start_step("构建项目")
    time.sleep(0.5)
    steps.finish_step("构建成功")

    steps.start_step("部署服务")
    time.sleep(0.5)
    steps.finish_step("部署完成")

    steps.finish()

    # 示例 4: 确认提示
    print_section("示例 4: 确认提示")
    # if confirm("是否继续"):
    #     print_success("用户选择继续")
    # else:
    #     print_warning("用户取消操作")

    # 示例 5: 选项选择
    print_section("示例 5: 选项选择")
    # options = ["开发环境", "测试环境", "生产环境"]
    # choice = select_option("请选择环境", options, default=1)
    # print_info(f"选择了: {options[choice]}")

    # 示例 6: 摘要显示
    print_section("示例 6: 摘要显示")
    summary = {
        "总请求数": "10000",
        "成功率": "99.5%",
        "平均响应时间": "150ms",
        "最大响应时间": "2000ms",
    }
    show_summary("测试结果摘要", summary)

#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2026/05/22
# @Author  : xuhaoo
# @File    : validate_config.py
# @Software: PyCharm

"""
配置验证命令行工具
用于验证项目配置是否正确
"""

import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import settings
from config.config_validator import ConfigValidator, validate_config


def collect_config() -> dict:
    """收集当前配置"""
    config = {
        "CURRENT_ENV": settings.CURRENT_ENV,
        "GATEWAY_HOST": getattr(settings, "GATEWAY_HOST", None),
        "GRAFANA_URL": getattr(settings, "GRAFANA_URL", None),
        "SKYWALKING_OAP_URL": getattr(settings, "SKYWALKING_OAP_URL", None),
        "DB_HOST": getattr(settings, "DB_HOST", None),
        "DB_PORT": getattr(settings, "DB_PORT", None),
        "DB_USER": getattr(settings, "DB_USER", None),
        "DB_PASSWORD": getattr(settings, "DB_PASSWORD", None),
        "DB_NAME": getattr(settings, "DB_NAME", None),
        "LOCUST_USERS": getattr(settings, "LOCUST_USERS", None),
        "LOCUST_SPAWN_RATE": getattr(settings, "LOCUST_SPAWN_RATE", None),
        "LOCUST_RUN_TIME": getattr(settings, "LOCUST_RUN_TIME", None),
        "LOCUST_OUTPUT_DIR": str(getattr(settings, "LOCUST_OUTPUT_DIR", None)),
        "WAIT_MIN": getattr(settings, "WAIT_MIN", None),
        "WAIT_MAX": getattr(settings, "WAIT_MAX", None),
        "ENABLE_GRAFANA_MONITORING": getattr(settings, "ENABLE_GRAFANA_MONITORING", False),
        "ENABLE_SKYWALKING_MONITORING": getattr(settings, "ENABLE_SKYWALKING_MONITORING", False),
    }
    return config


def main():
    """主函数"""
    # 设置 UTF-8 输出（Windows 兼容）
    if sys.platform == "win32":
        import io

        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    print("=" * 60)
    print("flowperf 配置验证工具")
    print("=" * 60)
    print()

    # 显示当前环境
    print(f"当前环境: {settings.CURRENT_ENV}")
    print()

    # 收集配置
    config = collect_config()

    # 验证配置
    passed, summary = validate_config(config, strict=False)

    # 显示验证结果
    print(summary)

    # 返回退出码
    if passed:
        print("[OK] 配置验证通过，可以开始使用！")
        sys.exit(0)
    else:
        print("[ERROR] 配置验证失败，请修复上述错误后重试")
        sys.exit(1)


if __name__ == "__main__":
    main()

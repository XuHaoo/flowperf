# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : env_switch_demo.py
# @Software: PyCharm

"""
环境切换示例
演示如何在代码中切换环境
"""
from config import settings
from config.env_loader import config_loader, get_env, set_env


def print_current_config():
    """打印当前配置"""
    print(f"\n当前环境: {get_env().upper()}")
    print(f"配置文件: {config_loader.get_env_file_path()}")
    print(f"网关地址: {settings.GATEWAY_HOST}")
    print(f"并发用户数: {settings.LOCUST_USERS}")
    print(f"运行时间: {settings.LOCUST_RUN_TIME}秒")
    print(f"Grafana监控: {'启用' if settings.ENABLE_GRAFANA_MONITORING else '禁用'}")


def main():
    print("=" * 60)
    print("环境切换示例")
    print("=" * 60)

    # 显示初始环境
    print("\n1. 初始环境配置:")
    print_current_config()

    # 切换到开发环境
    print("\n" + "=" * 60)
    print("2. 切换到开发环境 (dev)")
    print("=" * 60)
    set_env("dev")
    print_current_config()

    # 切换到UAT环境
    print("\n" + "=" * 60)
    print("3. 切换到UAT环境 (uat)")
    print("=" * 60)
    set_env("uat")
    print_current_config()

    # 切换到生产环境
    print("\n" + "=" * 60)
    print("4. 切换到生产环境 (prod)")
    print("=" * 60)
    set_env("prod")
    print_current_config()

    # 显示所有配置
    print("\n" + "=" * 60)
    print("5. 显示所有配置（敏感信息已遮蔽）")
    print("=" * 60)
    config_loader.print_config(mask_sensitive=True)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : hot_reload_demo.py
# @Software: PyCharm

"""
配置热加载示例
演示如何使用配置热加载功能
"""
import time

from config import settings
from config.env_loader import config_loader, start_hot_reload, stop_hot_reload


def on_config_changed():
    """配置变更回调函数"""
    print("\n" + "=" * 60)
    print("检测到配置变更！")
    print(f"当前环境: {settings.CURRENT_ENV}")
    print(f"并发用户数: {settings.LOCUST_USERS}")
    print(f"运行时间: {settings.LOCUST_RUN_TIME}秒")
    print(f"网关地址: {settings.GATEWAY_HOST}")
    print("=" * 60 + "\n")


def main():
    print("配置热加载示例")
    print("=" * 60)

    # 显示初始配置
    print(f"\n初始配置:")
    print(f"  环境: {settings.CURRENT_ENV}")
    print(f"  并发用户数: {settings.LOCUST_USERS}")
    print(f"  运行时间: {settings.LOCUST_RUN_TIME}秒")
    print(f"  网关地址: {settings.GATEWAY_HOST}")

    # 注册配置变更回调
    config_loader.register_callback(on_config_changed)
    print("\n已注册配置变更回调")

    # 启动配置热加载（每3秒检查一次）
    start_hot_reload(interval=3.0)
    print("配置热加载已启动（每3秒检查一次）")

    print("\n现在你可以修改配置文件，系统会自动检测并重新加载")
    print("按 Ctrl+C 停止监控\n")

    try:
        # 保持运行
        counter = 0
        while True:
            time.sleep(5)
            counter += 1
            print(f"运行中... ({counter * 5}秒) - 当前用户数: {settings.LOCUST_USERS}")
    except KeyboardInterrupt:
        print("\n\n停止配置监控...")
        stop_hot_reload()
        config_loader.unregister_callback(on_config_changed)
        print("已停止")


if __name__ == "__main__":
    main()

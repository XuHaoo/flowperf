# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : config_usage_demo.py
# @Software: PyCharm

"""
配置读取示例
演示如何读取和使用配置
"""
from config import settings
from config.env_loader import config_loader


def demo_direct_import():
    """方式1: 直接导入配置（推荐）"""
    print("\n方式1: 直接导入配置")
    print("-" * 40)
    print(f"当前环境: {settings.CURRENT_ENV}")
    print(f"用户名: {settings.USERNAME}")
    print(f"网关地址: {settings.GATEWAY_HOST}")
    print(f"并发用户数: {settings.LOCUST_USERS}")
    print(f"生成速率: {settings.LOCUST_SPAWN_RATE}")
    print(f"运行时间: {settings.LOCUST_RUN_TIME}秒")
    print(f"请求超时: {settings.REQUEST_TIMEOUT}秒")
    print(f"业务错误检测: {settings.ENABLE_BIZ_ERROR_CHECK}")
    print(f"详细失败日志: {settings.ENABLE_DETAILED_FAILURE_LOG}")


def demo_config_loader():
    """方式2: 使用配置加载器"""
    print("\n方式2: 使用配置加载器")
    print("-" * 40)

    # 获取字符串配置
    username = config_loader.get("PF_USERNAME", "default_user")
    print(f"用户名: {username}")

    # 获取整数配置
    users = config_loader.get_int("PF_LOCUST_USERS", 10)
    print(f"并发用户数: {users}")

    # 获取布尔配置
    headless = config_loader.get_bool("PF_HEADLESS", False)
    print(f"无头模式: {headless}")

    # 获取浮点数配置
    timeout = config_loader.get_float("PF_REQUEST_TIMEOUT", 30.0)
    print(f"请求超时: {timeout}秒")

    # 获取当前环境
    env = config_loader.get_env()
    print(f"当前环境: {env}")


def demo_all_config():
    """获取所有配置"""
    print("\n获取所有配置")
    print("-" * 40)

    all_config = config_loader.get_all_config()

    # 只显示部分配置（避免输出过多）
    important_keys = [
        "ENV",
        "PF_USERNAME",
        "PF_GATEWAY_HOST",
        "PF_LOCUST_USERS",
        "PF_LOCUST_SPAWN_RATE",
        "PF_LOCUST_RUN_TIME",
    ]

    for key in important_keys:
        value = all_config.get(key, "N/A")
        print(f"{key}: {value}")


def demo_config_validation():
    """配置验证示例"""
    print("\n配置验证")
    print("-" * 40)

    # 检查必需的配置
    required_configs = [
        ("PF_USERNAME", "用户名"),
        ("PF_PERF_PASSWORD", "密码"),
        ("PF_PERF_LOGIN_API", "登录接口"),
        ("PF_GATEWAY_HOST", "网关地址"),
    ]

    all_valid = True
    for key, name in required_configs:
        value = config_loader.get(key)
        if value:
            print(f"✓ {name} 已配置")
        else:
            print(f"✗ {name} 未配置")
            all_valid = False

    if all_valid:
        print("\n所有必需配置项都已设置 ✓")
    else:
        print("\n警告: 部分配置项未设置 ⚠️")


def main():
    print("=" * 60)
    print("配置读取示例")
    print("=" * 60)

    # 演示不同的配置读取方式
    demo_direct_import()
    demo_config_loader()
    demo_all_config()
    demo_config_validation()

    # 打印完整配置（敏感信息遮蔽）
    print("\n" + "=" * 60)
    print("完整配置（敏感信息已遮蔽）")
    print("=" * 60)
    config_loader.print_config(mask_sensitive=True)


if __name__ == "__main__":
    main()

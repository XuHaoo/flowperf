# -*- coding: utf-8 -*-
# @Time    : 2026/05/15
# @Author  : xuhaoo
# @File    : env_manager.py
# @Software: PyCharm

"""
环境管理工具
提供命令行工具来管理多环境配置
"""

import sys
from pathlib import Path

from config.env_loader import config_loader, get_env, set_env, start_hot_reload, stop_hot_reload


def print_usage():
    """打印使用说明"""
    print("""
环境配置管理工具

用法:
    python -m config.env_manager [命令] [参数]

命令:
    current                     显示当前环境
    list                        列出所有可用环境
    switch <env>                切换到指定环境 (dev/uat/prod)
    show [env]                  显示指定环境的配置（默认显示当前环境）
    reload                      重新加载当前环境配置
    watch [interval]            启动配置热加载监控（默认5秒检查一次）

示例:
    python -m config.env_manager current
    python -m config.env_manager switch prod
    python -m config.env_manager show uat
    python -m config.env_manager watch 10
    """)


def cmd_current():
    """显示当前环境"""
    env = get_env()
    env_file = config_loader.get_env_file_path()
    print(f"\n当前环境: {env.upper()}")
    print(f"配置文件: {env_file}")
    if env_file.exists():
        print(f"文件状态: 存在")
    else:
        print(f"文件状态: 不存在 ⚠️")
    print()


def cmd_list():
    """列出所有可用环境"""
    base_dir = Path(__file__).parent.parent
    envs = ["dev", "uat", "prod"]
    current = get_env()

    print("\n可用环境:")
    for env in envs:
        env_file = base_dir / f".env.{env}"
        status = "✓" if env_file.exists() else "✗"
        marker = " (当前)" if env == current else ""
        print(f"  {status} {env.upper()}{marker}")
    print()


def cmd_switch(env: str):
    """切换环境"""
    try:
        old_env = get_env()
        set_env(env)
        new_env = get_env()
        print(f"\n环境已切换: {old_env.upper()} → {new_env.upper()}")
        print(f"配置文件: {config_loader.get_env_file_path()}")
        print()
    except ValueError as e:
        print(f"\n错误: {e}\n")
        sys.exit(1)


def cmd_show(env: str = None):
    """显示配置"""
    if env:
        # 临时切换环境查看配置
        original_env = get_env()
        try:
            set_env(env)
            config_loader.print_config(mask_sensitive=True)
        finally:
            set_env(original_env)
    else:
        config_loader.print_config(mask_sensitive=True)


def cmd_reload():
    """重新加载配置"""
    print("\n重新加载配置...")
    config_loader.reload_config()
    print("配置已重新加载\n")


def cmd_watch(interval: float = 5.0):
    """启动配置监控"""
    print(f"\n启动配置热加载监控 (每 {interval} 秒检查一次)")
    print("按 Ctrl+C 停止监控\n")

    try:
        start_hot_reload(interval)
        # 保持运行
        import time

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n停止配置监控...")
        stop_hot_reload()
        print("已停止\n")


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print_usage()
        sys.exit(0)

    command = sys.argv[1].lower()

    if command == "current":
        cmd_current()
    elif command == "list":
        cmd_list()
    elif command == "switch":
        if len(sys.argv) < 3:
            print("\n错误: 请指定要切换的环境\n")
            print_usage()
            sys.exit(1)
        cmd_switch(sys.argv[2])
    elif command == "show":
        env = sys.argv[2] if len(sys.argv) > 2 else None
        cmd_show(env)
    elif command == "reload":
        cmd_reload()
    elif command == "watch":
        interval = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
        cmd_watch(interval)
    else:
        print(f"\n错误: 未知命令 '{command}'\n")
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    main()

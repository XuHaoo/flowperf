# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : refresh_token.py
# @Software: PyCharm

"""
Token 刷新工具

用于更新已有 Locust 脚本中的过期 Token
"""

import argparse
import json
import re
import sys
from pathlib import Path

import requests

# 禁用 SSL 警告
import urllib3

urllib3.disable_warnings()


def login_and_get_token(username: str, password: str, login_api: str) -> str:
    """登录获取新 Token"""
    try:
        print(f"正在登录账号: {username}")
        resp = requests.post(
            login_api,
            json={"loginName": username, "loginPassword": password},
            timeout=10,
            verify=False,
        )
        resp.raise_for_status()
        data = resp.json()

        # 尝试多种可能的 Token 字段
        token = (
            data.get("data", {}).get("accessToken")
            or data.get("data", {}).get("token")
            or data.get("accessToken")
            or data.get("token")
            or ""
        )

        if token:
            print(f"✅ 登录成功，获取到 Token: {token[:20]}...")
            return token
        else:
            print(f"❌ 登录响应中未找到 Token")
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            return ""
    except Exception as e:
        print(f"❌ 登录失败: {e}")
        return ""


def update_locust_token(locust_file: Path, new_token: str) -> bool:
    """更新 Locust 脚本中的 Token"""
    try:
        content = locust_file.read_text(encoding="utf-8")

        # 查找 SHARED_HEADERS 中的 Token
        # 匹配模式：
        # "Accesstoken": "old_token",
        # "AccessToken": "old_token",
        # "accessToken": "old_token",

        patterns = [
            (r'"Accesstoken":\s*"[^"]*"', f'"Accesstoken": "{new_token}"'),
            (r'"AccessToken":\s*"[^"]*"', f'"AccessToken": "{new_token}"'),
            (r'"accessToken":\s*"[^"]*"', f'"accessToken": "{new_token}"'),
            (r'"X-Token":\s*"[^"]*"', f'"X-Token": "{new_token}"'),
            (r'"token":\s*"[^"]*"', f'"token": "{new_token}"'),
        ]

        updated = False
        for pattern, replacement in patterns:
            if re.search(pattern, content):
                content = re.sub(pattern, replacement, content)
                updated = True
                print(f"  ✅ 已更新 Token 字段: {pattern.split(':')[0]}")

        if updated:
            locust_file.write_text(content, encoding="utf-8")
            print(f"✅ Token 已更新到文件: {locust_file}")
            return True
        else:
            print(f"⚠️  未找到 Token 字段，可能脚本格式不同")
            return False

    except Exception as e:
        print(f"❌ 更新文件失败: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Token 刷新工具 - 更新 Locust 脚本中的过期 Token",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 更新指定的 Locust 脚本
  python refresh_token.py -f locust_output/locustfile_20260514_170705.py -u your_username -p "your_password"

  # 更新最新的 Locust 脚本
  python refresh_token.py --latest -u your_username -p "your_password"

  # 使用环境变量中的账号密码
  export PF_USERNAME=your_username
  export PF_PASSWORD="your_password"
  python refresh_token.py --latest
        """,
    )

    parser.add_argument("-f", "--file", type=str, help="Locust 脚本文件路径")
    parser.add_argument("--latest", action="store_true", help="自动选择最新的 Locust 脚本")
    parser.add_argument("-u", "--username", type=str, help="登录账号")
    parser.add_argument("-p", "--password", type=str, help="登录密码")
    parser.add_argument(
        "--login-api",
        type=str,
        default="https://example.com/home/api/v1/accounts/actions/login",
        help="登录接口地址",
    )

    args = parser.parse_args()

    # 确定要更新的文件
    if args.file:
        locust_file = Path(args.file)
        if not locust_file.exists():
            print(f"❌ 文件不存在: {locust_file}")
            sys.exit(1)
    elif args.latest:
        # 查找最新的 Locust 脚本
        locust_dir = Path(__file__).parent / "locust_output"
        locust_files = sorted(
            locust_dir.glob("locustfile_*.py"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        if not locust_files:
            print(f"❌ 未找到 Locust 脚本文件")
            sys.exit(1)
        locust_file = locust_files[0]
        print(f"📄 选择最新的脚本: {locust_file.name}")
    else:
        parser.print_help()
        sys.exit(1)

    # 获取账号密码
    import os

    username = args.username or os.getenv("PF_USERNAME")
    password = args.password or os.getenv("PF_PASSWORD")

    if not username or not password:
        print("❌ 请提供账号密码（通过参数或环境变量）")
        sys.exit(1)

    # 登录获取新 Token
    print("\n" + "=" * 60)
    new_token = login_and_get_token(username, password, args.login_api)

    if not new_token:
        print("❌ 无法获取新 Token")
        sys.exit(1)

    # 更新 Locust 脚本
    print("\n" + "=" * 60)
    print(f"正在更新 Locust 脚本...")
    success = update_locust_token(locust_file, new_token)

    if success:
        print("\n" + "=" * 60)
        print("✅ Token 刷新成功！")
        print(f"\n现在可以运行压测:")
        print(f"  locust -f {locust_file} --headless -u 10 -r 10 -t 60s")
        print("=" * 60)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()

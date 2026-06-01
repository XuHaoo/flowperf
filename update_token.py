# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : update_token.py
# @Software: PyCharm

"""
手动更新 Token 工具

用于手动更新 Locust 脚本中的 Token
"""

import argparse
import re
import sys
from pathlib import Path


def update_token_in_file(file_path: Path, new_token: str) -> bool:
    """更新文件中的 Token"""
    try:
        content = file_path.read_text(encoding="utf-8")

        # 查找并替换 SHARED_HEADERS 中的 Token
        patterns = [
            (r'"Accesstoken":\s*"[^"]*"', f'"Accesstoken": "{new_token}"'),
            (r'"AccessToken":\s*"[^"]*"', f'"AccessToken": "{new_token}"'),
            (r'"accessToken":\s*"[^"]*"', f'"accessToken": "{new_token}"'),
        ]

        updated = False
        for pattern, replacement in patterns:
            if re.search(pattern, content):
                content = re.sub(pattern, replacement, content)
                updated = True
                print(f"  已更新 Token 字段")
                break

        if updated:
            file_path.write_text(content, encoding="utf-8")
            print(f"Token 已更新到: {file_path}")
            return True
        else:
            print(f"未找到 Token 字段")
            return False

    except Exception as e:
        print(f"更新失败: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="手动更新 Locust 脚本中的 Token")
    parser.add_argument("token", help="新的 Token 值")
    parser.add_argument("-f", "--file", help="Locust 脚本路径（不指定则更新最新的）")

    args = parser.parse_args()

    # 确定要更新的文件
    if args.file:
        file_path = Path(args.file)
    else:
        # 查找最新的 Locust 脚本
        locust_dir = Path(__file__).parent / "locust_output"
        files = sorted(
            locust_dir.glob("locustfile_*.py"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        if not files:
            print("未找到 Locust 脚本")
            sys.exit(1)
        file_path = files[0]
        print(f"选择最新的脚本: {file_path.name}")

    if not file_path.exists():
        print(f"文件不存在: {file_path}")
        sys.exit(1)

    # 更新 Token
    success = update_token_in_file(file_path, args.token)

    if success:
        print(f"\n成功! 现在可以运行压测:")
        print(
            f"  python run.py --har har_files/property_cn.har --users 10 --run-time 60 --no-auto-refresh-token"
        )
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()

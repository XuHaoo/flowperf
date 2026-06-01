# -*- coding: utf-8 -*-
# @Time    : 2026/05/15
# @Author  : xuhaoo
# @File    : wecom_notifier.py
# @Software: PyCharm

"""
企业微信通知模块
用于发送任务完成通知
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import requests


class WeComNotifier:
    """企业微信机器人通知器"""

    def __init__(self, webhook_url: Optional[str] = None):
        """
        初始化企业微信通知器

        Args:
            webhook_url: 企业微信机器人 webhook 地址
        """
        self.webhook_url = webhook_url
        self.timeout = 10

    def send_text(self, content: str, mentioned_list: Optional[list] = None) -> bool:
        """
        发送文本消息

        Args:
            content: 消息内容
            mentioned_list: @的用户列表（手机号或userid）

        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            print("企业微信 webhook 未配置，跳过通知")
            return False

        data = {
            "msgtype": "text",
            "text": {
                "content": content,
            },
        }

        if mentioned_list:
            data["text"]["mentioned_list"] = mentioned_list

        return self._send_request(data)

    def send_markdown(self, content: str) -> bool:
        """
        发送 Markdown 消息

        Args:
            content: Markdown 格式的消息内容

        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            print("企业微信 webhook 未配置，跳过通知")
            return False

        data = {"msgtype": "markdown", "markdown": {"content": content}}

        return self._send_request(data)

    def send_test_report(
        self,
        test_name: str,
        start_time: datetime,
        end_time: datetime,
        total_requests: int,
        success_rate: float,
        avg_response_time: float,
        rps: float,
        report_path: Optional[str] = None,
        report_url: Optional[str] = None,
        error_count: int = 0,
        mentioned_list: Optional[list] = None,
    ) -> bool:
        """
        发送测试报告通知

        Args:
            test_name: 测试名称
            start_time: 开始时间
            end_time: 结束时间
            total_requests: 总请求数
            success_rate: 成功率
            avg_response_time: 平均响应时间（毫秒）
            rps: 每秒请求数
            report_path: 报告文件路径
            report_url: 报告访问URL
            error_count: 错误数量
            mentioned_list: @的用户列表

        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            print("企业微信 webhook 未配置，跳过通知")
            return False

        # 计算测试时长
        duration = end_time - start_time
        duration_str = str(duration).split(".")[0]  # 去掉微秒

        # 格式化时间
        start_time_str = start_time.strftime("%Y-%m-%d %H:%M:%S")
        end_time_str = end_time.strftime("%Y-%m-%d %H:%M:%S")

        # 成功率颜色
        if success_rate >= 99:
            status_emoji = "✅"
            status_color = "info"
        elif success_rate >= 95:
            status_emoji = "⚠️"
            status_color = "warning"
        else:
            status_emoji = "❌"
            status_color = "warning"

        # 构建 Markdown 消息
        content = f"""# {status_emoji} 性能测试完成通知

## 测试信息
> **测试名称**: {test_name}
> **开始时间**: {start_time_str}
> **结束时间**: {end_time_str}
> **测试时长**: {duration_str}

## 测试结果
> **总请求数**: <font color="info">{total_requests:,}</font>
> **成功率**: <font color="{status_color}">{success_rate:.2f}%</font>
> **错误数**: <font color="warning">{error_count:,}</font>
> **平均响应时间**: <font color="info">{avg_response_time:.2f} ms</font>
> **RPS**: <font color="info">{rps:.2f}</font>
"""

        # 添加报告链接
        if report_url:
            content += f"\n## 📊 测试报告\n> [点击查看详细报告]({report_url})\n"
        elif report_path:
            # 如果只有本地路径，显示路径
            report_file = Path(report_path).name
            content += f"\n## 📊 测试报告\n> 报告文件: `{report_file}`\n"

        # 添加@提醒
        if mentioned_list:
            mentions = " ".join([f"<@{user}>" for user in mentioned_list])
            content += f"\n{mentions}"

        return self.send_markdown(content)

    def send_test_start_notification(
        self, test_name: str, users: int, spawn_rate: int, run_time: int, environment: str = "uat"
    ) -> bool:
        """
        发送测试开始通知

        Args:
            test_name: 测试名称
            users: 并发用户数
            spawn_rate: 用户生成速率
            run_time: 运行时间（秒）
            environment: 测试环境

        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            print("企业微信 webhook 未配置，跳过通知")
            return False

        content = f"""# 🚀 性能测试启动通知

## 测试信息
> **测试名称**: {test_name}
> **测试环境**: {environment.upper()}
> **开始时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

## 测试配置
> **并发用户数**: {users}
> **用户生成速率**: {spawn_rate}/s
> **预计运行时间**: {run_time}秒 ({run_time // 60}分钟)

测试进行中，请稍候...
"""

        return self.send_markdown(content)

    def send_error_notification(
        self,
        error_message: str,
        test_name: Optional[str] = None,
        mentioned_list: Optional[list] = None,
    ) -> bool:
        """
        发送错误通知

        Args:
            error_message: 错误信息
            test_name: 测试名称
            mentioned_list: @的用户列表

        Returns:
            是否发送成功
        """
        if not self.webhook_url:
            print("企业微信 webhook 未配置，跳过通知")
            return False

        content = f"""# ❌ 性能测试异常通知

> **时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
"""

        if test_name:
            content += f"> **测试名称**: {test_name}\n"

        content += f"""
## 错误信息
```
{error_message}
```

请及时处理！
"""

        # 添加@提醒
        if mentioned_list:
            mentions = " ".join([f"<@{user}>" for user in mentioned_list])
            content += f"\n{mentions}"

        return self.send_markdown(content)

    def _send_request(self, data: Dict[str, Any]) -> bool:
        """
        发送请求到企业微信

        Args:
            data: 请求数据

        Returns:
            是否发送成功
        """
        try:
            response = requests.post(self.webhook_url, json=data, timeout=self.timeout)

            result = response.json()

            if result.get("errcode") == 0:
                print("企业微信通知发送成功")
                return True
            else:
                print(f"企业微信通知发送失败: {result.get('errmsg', 'Unknown error')}")
                return False

        except requests.exceptions.Timeout:
            print("企业微信通知发送超时")
            return False
        except requests.exceptions.RequestException as e:
            print(f"企业微信通知发送失败: {e}")
            return False
        except Exception as e:
            print(f"企业微信通知发送异常: {e}")
            return False


# 便捷函数
def send_test_complete_notification(
    webhook_url: str,
    test_name: str,
    start_time: datetime,
    end_time: datetime,
    total_requests: int,
    success_rate: float,
    avg_response_time: float,
    rps: float,
    report_path: Optional[str] = None,
    report_url: Optional[str] = None,
    error_count: int = 0,
    mentioned_list: Optional[list] = None,
) -> bool:
    """
    发送测试完成通知（便捷函数）

    Args:
        webhook_url: 企业微信 webhook 地址
        test_name: 测试名称
        start_time: 开始时间
        end_time: 结束时间
        total_requests: 总请求数
        success_rate: 成功率
        avg_response_time: 平均响应时间
        rps: 每秒请求数
        report_path: 报告文件路径
        report_url: 报告访问URL
        error_count: 错误数量
        mentioned_list: @的用户列表

    Returns:
        是否发送成功
    """
    notifier = WeComNotifier(webhook_url)
    return notifier.send_test_report(
        test_name=test_name,
        start_time=start_time,
        end_time=end_time,
        total_requests=total_requests,
        success_rate=success_rate,
        avg_response_time=avg_response_time,
        rps=rps,
        report_path=report_path,
        report_url=report_url,
        error_count=error_count,
        mentioned_list=mentioned_list,
    )

# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : wecom_notification_demo.py
# @Software: PyCharm

"""
企业微信通知使用示例
"""
from datetime import datetime
from utils.wecom_notifier import WeComNotifier


def demo_test_start_notification():
    """测试开始通知示例"""
    print("\n1. 测试开始通知")
    print("-" * 60)

    notifier = WeComNotifier(
        webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here"
    )

    success = notifier.send_test_start_notification(
        test_name="系统性能测试", users=50, spawn_rate=5, run_time=300, environment="uat"
    )

    print(f"发送结果: {'成功' if success else '失败'}")


def demo_test_complete_notification():
    """测试完成通知示例"""
    print("\n2. 测试完成通知")
    print("-" * 60)

    notifier = WeComNotifier(
        webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here"
    )

    start_time = datetime(2026, 5, 15, 14, 0, 0)
    end_time = datetime(2026, 5, 15, 14, 5, 0)

    success = notifier.send_test_report(
        test_name="系统性能测试",
        start_time=start_time,
        end_time=end_time,
        total_requests=15000,
        success_rate=99.8,
        avg_response_time=125.5,
        rps=50.2,
        error_count=30,
        report_url="http://your-server/reports/beauty_report_20260515_140000.html",
        mentioned_list=["@all"],  # 或指定用户: ["user1", "user2"]
    )

    print(f"发送结果: {'成功' if success else '失败'}")


def demo_test_complete_with_local_path():
    """测试完成通知（仅本地路径）"""
    print("\n3. 测试完成通知（仅本地路径）")
    print("-" * 60)

    notifier = WeComNotifier(
        webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here"
    )

    start_time = datetime(2026, 5, 15, 14, 0, 0)
    end_time = datetime(2026, 5, 15, 14, 5, 0)

    success = notifier.send_test_report(
        test_name="系统性能测试",
        start_time=start_time,
        end_time=end_time,
        total_requests=15000,
        success_rate=99.8,
        avg_response_time=125.5,
        rps=50.2,
        error_count=30,
        report_path="D:/project/flowperf/reports/beauty_report_20260515_140000.html",
    )

    print(f"发送结果: {'成功' if success else '失败'}")


def demo_error_notification():
    """错误通知示例"""
    print("\n4. 错误通知")
    print("-" * 60)

    notifier = WeComNotifier(
        webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here"
    )

    success = notifier.send_error_notification(
        error_message="连接数据库失败: Connection refused",
        test_name="系统性能测试",
        mentioned_list=["@all"],
    )

    print(f"发送结果: {'成功' if success else '失败'}")


def demo_text_message():
    """文本消息示例"""
    print("\n5. 文本消息")
    print("-" * 60)

    notifier = WeComNotifier(
        webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here"
    )

    success = notifier.send_text(content="这是一条测试消息", mentioned_list=["@all"])

    print(f"发送结果: {'成功' if success else '失败'}")


def demo_with_config():
    """使用配置文件的示例"""
    print("\n6. 使用配置文件")
    print("-" * 60)

    from config import settings

    if not settings.ENABLE_WECOM_NOTIFICATION:
        print("企业微信通知未启用，请在配置文件中设置 PF_ENABLE_WECOM_NOTIFICATION=true")
        return

    if not settings.WECOM_WEBHOOK_URL:
        print("企业微信 Webhook URL 未配置，请在配置文件中设置 PF_WECOM_WEBHOOK_URL")
        return

    notifier = WeComNotifier(webhook_url=settings.WECOM_WEBHOOK_URL)

    start_time = datetime(2026, 5, 15, 14, 0, 0)
    end_time = datetime(2026, 5, 15, 14, 5, 0)

    # 构建报告 URL
    report_file = "beauty_report_20260515_140000.html"
    report_url = None
    if settings.REPORT_URL_PREFIX:
        report_url = f"{settings.REPORT_URL_PREFIX}/{report_file}"

    success = notifier.send_test_report(
        test_name=f"系统性能测试 - {settings.CURRENT_ENV.upper()}",
        start_time=start_time,
        end_time=end_time,
        total_requests=15000,
        success_rate=99.8,
        avg_response_time=125.5,
        rps=50.2,
        error_count=30,
        report_url=report_url,
        mentioned_list=settings.WECOM_MENTIONED_USERS,
    )

    print(f"发送结果: {'成功' if success else '失败'}")


def main():
    print("=" * 60)
    print("企业微信通知示例")
    print("=" * 60)

    print("\n注意: 请先配置正确的 webhook_url 才能实际发送消息")
    print("示例中使用的是占位符 URL，不会真正发送消息\n")

    # 演示各种通知类型
    demo_test_start_notification()
    demo_test_complete_notification()
    demo_test_complete_with_local_path()
    demo_error_notification()
    demo_text_message()
    demo_with_config()

    print("\n" + "=" * 60)
    print("示例完成")
    print("=" * 60)


if __name__ == "__main__":
    main()

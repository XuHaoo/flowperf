# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : complete_workflow_demo.py
# @Software: PyCharm

"""
综合示例：完整的性能测试流程
演示多环境配置、混合监控、企业微信通知的集成使用
"""
from datetime import datetime, timedelta
from config import settings
from monitor.grafana_client import collect_grafana_metrics
from monitor.skywalking_client import collect_skywalking_metrics
from utils.wecom_notifier import WeComNotifier


def simulate_performance_test():
    """模拟性能测试流程"""

    print("=" * 80)
    print("性能测试完整流程示例")
    print("=" * 80)

    # 1. 显示当前环境配置
    print(f"\n【环境配置】")
    print(f"当前环境: {settings.CURRENT_ENV.upper()}")
    print(f"网关地址: {settings.GATEWAY_HOST}")
    print(f"并发用户数: {settings.LOCUST_USERS}")
    print(f"运行时间: {settings.LOCUST_RUN_TIME}秒")

    # 2. 初始化企业微信通知器
    notifier = None
    if settings.ENABLE_WECOM_NOTIFICATION and settings.WECOM_WEBHOOK_URL:
        notifier = WeComNotifier(webhook_url=settings.WECOM_WEBHOOK_URL)
        print(f"\n【企业微信通知】已启用")
    else:
        print(f"\n【企业微信通知】未启用")

    # 3. 显示监控配置
    print(f"\n【监控配置】")
    print(f"Grafana 监控: {'启用' if settings.ENABLE_GRAFANA_MONITORING else '禁用'}")
    if settings.ENABLE_GRAFANA_MONITORING:
        print(f"  - URL: {settings.GRAFANA_URL}")
        print(f"  - 监控服务: {', '.join(settings.GRAFANA_MONITOR_SERVICES)}")

    print(f"SkyWalking 监控: {'启用' if settings.ENABLE_SKYWALKING_MONITORING else '禁用'}")
    if settings.ENABLE_SKYWALKING_MONITORING:
        print(f"  - OAP URL: {settings.SKYWALKING_OAP_URL}")
        print(f"  - 监控服务: {', '.join(settings.SKYWALKING_MONITOR_SERVICES)}")

    # 4. 发送测试开始通知
    print(f"\n{'=' * 80}")
    print("【阶段 1】发送测试开始通知")
    print("=" * 80)

    if notifier:
        success = notifier.send_test_start_notification(
            test_name=f"系统性能测试 - {settings.CURRENT_ENV.upper()}",
            users=settings.LOCUST_USERS,
            spawn_rate=settings.LOCUST_SPAWN_RATE,
            run_time=settings.LOCUST_RUN_TIME,
            environment=settings.CURRENT_ENV,
        )
        print(f"测试开始通知: {'发送成功' if success else '发送失败'}")
    else:
        print("跳过通知（未配置）")

    # 5. 模拟测试执行
    print(f"\n{'=' * 80}")
    print("【阶段 2】执行性能测试")
    print("=" * 80)

    start_time = datetime.now()
    print(f"测试开始时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"模拟测试运行 {settings.LOCUST_RUN_TIME} 秒...")

    # 这里应该是实际的 Locust 测试执行
    # 为了演示，我们使用最近 5 分钟的数据
    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=5)

    print(f"测试结束时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # 模拟测试结果
    test_results = {
        "total_requests": 15000,
        "success_rate": 99.8,
        "avg_response_time": 125.5,
        "rps": 50.2,
        "error_count": 30,
    }

    print(f"\n测试结果:")
    print(f"  - 总请求数: {test_results['total_requests']:,}")
    print(f"  - 成功率: {test_results['success_rate']:.2f}%")
    print(f"  - 平均响应时间: {test_results['avg_response_time']:.2f} ms")
    print(f"  - RPS: {test_results['rps']:.2f}")
    print(f"  - 错误数: {test_results['error_count']}")

    # 6. 采集监控数据
    print(f"\n{'=' * 80}")
    print("【阶段 3】采集监控数据")
    print("=" * 80)

    monitoring_data = {}

    # 6.1 采集 Grafana 数据
    if settings.ENABLE_GRAFANA_MONITORING:
        print(f"\n采集 Grafana 监控数据...")
        try:
            grafana_data = {
                "services": settings.GRAFANA_MONITOR_SERVICES,
                "metrics": {
                    "cpu": "CPU 使用率数据",
                    "memory": "内存使用数据",
                    "network": "网络流量数据",
                },
            }
            monitoring_data["grafana"] = grafana_data
            print(f"  ✓ Grafana 数据采集成功")
            print(f"    - 监控服务数: {len(grafana_data['services'])}")
        except Exception as e:
            print(f"  ✗ Grafana 数据采集失败: {e}")

    # 6.2 采集 SkyWalking 数据
    if settings.ENABLE_SKYWALKING_MONITORING:
        print(f"\n采集 SkyWalking 监控数据...")
        try:
            skywalking_data = collect_skywalking_metrics(
                oap_url=settings.SKYWALKING_OAP_URL,
                service_names=settings.SKYWALKING_MONITOR_SERVICES,
                start_time=start_time,
                end_time=end_time,
                top_n=10,
            )
            monitoring_data["skywalking"] = skywalking_data

            print(f"  ✓ SkyWalking 数据采集成功")
            print(f"    - 服务数: {len(skywalking_data['services'])}")
            print(f"    - 端点数: {sum(len(eps) for eps in skywalking_data['endpoints'].values())}")
            print(
                f"    - 慢端点数: {sum(len(eps) for eps in skywalking_data['slow_endpoints'].values())}"
            )
            print(
                f"    - 慢查询数: {sum(len(stmts) for stmts in skywalking_data['slow_statements'].values())}"
            )

            # 显示慢端点详情
            for service_name, slow_eps in skywalking_data["slow_endpoints"].items():
                if slow_eps:
                    print(f"\n  服务 {service_name} 慢端点 Top 3:")
                    for i, ep in enumerate(slow_eps[:3], 1):
                        print(f"    {i}. {ep['name']} - {ep['value']:.2f} ms")

        except Exception as e:
            print(f"  ✗ SkyWalking 数据采集失败: {e}")

    # 7. 生成测试报告
    print(f"\n{'=' * 80}")
    print("【阶段 4】生成测试报告")
    print("=" * 80)

    report_file = f"beauty_report_{end_time.strftime('%Y%m%d_%H%M%S')}.html"
    report_path = f"D:/project/flowperf/reports/{report_file}"

    print(f"报告文件: {report_file}")
    print(f"报告路径: {report_path}")

    # 构建报告 URL
    report_url = None
    if settings.REPORT_URL_PREFIX:
        report_url = f"{settings.REPORT_URL_PREFIX}/{report_file}"
        print(f"报告 URL: {report_url}")

    # 8. 发送测试完成通知
    print(f"\n{'=' * 80}")
    print("【阶段 5】发送测试完成通知")
    print("=" * 80)

    if notifier:
        success = notifier.send_test_report(
            test_name=f"系统性能测试 - {settings.CURRENT_ENV.upper()}",
            start_time=start_time,
            end_time=end_time,
            total_requests=test_results["total_requests"],
            success_rate=test_results["success_rate"],
            avg_response_time=test_results["avg_response_time"],
            rps=test_results["rps"],
            error_count=test_results["error_count"],
            report_url=report_url,
            report_path=report_path if not report_url else None,
            mentioned_list=settings.WECOM_MENTIONED_USERS,
        )
        print(f"测试完成通知: {'发送成功' if success else '发送失败'}")
    else:
        print("跳过通知（未配置）")

    # 9. 总结
    print(f"\n{'=' * 80}")
    print("【测试完成】")
    print("=" * 80)

    print(f"\n测试摘要:")
    print(f"  环境: {settings.CURRENT_ENV.upper()}")
    print(f"  时长: {(end_time - start_time).total_seconds():.0f} 秒")
    print(f"  总请求: {test_results['total_requests']:,}")
    print(f"  成功率: {test_results['success_rate']:.2f}%")
    print(f"  平均响应时间: {test_results['avg_response_time']:.2f} ms")

    print(f"\n监控数据:")
    if "grafana" in monitoring_data:
        print(f"  ✓ Grafana: 已采集")
    if "skywalking" in monitoring_data:
        print(f"  ✓ SkyWalking: 已采集")

    print(f"\n报告:")
    print(f"  文件: {report_file}")
    if report_url:
        print(f"  URL: {report_url}")

    print(f"\n通知:")
    if notifier:
        print(f"  ✓ 企业微信: 已发送")
    else:
        print(f"  - 企业微信: 未配置")


def show_configuration_guide():
    """显示配置指南"""
    print("\n" + "=" * 80)
    print("配置指南")
    print("=" * 80)

    print("\n1. 多环境配置")
    print("   - 查看当前环境: python -m config.env_manager current")
    print("   - 切换环境: python -m config.env_manager switch prod")
    print("   - 查看配置: python -m config.env_manager show")

    print("\n2. Grafana 监控配置")
    print("   PF_ENABLE_GRAFANA_MONITORING=true")
    print("   PF_GRAFANA_URL=http://192.0.2.1:3001")

    print("\n3. SkyWalking 监控配置")
    print("   PF_ENABLE_SKYWALKING_MONITORING=true")
    print("   PF_SKYWALKING_OAP_URL=http://192.0.2.2:9080")

    print("\n4. 企业微信通知配置")
    print("   PF_ENABLE_WECOM_NOTIFICATION=true")
    print("   PF_WECOM_WEBHOOK_URL=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx")
    print("   PF_REPORT_URL_PREFIX=http://your-server/reports")

    print("\n详细文档:")
    print("   - 多环境配置: docs/MULTI_ENV_CONFIG.md")
    print("   - SkyWalking 集成: docs/SKYWALKING_INTEGRATION.md")
    print("   - 企业微信通知: docs/WECOM_NOTIFICATION.md")


def main():
    print("\n" + "=" * 80)
    print("flowperf 性能测试平台 - 综合示例")
    print("=" * 80)

    # 显示配置指南
    show_configuration_guide()

    # 运行模拟测试
    print("\n\n")
    simulate_performance_test()

    print("\n" + "=" * 80)
    print("示例完成")
    print("=" * 80)


if __name__ == "__main__":
    main()

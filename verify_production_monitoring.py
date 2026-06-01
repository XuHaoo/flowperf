# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : verify_production_monitoring.py
# @Software: PyCharm
"""
生产监控验证脚本

使用方法：
    python verify_production_monitoring.py

或者使用命令行参数：
    python verify_production_monitoring.py \
        --url http://192.0.2.2:9080 \
        --service user-service \
        --hours 3
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

from analyzer.intelligent_analyzer import IntelligentAnalyzer
from monitor.skywalking_client import SkyWalkingClient
from runner.production_report_generator import generate_production_report
from utils.logger import logger


def get_user_input():
    """交互式获取用户输入"""
    print("\n" + "=" * 80)
    print("生产监控验证工具")
    print("=" * 80)
    print("\n请输入以下信息（按 Ctrl+C 取消）：\n")

    try:
        # SkyWalking 地址
        skywalking_url = input("SkyWalking OAP 地址 (例如: http://192.0.2.2:9080): ").strip()
        if not skywalking_url:
            print("❌ SkyWalking 地址不能为空")
            return None

        # 服务名称
        print("\n提示：可以输入多个服务名称，用逗号分隔")
        print("      留空则监控所有服务")
        service_input = input("服务名称 (例如: user-service,order-service): ").strip()
        services = [s.strip() for s in service_input.split(",")] if service_input else None

        # 监控时间范围
        print("\n监控时间范围：")
        print("  选项 1: 输入最近几小时 (例如: 3)")
        print("  选项 2: 输入具体时间区间 (格式: 2026-05-25 10:00:00,2026-05-25 13:00:00)")
        time_input = input("请选择 (默认最近 3 小时): ").strip()

        start_time = None
        end_time = None
        hours = None

        if not time_input:
            # 默认最近 3 小时
            hours = 3
        elif "," in time_input:
            # 具体时间区间
            try:
                start_str, end_str = time_input.split(",")
                start_time = datetime.strptime(start_str.strip(), "%Y-%m-%d %H:%M:%S")
                end_time = datetime.strptime(end_str.strip(), "%Y-%m-%d %H:%M:%S")
                if start_time >= end_time:
                    print("❌ 开始时间必须早于结束时间")
                    return None
            except ValueError:
                print("❌ 时间格式错误，请使用格式: 2026-05-25 10:00:00,2026-05-25 13:00:00")
                return None
        else:
            # 最近几小时
            try:
                hours = int(time_input)
                if hours <= 0:
                    print("❌ 小时数必须大于 0")
                    return None
            except ValueError:
                print("❌ 请输入有效的小时数")
                return None

        return {
            "skywalking_url": skywalking_url,
            "services": services,
            "hours": hours,
            "start_time": start_time,
            "end_time": end_time,
        }

    except KeyboardInterrupt:
        print("\n\n❌ 用户取消操作")
        return None
    except ValueError as e:
        print(f"\n❌ 输入格式错误: {e}")
        return None


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="生产监控验证工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  # 交互式输入
  python verify_production_monitoring.py

  # 使用命令行参数（最近几小时）
  python verify_production_monitoring.py \\
      --url http://192.0.2.2:9080 \\
      --service user-service \\
      --hours 3

  # 使用命令行参数（指定时间区间）
  python verify_production_monitoring.py \\
      --url http://192.0.2.2:9080 \\
      --service user-service \\
      --start "2026-05-25 10:00:00" \\
      --end "2026-05-25 13:00:00"

  # 监控多个服务
  python verify_production_monitoring.py \\
      --url http://192.0.2.2:9080 \\
      --service user-service,order-service \\
      --hours 6
        """,
    )

    parser.add_argument(
        "--url",
        help="SkyWalking OAP 地址 (例如: http://192.0.2.2:9080)",
    )
    parser.add_argument(
        "--service",
        help="服务名称，多个服务用逗号分隔（留空则监控所有服务）",
    )
    parser.add_argument(
        "--hours",
        type=int,
        help="监控最近几小时的数据（与 --start/--end 互斥）",
    )
    parser.add_argument(
        "--start",
        help="开始时间 (格式: 2026-05-25 10:00:00，需配合 --end 使用)",
    )
    parser.add_argument(
        "--end",
        help="结束时间 (格式: 2026-05-25 13:00:00，需配合 --start 使用)",
    )
    parser.add_argument(
        "--output",
        help="报告输出路径（可选，默认自动生成）",
    )

    args = parser.parse_args()

    # 验证时间参数
    if args.start and not args.end:
        parser.error("--start 需要配合 --end 使用")
    if args.end and not args.start:
        parser.error("--end 需要配合 --start 使用")
    if args.hours and (args.start or args.end):
        parser.error("--hours 与 --start/--end 互斥，请只使用其中一种")
    if not args.hours and not args.start:
        args.hours = 3  # 默认 3 小时

    return args


def collect_monitoring_data(skywalking_url, services, hours=None, start_time=None, end_time=None):
    """采集监控数据"""
    print("\n" + "=" * 80)
    print("步骤 1: 采集监控数据")
    print("=" * 80)

    try:
        # 初始化 SkyWalking 客户端
        print(f"\n📡 连接到 SkyWalking: {skywalking_url}")
        client = SkyWalkingClient(oap_url=skywalking_url)

        # 计算时间范围
        if start_time and end_time:
            # 使用指定的时间区间
            pass
        elif hours:
            # 使用最近几小时
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)
        else:
            # 默认最近 3 小时
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=3)

        print(f"⏰ 时间范围: {start_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}")

        # 获取服务列表
        print("\n🔍 获取服务列表...")
        all_services = client.get_services(start_time=start_time, end_time=end_time)

        if not all_services:
            print("❌ 未找到任何服务")
            return None

        # 过滤服务
        if services:
            filtered_services = [s for s in all_services if s["name"] in services]
            if not filtered_services:
                print(f"❌ 未找到指定的服务: {', '.join(services)}")
                print(f"   可用服务: {', '.join([s['name'] for s in all_services])}")
                return None
            target_services = filtered_services
        else:
            target_services = all_services

        print(f"✓ 找到 {len(target_services)} 个服务:")
        for svc in target_services:
            print(f"  - {svc['name']}")

        # 采集各类监控数据
        monitoring_data = {
            "time_range": {
                "start": start_time.strftime("%Y-%m-%d %H:%M:%S"),
                "end": end_time.strftime("%Y-%m-%d %H:%M:%S"),
            },
            "services": target_services,
        }

        # JVM 指标
        print("\n📊 采集 JVM 指标...")
        jvm_metrics = {}
        for service in target_services:
            service_name = service["name"]
            try:
                metrics = client.get_service_jvm_metrics(
                    service_id=service["id"],
                    start_time=start_time,
                    end_time=end_time,
                )
                if metrics:
                    jvm_metrics[service_name] = metrics
                    print(f"  ✓ {service_name}")
            except Exception as e:
                print(f"  ⚠ {service_name}: {e}")

        monitoring_data["jvm_metrics"] = jvm_metrics

        # 慢请求追踪 - 使用 query_basic_traces
        print("\n🐌 采集慢请求追踪...")
        try:
            # 查询慢请求（duration > 1000ms）
            slow_traces = client.query_basic_traces(
                start_time=start_time,
                end_time=end_time,
                service_id=None,  # 所有服务
                trace_state="ALL",
                query_order="BY_DURATION",
                min_duration=1000,  # 最小耗时 1000ms
                page_num=1,
                page_size=100,
            )
            traces_list = slow_traces.get("traces", [])
            print(f"  ✓ 找到 {len(traces_list)} 个慢请求")
        except Exception as e:
            print(f"  ⚠ 采集失败: {e}")
            traces_list = []

        # 错误请求追踪 - 使用 query_basic_traces
        print("\n❌ 采集错误请求追踪...")
        try:
            # 查询错误请求
            error_traces = client.query_basic_traces(
                start_time=start_time,
                end_time=end_time,
                service_id=None,  # 所有服务
                trace_state="ERROR",
                query_order="BY_START_TIME",
                page_num=1,
                page_size=100,
            )
            error_traces_list = error_traces.get("traces", [])
            print(f"  ✓ 找到 {len(error_traces_list)} 个错误请求")
        except Exception as e:
            print(f"  ⚠ 采集失败: {e}")
            error_traces_list = []

        monitoring_data["traces"] = {
            "slow": traces_list,
            "error": error_traces_list,
            "total": len(traces_list) + len(error_traces_list),
        }

        # 告警信息 - 使用 get_alarms
        print("\n🚨 采集告警信息...")
        try:
            alarms = client.get_alarms(
                start_time=start_time,
                end_time=end_time,
            )
            print(f"  ✓ 找到 {len(alarms.get('msgs', []))} 条告警")
        except Exception as e:
            print(f"  ⚠ 采集失败: {e}")
            alarms = {"msgs": []}

        monitoring_data["alarms"] = alarms

        # 数据库信息 - 使用 get_all_databases
        print("\n💾 采集数据库信息...")
        try:
            databases = client.get_all_databases(
                start_time=start_time,
                end_time=end_time,
            )
            print(f"  ✓ 找到 {len(databases)} 个数据库")
        except Exception as e:
            print(f"  ⚠ 采集失败: {e}")
            databases = []

        monitoring_data["databases"] = databases

        # 拓扑信息 - 使用 get_global_topology
        print("\n🕸️  采集拓扑信息...")
        try:
            topology = client.get_global_topology(
                start_time=start_time,
                end_time=end_time,
            )
            node_count = len(topology.get("nodes", []))
            call_count = len(topology.get("calls", []))
            print(f"  ✓ 节点数: {node_count}, 调用关系: {call_count}")
            monitoring_data["topology"] = {
                "node_count": node_count,
                "call_count": call_count,
            }
        except Exception as e:
            print(f"  ⚠ 采集失败: {e}")
            monitoring_data["topology"] = {"node_count": 0, "call_count": 0}

        print("\n✅ 监控数据采集完成")
        return monitoring_data, start_time, end_time

    except Exception as e:
        print(f"\n❌ 采集监控数据失败: {e}")
        import traceback
        traceback.print_exc()
        return None


def analyze_monitoring_data(monitoring_data):
    """智能分析监控数据"""
    print("\n" + "=" * 80)
    print("步骤 2: 智能分析")
    print("=" * 80)

    try:
        print("\n🧠 初始化智能分析引擎...")
        analyzer = IntelligentAnalyzer()

        # 包装数据（与 run.py 中的修复一致）
        wrapped_monitor_data = {"trace_data": monitoring_data}

        print("🔍 开始分析...")
        run_id = f"verify_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        intelligent_result = analyzer.analyze(
            run_id=run_id,
            analysis_data={},  # 生产模式没有压测数据
            monitor_data=wrapped_monitor_data,
            performance_analysis=None,
        )

        print("\n✅ 智能分析完成")
        print(f"\n分析结果:")
        print(f"  🏥 健康度评分: {intelligent_result['health_score']}/100")
        print(f"  🐛 检测到瓶颈: {len(intelligent_result['bottlenecks'])} 个")
        print(f"  💡 优化建议: {len(intelligent_result['suggestions'])} 条")

        # 显示瓶颈摘要
        summary = intelligent_result["summary"]
        if summary["total_bottlenecks"] > 0:
            print(f"\n  瓶颈分布:")
            if summary["critical_issues"] > 0:
                print(f"    🔴 严重: {summary['critical_issues']} 个")
            if summary["high_issues"] > 0:
                print(f"    🟠 高风险: {summary['high_issues']} 个")
            if summary["medium_issues"] > 0:
                print(f"    🟡 中风险: {summary['medium_issues']} 个")
            if summary["low_issues"] > 0:
                print(f"    🟢 低风险: {summary['low_issues']} 个")

            # 显示前 3 个瓶颈
            print(f"\n  主要瓶颈:")
            for i, bottleneck in enumerate(intelligent_result["bottlenecks"][:3], 1):
                severity_icon = {
                    "critical": "🔴",
                    "high": "🟠",
                    "medium": "🟡",
                    "low": "🟢",
                }.get(bottleneck["severity"], "⚪")
                print(f"    {i}. {severity_icon} [{bottleneck['severity'].upper()}] {bottleneck['type']} - {bottleneck['target']}")
                print(f"       {bottleneck['evidence'][0] if bottleneck['evidence'] else '无详细信息'}")

            if len(intelligent_result["bottlenecks"]) > 3:
                print(f"    ... 还有 {len(intelligent_result['bottlenecks']) - 3} 个瓶颈，详见报告")

        return intelligent_result

    except Exception as e:
        print(f"\n❌ 智能分析失败: {e}")
        import traceback
        traceback.print_exc()
        return None


def generate_report(monitoring_data, intelligent_result, start_time, end_time, output_path=None):
    """生成监控报告"""
    print("\n" + "=" * 80)
    print("步骤 3: 生成报告")
    print("=" * 80)

    try:
        print("\n📝 生成 HTML 报告...")

        report_path = generate_production_report(
            monitoring_data=monitoring_data,
            intelligent_analysis=intelligent_result,
            start_time=start_time,
            end_time=end_time,
            output_path=output_path,
        )

        print(f"\n✅ 报告生成成功")
        print(f"\n📊 报告路径:")
        print(f"   {report_path}")

        return report_path

    except Exception as e:
        print(f"\n❌ 生成报告失败: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    """主函数"""
    # 解析命令行参数
    args = parse_args()

    # 获取配置
    if args.url:
        # 使用命令行参数
        start_time = None
        end_time = None

        if args.start and args.end:
            try:
                start_time = datetime.strptime(args.start, "%Y-%m-%d %H:%M:%S")
                end_time = datetime.strptime(args.end, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                print("❌ 时间格式错误，请使用格式: 2026-05-25 10:00:00")
                sys.exit(1)

        config = {
            "skywalking_url": args.url,
            "services": [s.strip() for s in args.service.split(",")] if args.service else None,
            "hours": args.hours,
            "start_time": start_time,
            "end_time": end_time,
        }
    else:
        # 交互式输入
        config = get_user_input()
        if not config:
            sys.exit(1)

    # 采集监控数据
    result = collect_monitoring_data(
        skywalking_url=config["skywalking_url"],
        services=config["services"],
        hours=config.get("hours"),
        start_time=config.get("start_time"),
        end_time=config.get("end_time"),
    )

    if not result:
        print("\n❌ 监控数据采集失败，无法继续")
        sys.exit(1)

    monitoring_data, start_time, end_time = result

    # 智能分析
    intelligent_result = analyze_monitoring_data(monitoring_data)

    if not intelligent_result:
        print("\n❌ 智能分析失败，无法继续")
        sys.exit(1)

    # 生成报告
    report_path = generate_report(
        monitoring_data=monitoring_data,
        intelligent_result=intelligent_result,
        start_time=start_time,
        end_time=end_time,
        output_path=args.output if hasattr(args, 'output') else None,
    )

    if not report_path:
        print("\n❌ 报告生成失败")
        sys.exit(1)

    # 最终总结
    print("\n" + "=" * 80)
    print("🎉 验证完成！")
    print("=" * 80)

    print(f"\n验证结果:")
    print(f"  ✅ 数据采集: 成功")
    print(f"  ✅ 智能分析: 成功")
    print(f"  ✅ 报告生成: 成功")

    print(f"\n健康度评分: {intelligent_result['health_score']}/100")

    if intelligent_result["health_score"] >= 80:
        print("  🟢 系统运行良好")
    elif intelligent_result["health_score"] >= 60:
        print("  🟡 系统存在一些问题，建议关注")
    elif intelligent_result["health_score"] >= 40:
        print("  🟠 系统存在较多问题，需要优化")
    else:
        print("  🔴 系统存在严重问题，需要立即处理")

    print(f"\n📊 查看详细报告:")
    print(f"   {report_path}")

    print("\n提示：用浏览器打开报告文件查看完整的监控分析结果")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ 用户中断操作")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 程序执行出错: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

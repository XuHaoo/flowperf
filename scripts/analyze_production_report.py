#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2026/05/22
# @Author  : xuhaoo
# @File    : analyze_production_report.py
# @Software: PyCharm

"""
生产环境监控分析 - 生成完整的 Beauty Report

这是生产监控分析的统一入口，可以：
1. 采集指定时间范围的 SkyWalking 监控数据
2. 生成包含完整监控数据的 beauty_report HTML 报告
3. 支持多种时间范围选择（最近N小时、昨天、自定义时间段）
"""

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

import os

from db.db_manager import DBManager
from monitor.skywalking_client import SkyWalkingClient
from runner.report_generator import generate
from utils.logger import get_logger

logger = get_logger(__name__)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="生产环境监控分析 - 生成 Beauty Report",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:

  # 分析最近1小时的生产监控数据
  python scripts/analyze_production_report.py --last 1h

  # 分析最近30分钟
  python scripts/analyze_production_report.py --last 30m

  # 分析昨天全天
  python scripts/analyze_production_report.py --yesterday

  # 分析指定时间段
  python scripts/analyze_production_report.py \\
    --start "2026-05-22 09:00:00" \\
    --end "2026-05-22 10:00:00"

  # 指定服务（默认分析所有服务）
  python scripts/analyze_production_report.py --last 1h --services property customer-search

  # 指定输出文件名
  python scripts/analyze_production_report.py --last 1h --output my_report.html

  # 保存监控数据为 JSON（用于调试）
  python scripts/analyze_production_report.py --last 1h --save-json monitoring_data.json

生成的报告包含：
  - 服务性能排行
  - JVM 监控指标（堆内存、CPU、GC、线程）
  - 告警信息
  - 慢请求追踪
  - 错误请求追踪
  - 数据库连接
  - 服务拓扑
        """,
    )

    # 时间范围参数（互斥）
    time_group = parser.add_mutually_exclusive_group(required=True)
    time_group.add_argument("--start", type=str, help='开始时间，格式: "YYYY-MM-DD HH:MM:SS"')
    time_group.add_argument(
        "--last", type=str, help="分析最近时间，格式: 1h (小时), 30m (分钟), 1d (天)"
    )
    time_group.add_argument("--yesterday", action="store_true", help="分析昨天全天")

    parser.add_argument(
        "--end", type=str, help='结束时间，格式: "YYYY-MM-DD HH:MM:SS" (仅与 --start 配合使用)'
    )

    parser.add_argument(
        "--services", type=str, nargs="+", help="服务列表，多个服务用空格分隔。不指定则分析所有服务"
    )

    parser.add_argument(
        "--output",
        type=str,
        help="输出 HTML 报告文件名（默认: production_report_YYYYMMDD_HHMMSS.html）",
    )

    parser.add_argument("--save-json", type=str, help="保存监控数据为 JSON 文件（用于调试）")

    parser.add_argument("--verbose", action="store_true", help="显示详细日志")

    return parser.parse_args()


def parse_time_duration(duration_str: str) -> timedelta:
    """
    解析时间长度字符串

    Args:
        duration_str: 时间长度字符串，如 "1h", "30m", "2d"

    Returns:
        timedelta 对象
    """
    duration_str = duration_str.strip().lower()

    if duration_str.endswith("h"):
        hours = int(duration_str[:-1])
        return timedelta(hours=hours)
    elif duration_str.endswith("m"):
        minutes = int(duration_str[:-1])
        return timedelta(minutes=minutes)
    elif duration_str.endswith("d"):
        days = int(duration_str[:-1])
        return timedelta(days=days)
    else:
        raise ValueError(f"无效的时间格式: {duration_str}，应为 1h, 30m, 或 1d")


def calculate_time_range(args):
    """
    根据参数计算时间范围

    Returns:
        (start_time, end_time) 元组
    """
    if args.start:
        if not args.end:
            print("错误: 使用 --start 时必须指定 --end")
            sys.exit(1)

        start_time = datetime.strptime(args.start, "%Y-%m-%d %H:%M:%S")
        end_time = datetime.strptime(args.end, "%Y-%m-%d %H:%M:%S")

    elif args.last:
        duration = parse_time_duration(args.last)
        end_time = datetime.now()
        start_time = end_time - duration

    elif args.yesterday:
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start_time = today - timedelta(days=1)
        end_time = today

    else:
        print("错误: 必须指定时间范围")
        sys.exit(1)

    return start_time, end_time


def collect_skywalking_data(start_time: datetime, end_time: datetime, services: list = None):
    """
    采集 SkyWalking 监控数据

    Args:
        start_time: 开始时间
        end_time: 结束时间
        services: 服务列表，None 表示所有服务

    Returns:
        监控数据字典
    """
    print(f"\n[1/5] 连接 SkyWalking...")

    # 从环境变量获取 SkyWalking 地址，默认使用 UAT 环境
    skywalking_url = os.getenv("SKYWALKING_URL", "http://192.0.2.2:9080")
    print(f"      SkyWalking 地址: {skywalking_url}")

    client = SkyWalkingClient(oap_url=skywalking_url)

    print(f"[2/5] 获取服务列表...")
    all_services = client.get_all_services()

    if services:
        # 过滤指定的服务
        service_list = [s for s in all_services if s["name"] in services]
        if not service_list:
            print(f"警告: 未找到指定的服务 {services}")
            service_list = all_services
    else:
        service_list = all_services

    print(f"      找到 {len(service_list)} 个服务")

    # 构建监控数据结构
    monitoring_data = {
        "time_range": {
            "start": start_time.strftime("%Y-%m-%d %H:%M:%S"),
            "end": end_time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "services": {"list": service_list},
        "jvm_metrics": {},
        "databases": [],
        "alarms": {"msgs": []},
        "traces": {"total": 0, "slow": [], "error": []},
        "topology": {"nodes": [], "calls": []},
    }

    print(f"[3/5] 采集服务监控数据...")
    for service in service_list:
        service_name = service["name"]
        print(f"      - {service_name}")

        try:
            # 获取服务实例
            instances = client.get_service_instances(service_name, start_time, end_time)
            monitoring_data["services"][service_name] = {
                "id": service["id"],
                "instances": instances,
            }

            # 获取 JVM 监控数据
            if instances:
                instance_name = instances[0]["name"]
                jvm_data = client.get_service_instance_jvm_metrics(
                    service_name, instance_name, start_time, end_time
                )
                if jvm_data:
                    monitoring_data["jvm_metrics"][service_name] = jvm_data

        except Exception as e:
            logger.warning(f"采集服务 {service_name} 数据失败: {e}")

    print(f"[4/5] 采集告警和调用链数据...")
    try:
        # 获取告警
        alarms = client.get_alarms(start_time, end_time)
        monitoring_data["alarms"] = alarms

        # 获取调用链（慢请求和错误请求）
        traces = client.query_basic_traces(
            start_time=start_time,
            end_time=end_time,
            min_duration=5000,  # 5秒以上的慢请求
            page_size=10,
        )
        monitoring_data["traces"]["slow"] = traces.get("traces", [])
        monitoring_data["traces"]["total"] = traces.get("total", 0)

        error_traces = client.query_basic_traces(
            start_time=start_time, end_time=end_time, trace_state="ERROR", page_size=10
        )
        monitoring_data["traces"]["error"] = error_traces.get("traces", [])

        # 获取数据库列表
        databases = client.get_all_databases(start_time, end_time)
        monitoring_data["databases"] = databases

        # 获取全局拓扑
        topology = client.get_global_topology(start_time, end_time)
        monitoring_data["topology"] = topology

    except Exception as e:
        logger.warning(f"采集告警/调用链数据失败: {e}")

    print(f"[5/5] 数据采集完成")
    print(f"      - 服务: {len(service_list)} 个")
    print(f"      - 告警: {len(monitoring_data['alarms'].get('msgs', []))} 条")
    print(f"      - 慢请求: {len(monitoring_data['traces']['slow'])} 条")
    print(f"      - 错误请求: {len(monitoring_data['traces']['error'])} 条")
    print(f"      - 数据库: {len(monitoring_data['databases'])} 个")

    return monitoring_data


def generate_report(monitoring_data: dict, output_path: str):
    """
    生成 Beauty Report

    Args:
        monitoring_data: 监控数据
        output_path: 输出文件路径
    """
    print(f"\n生成 Beauty Report...")

    # 创建数据库管理器
    db = DBManager()

    # 生成 run_id
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 保存监控数据到数据库
    try:
        data_json = json.dumps(monitoring_data, ensure_ascii=False, default=str)
        db.save_skywalking_metrics(run_id, data_json)
        print(f"      监控数据已保存到数据库 (run_id: {run_id})")
    except Exception as e:
        logger.warning(f"保存监控数据到数据库失败: {e}")

    # 生成报告（通过 current_run_id 从数据库读取 SkyWalking 数据）
    try:
        # 创建空的 CSV 文件（因为这是纯监控报告，没有压测数据）
        import tempfile
        from pathlib import Path

        temp_dir = Path(tempfile.gettempdir())
        stats_csv = temp_dir / f"empty_stats_{run_id}.csv"
        history_csv = temp_dir / f"empty_history_{run_id}.csv"

        # 创建空的 CSV 文件
        stats_csv.write_text(
            "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%\n"
        )
        history_csv.write_text(
            "Timestamp,User Count,Type,Name,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%,Total Request Count,Total Failure Count,Total Median Response Time,Total Average Response Time,Total Min Response Time,Total Max Response Time,Total Average Content Size\n"
        )

        report_path = generate(
            stats_csv=stats_csv,
            history_csv=history_csv,
            output_path=Path(output_path),
            current_run_id=run_id,
        )

        # 清理临时文件
        stats_csv.unlink(missing_ok=True)
        history_csv.unlink(missing_ok=True)

        print(f"\n✅ 报告生成成功: {report_path}")
        return report_path
    except Exception as e:
        logger.error(f"生成报告失败: {e}", exc_info=True)
        print(f"\n❌ 生成报告失败: {e}")
        sys.exit(1)


def main():
    """主函数"""
    args = parse_args()

    # 设置日志级别
    if args.verbose:
        import logging

        logging.getLogger().setLevel(logging.DEBUG)

    # 设置输出编码（Windows 兼容）
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 80)
    print("生产环境监控分析 - Beauty Report 生成器")
    print("=" * 80)

    try:
        # 计算时间范围
        start_time, end_time = calculate_time_range(args)
        print(f"\n分析时间范围:")
        print(f"  开始: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  结束: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  时长: {(end_time - start_time).total_seconds() / 3600:.1f} 小时")

        if args.services:
            print(f"\n指定服务: {', '.join(args.services)}")

        # 采集监控数据
        monitoring_data = collect_skywalking_data(start_time, end_time, args.services)

        # 保存 JSON（如果指定）
        if args.save_json:
            with open(args.save_json, "w", encoding="utf-8") as f:
                json.dump(monitoring_data, f, ensure_ascii=False, indent=2, default=str)
            print(f"\n监控数据已保存: {args.save_json}")

        # 生成报告
        output_path = (
            args.output or f"production_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        )
        generate_report(monitoring_data, output_path)

        print("\n" + "=" * 80)
        print("分析完成！")
        print("=" * 80)

    except KeyboardInterrupt:
        print("\n\n⚠️  分析已中断")
        sys.exit(130)

    except Exception as e:
        logger.error(f"分析失败: {e}", exc_info=True)
        print(f"\n❌ 分析失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

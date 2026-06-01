#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2026/05/21
# @Author  : xuhaoo
# @File    : analyze_production.py
# @Software: PyCharm

"""
生产环境性能分析命令行工具

用于分析生产环境的性能数据，无需运行压测
"""

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from analyzer.production_analyzer import ProductionAnalyzer
from utils.logger import get_logger

logger = get_logger(__name__)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="生产环境性能分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:

  # 分析指定时间段
  python scripts/analyze_production.py \\
    --start "2026-05-20 14:00:00" \\
    --end "2026-05-20 15:00:00" \\
    --services user-biz order-biz

  # 分析最近1小时
  python scripts/analyze_production.py --last 1h

  # 分析最近30分钟
  python scripts/analyze_production.py --last 30m

  # 分析昨天全天
  python scripts/analyze_production.py --yesterday

  # 自动检测异常并分析
  python scripts/analyze_production.py --auto-detect --last 24h

  # 指定输出文件
  python scripts/analyze_production.py --last 1h --output report.json

  # 生成 HTML 报告
  python scripts/analyze_production.py --last 1h --html report.html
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
        "--auto-detect", action="store_true", default=True, help="自动检测异常时段（默认开启）"
    )

    parser.add_argument("--no-auto-detect", action="store_true", help="禁用自动检测异常时段")

    parser.add_argument("--output", type=str, help="输出 JSON 文件路径")

    parser.add_argument("--html", type=str, help="输出 HTML 报告路径")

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


def print_report_summary(report: dict):
    """打印报告摘要"""
    print("\n" + "=" * 80)
    print("生产环境性能分析报告")
    print("=" * 80)

    print(f"\n📅 分析时间范围:")
    print(f"   开始: {report['start_time']}")
    print(f"   结束: {report['end_time']}")

    print(f"\n🔍 分析服务: {', '.join(report['services'])}")

    print(f"\n📊 健康度评分: {report['health_score']}/100")

    # 健康度等级
    score = report["health_score"]
    if score >= 90:
        health_level = "优秀 ✅"
    elif score >= 75:
        health_level = "良好 ✓"
    elif score >= 60:
        health_level = "一般 ⚠️"
    else:
        health_level = "较差 ❌"

    print(f"   等级: {health_level}")

    # 异常时段
    anomalies = report.get("anomalies", [])
    if anomalies:
        print(f"\n⚠️  检测到 {len(anomalies)} 个异常时段:")
        for i, anomaly in enumerate(anomalies[:5], 1):  # 只显示前5个
            severity_icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(
                anomaly["severity"], "⚪"
            )

            print(
                f"   {i}. {severity_icon} [{anomaly['severity'].upper()}] "
                f"{anomaly['anomaly_type']} - "
                f"持续 {anomaly['duration']}秒 "
                f"(偏离度: {anomaly['deviation']:.1%})"
            )

        if len(anomalies) > 5:
            print(f"   ... 还有 {len(anomalies) - 5} 个异常")
    else:
        print("\n✅ 未检测到异常时段")

    # 性能瓶颈
    bottlenecks = report.get("bottlenecks", [])
    if bottlenecks:
        print(f"\n🔍 发现 {len(bottlenecks)} 个性能瓶颈:")
        for i, bottleneck in enumerate(bottlenecks[:5], 1):
            severity_icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(
                bottleneck["severity"], "⚪"
            )

            print(f"   {i}. {severity_icon} [{bottleneck['type']}] {bottleneck['target']}")
            if bottleneck.get("suggestion"):
                print(f"      建议: {bottleneck['suggestion'][:80]}...")
    else:
        print("\n✅ 未发现明显瓶颈")

    # 优化建议
    suggestions = report.get("suggestions", [])
    if suggestions:
        print(f"\n💡 优化建议 ({len(suggestions)} 条):")
        for i, suggestion in enumerate(suggestions[:3], 1):
            print(f"   {i}. {suggestion.get('title', '优化建议')}")
            if suggestion.get("actions"):
                for action in suggestion["actions"][:2]:
                    print(f"      - {action}")
        if len(suggestions) > 3:
            print(f"   ... 还有 {len(suggestions) - 3} 条建议")

    print(f"\n📝 摘要: {report.get('summary', '分析完成')}")

    print("\n" + "=" * 80)


def save_json_report(report: dict, output_path: str):
    """保存 JSON 报告"""
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        print(f"\n✅ JSON 报告已保存: {output_path}")
    except Exception as e:
        logger.error(f"保存 JSON 报告失败: {e}")
        print(f"\n❌ 保存 JSON 报告失败: {e}")


def generate_html_report(report: dict, output_path: str):
    """生成 HTML 报告"""
    try:
        from runner.report_generator import ReportGenerator

        generator = ReportGenerator()

        # 构建 HTML 内容
        html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>生产环境性能分析报告</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background: #f5f5f5;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 30px;
        }}
        .header h1 {{
            margin: 0 0 10px 0;
        }}
        .score {{
            font-size: 48px;
            font-weight: bold;
            margin: 20px 0;
        }}
        .section {{
            background: white;
            padding: 25px;
            margin-bottom: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .section h2 {{
            margin-top: 0;
            color: #667eea;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
        }}
        .anomaly-item, .bottleneck-item {{
            padding: 15px;
            margin: 10px 0;
            border-left: 4px solid #ddd;
            background: #f9f9f9;
        }}
        .critical {{ border-left-color: #e74c3c; }}
        .high {{ border-left-color: #f39c12; }}
        .medium {{ border-left-color: #f1c40f; }}
        .low {{ border-left-color: #2ecc71; }}
        .badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
            margin-right: 5px;
        }}
        .badge-critical {{ background: #e74c3c; color: white; }}
        .badge-high {{ background: #f39c12; color: white; }}
        .badge-medium {{ background: #f1c40f; color: #333; }}
        .badge-low {{ background: #2ecc71; color: white; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>🔍 生产环境性能分析报告</h1>
        <p>分析时间: {report['start_time']} ~ {report['end_time']}</p>
        <p>分析服务: {', '.join(report['services'])}</p>
        <div class="score">健康度评分: {report['health_score']}/100</div>
    </div>

    <div class="section">
        <h2>📊 分析摘要</h2>
        <p>{report.get('summary', '分析完成')}</p>
    </div>
"""

        # 异常时段
        anomalies = report.get("anomalies", [])
        if anomalies:
            html_content += """
    <div class="section">
        <h2>⚠️ 异常时段</h2>
"""
            for anomaly in anomalies:
                html_content += f"""
        <div class="anomaly-item {anomaly['severity']}">
            <span class="badge badge-{anomaly['severity']}">{anomaly['severity'].upper()}</span>
            <strong>{anomaly['anomaly_type']}</strong>
            <p>时间: {anomaly['start_time']} ~ {anomaly['end_time']} (持续 {anomaly['duration']}秒)</p>
            <p>偏离度: {anomaly['deviation']:.1%}</p>
        </div>
"""
            html_content += "    </div>\n"

        # 性能瓶颈
        bottlenecks = report.get("bottlenecks", [])
        if bottlenecks:
            html_content += """
    <div class="section">
        <h2>🔍 性能瓶颈</h2>
"""
            for bottleneck in bottlenecks:
                html_content += f"""
        <div class="bottleneck-item {bottleneck['severity']}">
            <span class="badge badge-{bottleneck['severity']}">{bottleneck['severity'].upper()}</span>
            <strong>[{bottleneck['type']}] {bottleneck['target']}</strong>
            <p>{bottleneck.get('suggestion', '')}</p>
        </div>
"""
            html_content += "    </div>\n"

        html_content += """
</body>
</html>
"""

        # 保存 HTML
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        print(f"\n✅ HTML 报告已保存: {output_path}")

    except Exception as e:
        logger.error(f"生成 HTML 报告失败: {e}")
        print(f"\n❌ 生成 HTML 报告失败: {e}")


def main():
    """主函数"""
    args = parse_args()

    # 设置日志级别
    if args.verbose:
        import logging

        logging.getLogger().setLevel(logging.DEBUG)

    print("\n🚀 启动生产环境性能分析...")

    try:
        # 创建分析器
        analyzer = ProductionAnalyzer()

        # 确定时间范围
        if args.start:
            if not args.end:
                print("❌ 错误: 使用 --start 时必须指定 --end")
                sys.exit(1)

            report = analyzer.analyze_time_range(
                start_str=args.start, end_str=args.end, services=args.services
            )

        elif args.last:
            duration = parse_time_duration(args.last)
            hours = duration.total_seconds() / 3600

            report = analyzer.analyze_recent(hours=hours, services=args.services)

        elif args.yesterday:
            report = analyzer.analyze_yesterday(services=args.services)

        else:
            print("❌ 错误: 必须指定时间范围")
            sys.exit(1)

        # 打印报告摘要
        print_report_summary(report)

        # 保存 JSON 报告
        if args.output:
            save_json_report(report, args.output)

        # 生成 HTML 报告
        if args.html:
            generate_html_report(report, args.html)

        # 根据健康度评分返回退出码
        if report["health_score"] < 60:
            sys.exit(2)  # 健康度较差
        elif report["health_score"] < 75:
            sys.exit(1)  # 健康度一般
        else:
            sys.exit(0)  # 健康度良好

    except KeyboardInterrupt:
        print("\n\n⚠️  分析已中断")
        sys.exit(130)

    except Exception as e:
        logger.error(f"分析失败: {e}", exc_info=True)
        print(f"\n❌ 分析失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

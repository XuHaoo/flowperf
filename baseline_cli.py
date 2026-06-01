# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : baseline_cli.py
# @Software: PyCharm

"""
性能基线管理命令行工具
"""

import argparse
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent))

from analyzer.baseline_manager import BaselineManager, BaselineThreshold
from db import DBManager
from utils.logger import get_logger

logger = get_logger(__name__)


def cmd_set_baseline(args):
    """设置基线"""
    manager = BaselineManager()

    threshold = BaselineThreshold(
        median_rt_max=args.median_rt_max,
        p95_rt_max=args.p95_rt_max,
        p99_rt_max=args.p99_rt_max,
        success_rate_min=args.success_rate_min,
        degradation_threshold=args.degradation_threshold,
    )

    baseline = manager.set_baseline(
        run_id=args.run_id,
        name=args.name,
        description=args.description or "",
        threshold=threshold,
    )

    if baseline:
        print(f"\n✅ 基线设置成功！")
        print(f"   基线ID: {baseline.baseline_id}")
        print(f"   基线名称: {baseline.name}")
        print(f"   关联运行: {baseline.run_id}")
        print(f"   接口数量: {len(baseline.metrics)}")
        print(f"\n   整体指标:")
        print(f"     中位数响应时间: {baseline.overall_metrics['median_rt']:.2f}ms")
        print(f"     P95 响应时间: {baseline.overall_metrics['p95_rt']:.2f}ms")
        print(f"     成功率: {baseline.overall_metrics['success_rate']:.2f}%")
        print(f"\n   阈值配置:")
        if threshold.median_rt_max:
            print(f"     中位数响应时间上限: {threshold.median_rt_max}ms")
        if threshold.p95_rt_max:
            print(f"     P95 响应时间上限: {threshold.p95_rt_max}ms")
        print(f"     最低成功率: {threshold.success_rate_min}%")
        print(f"     性能退化阈值: {threshold.degradation_threshold}%")
    else:
        print("❌ 基线设置失败")
        sys.exit(1)


def cmd_list_baselines(args):
    """列出所有基线"""
    manager = BaselineManager()
    baselines = manager.list_baselines()

    if not baselines:
        print("暂无基线")
        return

    print(f"\n共 {len(baselines)} 个基线:\n")
    print(f"{'基线ID':<30} {'名称':<20} {'运行ID':<20} {'创建时间':<20}")
    print("-" * 100)

    for baseline in baselines:
        print(
            f"{baseline['baseline_id']:<30} {baseline['name']:<20} {baseline['run_id']:<20} {baseline['created_at']:<20}"
        )


def cmd_compare(args):
    """对比当前结果与基线"""
    manager = BaselineManager()

    result = manager.compare_with_baseline(
        baseline_id=args.baseline_id,
        current_run_id=args.run_id,
    )

    if not result:
        print("❌ 对比失败")
        sys.exit(1)

    print("\n" + "=" * 80)
    print(f"  基线对比结果")
    print("=" * 80)
    print(f"  基线: {result.baseline.name} ({result.baseline.baseline_id})")
    print(f"  当前运行: {result.current_run_id}")
    print(f"  结果: {'✅ 通过' if result.passed else '❌ 未通过'}")
    print("-" * 80)

    # 整体性能变化
    print(f"\n  整体性能变化:")
    if result.overall_median_rt_change_pct is not None:
        symbol = "📈" if result.overall_median_rt_change_pct > 0 else "📉"
        print(f"    {symbol} 中位数响应时间: {result.overall_median_rt_change_pct:+.1f}%")
    if result.overall_p95_rt_change_pct is not None:
        symbol = "📈" if result.overall_p95_rt_change_pct > 0 else "📉"
        print(f"    {symbol} P95 响应时间: {result.overall_p95_rt_change_pct:+.1f}%")
    if result.overall_success_rate_change_pct is not None:
        symbol = "📈" if result.overall_success_rate_change_pct > 0 else "📉"
        print(f"    {symbol} 成功率: {result.overall_success_rate_change_pct:+.1f}%")

    # 摘要
    print(f"\n  摘要:")
    print(f"    发现问题: {result.summary['total_issues']} 个")
    print(f"      - 错误: {result.summary['errors']} 个")
    print(f"      - 警告: {result.summary['warnings']} 个")
    print(f"    性能退化接口: {result.summary['degraded_apis_count']} 个")
    print(f"    性能改进接口: {result.summary['improved_apis_count']} 个")
    print(f"    新增接口: {result.summary['new_apis_count']} 个")
    print(f"    删除接口: {result.summary['removed_apis_count']} 个")

    # 问题详情
    if result.issues:
        print(f"\n  问题详情:")
        for i, issue in enumerate(result.issues, 1):
            level_icon = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}.get(issue.level, "•")
            print(f"    {i}. {level_icon} [{issue.category}] {issue.message}")
            if issue.api_name:
                print(f"       接口: {issue.api_name}")

    # 退化接口详情
    if result.degraded_apis and args.verbose:
        print(f"\n  性能退化接口详情:")
        for api in result.degraded_apis[:10]:  # 最多显示 10 个
            print(f"    • {api['api_name']}")
            print(
                f"      中位数: {api['baseline_median_rt']:.1f}ms → {api['current_median_rt']:.1f}ms ({api['median_change_pct']:+.1f}%)"
            )
            print(
                f"      P95: {api['baseline_p95_rt']:.1f}ms → {api['current_p95_rt']:.1f}ms ({api['p95_change_pct']:+.1f}%)"
            )
            print(f"      原因: {'; '.join(api['reasons'])}")

    # 改进接口
    if result.improved_apis and args.verbose:
        print(f"\n  性能改进接口 (TOP 5):")
        for api in result.improved_apis[:5]:
            print(f"    • {api['api_name']}")
            print(
                f"      中位数: {api['baseline_median_rt']:.1f}ms → {api['current_median_rt']:.1f}ms (改进 {api['improvement_pct']:.1f}%)"
            )

    print("=" * 80 + "\n")

    # 如果未通过，返回非零退出码（用于 CI/CD）
    if not result.passed:
        sys.exit(1)


def cmd_trend(args):
    """趋势分析"""
    manager = BaselineManager()

    # 如果没有指定 run_ids，从数据库获取最近的 N 次
    if not args.run_ids:
        db = DBManager()
        recent_runs = db.get_recent_test_runs(limit=args.count or 5)
        run_ids = [run.run_id for run in recent_runs]
    else:
        run_ids = args.run_ids

    if len(run_ids) < 2:
        print("❌ 至少需要 2 次测试记录才能进行趋势分析")
        sys.exit(1)

    result = manager.analyze_trend(run_ids=run_ids)

    if not result:
        print("❌ 趋势分析失败")
        sys.exit(1)

    print("\n" + "=" * 80)
    print(f"  趋势分析结果")
    print("=" * 80)
    print(f"  分析运行数: {len(result.run_ids)}")
    print(f"  趋势: {result.trend}")
    print(f"  连续退化次数: {result.consecutive_degradations}")
    print("-" * 80)

    # 指标趋势
    print(f"\n  指标趋势:")
    for metric_name, values in result.metrics_trend.items():
        if values:
            first = values[0]
            last = values[-1]
            change = ((last - first) / first * 100) if first > 0 else 0
            symbol = "📈" if change > 0 else "📉" if change < 0 else "➡️"
            print(f"    {symbol} {metric_name}: {first:.2f} → {last:.2f} ({change:+.1f}%)")

    # 问题
    if result.issues:
        print(f"\n  发现的问题:")
        for i, issue in enumerate(result.issues, 1):
            level_icon = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}.get(issue.level, "•")
            print(f"    {i}. {level_icon} {issue.message}")

    print("=" * 80 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="性能基线管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # set 命令
    parser_set = subparsers.add_parser("set", help="设置性能基线")
    parser_set.add_argument("run_id", help="测试运行ID")
    parser_set.add_argument("name", help="基线名称")
    parser_set.add_argument("--description", help="描述")
    parser_set.add_argument("--median-rt-max", type=float, help="中位数响应时间上限(ms)")
    parser_set.add_argument("--p95-rt-max", type=float, help="P95响应时间上限(ms)")
    parser_set.add_argument("--p99-rt-max", type=float, help="P99响应时间上限(ms)")
    parser_set.add_argument("--success-rate-min", type=float, default=99.0, help="最低成功率(%%)")
    parser_set.add_argument(
        "--degradation-threshold", type=float, default=10.0, help="性能退化阈值(%%)"
    )
    parser_set.set_defaults(func=cmd_set_baseline)

    # list 命令
    parser_list = subparsers.add_parser("list", help="列出所有基线")
    parser_list.set_defaults(func=cmd_list_baselines)

    # compare 命令
    parser_compare = subparsers.add_parser("compare", help="对比当前结果与基线")
    parser_compare.add_argument("baseline_id", help="基线ID")
    parser_compare.add_argument("run_id", help="当前测试运行ID")
    parser_compare.add_argument("-v", "--verbose", action="store_true", help="显示详细信息")
    parser_compare.set_defaults(func=cmd_compare)

    # trend 命令
    parser_trend = subparsers.add_parser("trend", help="趋势分析")
    parser_trend.add_argument("--run-ids", nargs="+", help="测试运行ID列表（按时间顺序）")
    parser_trend.add_argument("--count", type=int, help="分析最近N次测试（如果未指定run-ids）")
    parser_trend.set_defaults(func=cmd_trend)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()

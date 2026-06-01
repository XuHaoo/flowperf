#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2026/05/11
# @Author  : xuhaoo
# @File    : compare.py
# @Software: PyCharm

"""
历史对比命令行工具

使用示例：
    # 查看历史运行记录
    python compare.py --list

    # 对比最近两次运行
    python compare.py --compare latest

    # 对比指定的两次运行
    python compare.py --compare 20260509_172408 20260511_153020

    # 对比指定版本标签
    python compare.py --compare-version v1.1.0 v1.2.0

    # 生成HTML对比报告
    python compare.py --compare latest --output report.html
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from analyzer.history_comparator import ComparisonResult, HistoryComparator
from db import DBManager
from utils.logger import get_logger

logger = get_logger(__name__)


def list_test_runs(db: DBManager, limit: int = 20):
    """列出历史测试运行记录"""
    runs = db.get_latest_test_runs(limit)

    if not runs:
        logger.info("暂无测试运行记录")
        return

    logger.info("")
    logger.info("=" * 120)
    logger.info("历史测试运行记录")
    logger.info("=" * 120)
    logger.info(
        f"{'序号':<4} {'运行ID':<20} {'运行时间':<20} {'版本标签':<15} "
        f"{'用户数':<8} {'持续时间':<10} {'网关地址':<30}"
    )
    logger.info("-" * 120)

    for idx, run in enumerate(runs, 1):
        run_time_str = run.run_time.strftime("%Y-%m-%d %H:%M:%S") if run.run_time else "N/A"
        version_tag = run.version_tag or "-"
        users = str(run.users) if run.users else "-"
        duration = f"{run.duration}s" if run.duration else "-"
        gateway = run.gateway_host or "-"

        logger.info(
            f"{idx:<4} {run.run_id:<20} {run_time_str:<20} {version_tag:<15} "
            f"{users:<8} {duration:<10} {gateway:<30}"
        )

    logger.info("=" * 120)
    logger.info(f"共 {len(runs)} 条记录")
    logger.info("")


def compare_runs(
    db: DBManager,
    baseline_id: str,
    current_id: str,
    output_file: Optional[Path] = None,
):
    """对比两次测试运行"""
    comparator = HistoryComparator(db)
    result = comparator.compare_runs(baseline_id, current_id)

    if not result:
        logger.error("对比失败，请检查运行ID是否正确")
        return

    # 打印对比结果到终端
    print_comparison_result(result)

    # 生成HTML报告
    if output_file:
        generate_html_report(result, output_file)
        logger.info(f"✅ HTML对比报告已生成: {output_file}")


def print_comparison_result(result: ComparisonResult):
    """打印对比结果到终端"""
    logger.info("")
    logger.info("=" * 100)
    logger.info("性能对比报告")
    logger.info("=" * 100)

    # 基本信息
    logger.info("")
    logger.info("【测试运行信息】")
    logger.info(f"  基线版本: {result.baseline_run.run_id}")
    logger.info(f"    - 运行时间: {result.baseline_run.run_time}")
    logger.info(f"    - 版本标签: {result.baseline_run.version_tag or '无'}")
    logger.info(f"    - 接口数量: {result.total_apis_baseline}")
    logger.info("")
    logger.info(f"  当前版本: {result.current_run.run_id}")
    logger.info(f"    - 运行时间: {result.current_run.run_time}")
    logger.info(f"    - 版本标签: {result.current_run.version_tag or '无'}")
    logger.info(f"    - 接口数量: {result.total_apis_current}")

    # 整体性能变化
    logger.info("")
    logger.info("【整体性能变化】")
    if result.overall_median_rt_change_pct is not None:
        change_symbol = "📈" if result.overall_median_rt_change_pct > 0 else "📉"
        logger.info(
            f"  中位数响应时间: {change_symbol} {result.overall_median_rt_change_pct:+.2f}%"
        )
    if result.overall_p95_rt_change_pct is not None:
        change_symbol = "📈" if result.overall_p95_rt_change_pct > 0 else "📉"
        logger.info(f"  P95 响应时间  : {change_symbol} {result.overall_p95_rt_change_pct:+.2f}%")
    if result.overall_rps_change_pct is not None:
        change_symbol = "📈" if result.overall_rps_change_pct > 0 else "📉"
        logger.info(f"  总 RPS        : {change_symbol} {result.overall_rps_change_pct:+.2f}%")

    # 接口变化统计
    logger.info("")
    logger.info("【接口变化统计】")
    logger.info(f"  ✅ 性能提升: {len(result.improved_apis)} 个")
    logger.info(f"  ⚠️  性能下降: {len(result.degraded_apis)} 个")
    logger.info(f"  ➕ 新增接口: {len(result.new_apis)} 个")
    logger.info(f"  ➖ 删除接口: {len(result.removed_apis)} 个")
    logger.info(f"  ⏸️  无明显变化: {len(result.unchanged_apis)} 个")

    # 性能下降的接口（重点关注）
    if result.degraded_apis:
        logger.info("")
        logger.info("【⚠️  性能下降的接口】")
        logger.info("-" * 100)
        logger.info(f"{'接口名称':<50} {'中位数RT变化':<15} {'P95 RT变化':<15} {'RPS变化':<15}")
        logger.info("-" * 100)

        for api in sorted(
            result.degraded_apis, key=lambda x: x.median_rt_change_pct or 0, reverse=True
        ):
            median_change = (
                f"{api.median_rt_change_pct:+.2f}%" if api.median_rt_change_pct else "N/A"
            )
            p95_change = f"{api.p95_rt_change_pct:+.2f}%" if api.p95_rt_change_pct else "N/A"
            rps_change = f"{api.rps_change_pct:+.2f}%" if api.rps_change_pct else "N/A"

            api_name = api.api_name[:48] + ".." if len(api.api_name) > 50 else api.api_name
            logger.info(f"{api_name:<50} {median_change:<15} {p95_change:<15} {rps_change:<15}")

    # 性能提升的接口
    if result.improved_apis:
        logger.info("")
        logger.info("【✅ 性能提升的接口】")
        logger.info("-" * 100)
        logger.info(f"{'接口名称':<50} {'中位数RT变化':<15} {'P95 RT变化':<15} {'RPS变化':<15}")
        logger.info("-" * 100)

        for api in sorted(result.improved_apis, key=lambda x: x.median_rt_change_pct or 0)[:10]:
            median_change = (
                f"{api.median_rt_change_pct:+.2f}%" if api.median_rt_change_pct else "N/A"
            )
            p95_change = f"{api.p95_rt_change_pct:+.2f}%" if api.p95_rt_change_pct else "N/A"
            rps_change = f"{api.rps_change_pct:+.2f}%" if api.rps_change_pct else "N/A"

            api_name = api.api_name[:48] + ".." if len(api.api_name) > 50 else api.api_name
            logger.info(f"{api_name:<50} {median_change:<15} {p95_change:<15} {rps_change:<15}")

        if len(result.improved_apis) > 10:
            logger.info(f"  ... 还有 {len(result.improved_apis) - 10} 个接口性能提升")

    # 新增接口
    if result.new_apis:
        logger.info("")
        logger.info("【➕ 新增接口】")
        for api in result.new_apis[:10]:
            logger.info(f"  - {api.api_name}")
        if len(result.new_apis) > 10:
            logger.info(f"  ... 还有 {len(result.new_apis) - 10} 个新增接口")

    # 删除接口
    if result.removed_apis:
        logger.info("")
        logger.info("【➖ 删除接口】")
        for api in result.removed_apis[:10]:
            logger.info(f"  - {api.api_name}")
        if len(result.removed_apis) > 10:
            logger.info(f"  ... 还有 {len(result.removed_apis) - 10} 个删除接口")

    logger.info("")
    logger.info("=" * 100)


def generate_html_report(result: ComparisonResult, output_file: Path):
    """生成HTML对比报告"""
    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>性能对比报告 - {result.current_run.run_id}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #333;
            border-bottom: 3px solid #4CAF50;
            padding-bottom: 10px;
        }}
        h2 {{
            color: #555;
            margin-top: 30px;
            border-left: 4px solid #2196F3;
            padding-left: 10px;
        }}
        .info-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin: 20px 0;
        }}
        .info-box {{
            background: #f9f9f9;
            padding: 15px;
            border-radius: 5px;
            border-left: 4px solid #2196F3;
        }}
        .info-box h3 {{
            margin-top: 0;
            color: #2196F3;
        }}
        .metric {{
            display: flex;
            justify-content: space-between;
            padding: 8px 0;
            border-bottom: 1px solid #eee;
        }}
        .metric:last-child {{
            border-bottom: none;
        }}
        .metric-label {{
            font-weight: 500;
            color: #666;
        }}
        .metric-value {{
            font-weight: bold;
        }}
        .positive {{
            color: #4CAF50;
        }}
        .negative {{
            color: #f44336;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background: #f5f5f5;
            font-weight: 600;
            color: #333;
        }}
        tr:hover {{
            background: #f9f9f9;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
        }}
        .badge-improved {{
            background: #4CAF50;
            color: white;
        }}
        .badge-degraded {{
            background: #f44336;
            color: white;
        }}
        .badge-new {{
            background: #2196F3;
            color: white;
        }}
        .badge-removed {{
            background: #9E9E9E;
            color: white;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin: 20px 0;
        }}
        .summary-card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
        }}
        .summary-card.green {{
            background: linear-gradient(135deg, #4CAF50 0%, #45a049 100%);
        }}
        .summary-card.red {{
            background: linear-gradient(135deg, #f44336 0%, #e53935 100%);
        }}
        .summary-card.blue {{
            background: linear-gradient(135deg, #2196F3 0%, #1976D2 100%);
        }}
        .summary-card.gray {{
            background: linear-gradient(135deg, #9E9E9E 0%, #757575 100%);
        }}
        .summary-card h3 {{
            margin: 0 0 10px 0;
            font-size: 14px;
            opacity: 0.9;
        }}
        .summary-card .number {{
            font-size: 32px;
            font-weight: bold;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🔍 性能对比报告</h1>
        <p>生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>

        <div class="info-grid">
            <div class="info-box">
                <h3>📊 基线版本</h3>
                <div class="metric">
                    <span class="metric-label">运行ID:</span>
                    <span class="metric-value">{result.baseline_run.run_id}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">运行时间:</span>
                    <span class="metric-value">{result.baseline_run.run_time}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">版本标签:</span>
                    <span class="metric-value">{result.baseline_run.version_tag or '无'}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">接口数量:</span>
                    <span class="metric-value">{result.total_apis_baseline}</span>
                </div>
            </div>

            <div class="info-box">
                <h3>📊 当前版本</h3>
                <div class="metric">
                    <span class="metric-label">运行ID:</span>
                    <span class="metric-value">{result.current_run.run_id}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">运行时间:</span>
                    <span class="metric-value">{result.current_run.run_time}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">版本标签:</span>
                    <span class="metric-value">{result.current_run.version_tag or '无'}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">接口数量:</span>
                    <span class="metric-value">{result.total_apis_current}</span>
                </div>
            </div>
        </div>

        <h2>📈 整体性能变化</h2>
        <div class="info-box">
            <div class="metric">
                <span class="metric-label">中位数响应时间:</span>
                <span class="metric-value {'positive' if (result.overall_median_rt_change_pct or 0) < 0 else 'negative'}">
                    {f"{result.overall_median_rt_change_pct:+.2f}%" if result.overall_median_rt_change_pct is not None else "N/A"}
                </span>
            </div>
            <div class="metric">
                <span class="metric-label">P95 响应时间:</span>
                <span class="metric-value {'positive' if (result.overall_p95_rt_change_pct or 0) < 0 else 'negative'}">
                    {f"{result.overall_p95_rt_change_pct:+.2f}%" if result.overall_p95_rt_change_pct is not None else "N/A"}
                </span>
            </div>
            <div class="metric">
                <span class="metric-label">总 RPS:</span>
                <span class="metric-value {'positive' if (result.overall_rps_change_pct or 0) > 0 else 'negative'}">
                    {f"{result.overall_rps_change_pct:+.2f}%" if result.overall_rps_change_pct is not None else "N/A"}
                </span>
            </div>
        </div>

        <h2>📊 接口变化统计</h2>
        <div class="summary-cards">
            <div class="summary-card green">
                <h3>✅ 性能提升</h3>
                <div class="number">{len(result.improved_apis)}</div>
            </div>
            <div class="summary-card red">
                <h3>⚠️ 性能下降</h3>
                <div class="number">{len(result.degraded_apis)}</div>
            </div>
            <div class="summary-card blue">
                <h3>➕ 新增接口</h3>
                <div class="number">{len(result.new_apis)}</div>
            </div>
            <div class="summary-card gray">
                <h3>➖ 删除接口</h3>
                <div class="number">{len(result.removed_apis)}</div>
            </div>
        </div>

        {_generate_api_table("⚠️ 性能下降的接口", result.degraded_apis, "degraded")}
        {_generate_api_table("✅ 性能提升的接口", result.improved_apis, "improved")}
        {_generate_api_table("➕ 新增接口", result.new_apis, "new")}
        {_generate_api_table("➖ 删除接口", result.removed_apis, "removed")}
    </div>
</body>
</html>
"""

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(html_content, encoding="utf-8")


def _generate_api_table(title: str, apis: list, status: str) -> str:
    """生成接口对比表格HTML"""
    if not apis:
        return ""

    badge_class = f"badge-{status}"

    rows = []
    for api in apis[:50]:  # 最多显示50个
        median_change = f"{api.median_rt_change_pct:+.2f}%" if api.median_rt_change_pct else "N/A"
        p95_change = f"{api.p95_rt_change_pct:+.2f}%" if api.p95_rt_change_pct else "N/A"
        rps_change = f"{api.rps_change_pct:+.2f}%" if api.rps_change_pct else "N/A"

        baseline_median = f"{api.baseline_median_rt:.2f}ms" if api.baseline_median_rt else "N/A"
        current_median = f"{api.current_median_rt:.2f}ms" if api.current_median_rt else "N/A"

        rows.append(f"""
            <tr>
                <td>{api.api_name}</td>
                <td>{baseline_median}</td>
                <td>{current_median}</td>
                <td class="{'positive' if (api.median_rt_change_pct or 0) < 0 else 'negative'}">{median_change}</td>
                <td class="{'positive' if (api.p95_rt_change_pct or 0) < 0 else 'negative'}">{p95_change}</td>
                <td class="{'positive' if (api.rps_change_pct or 0) > 0 else 'negative'}">{rps_change}</td>
            </tr>
        """)

    return f"""
        <h2>{title}</h2>
        <table>
            <thead>
                <tr>
                    <th>接口名称</th>
                    <th>基线中位数RT</th>
                    <th>当前中位数RT</th>
                    <th>中位数RT变化</th>
                    <th>P95 RT变化</th>
                    <th>RPS变化</th>
                </tr>
            </thead>
            <tbody>
                {''.join(rows)}
            </tbody>
        </table>
        {f"<p>... 还有 {len(apis) - 50} 个接口</p>" if len(apis) > 50 else ""}
    """


def main():
    parser = argparse.ArgumentParser(
        description="flowperf 历史对比工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--list",
        action="store_true",
        help="列出历史测试运行记录",
    )

    parser.add_argument(
        "--compare",
        nargs="+",
        metavar="RUN_ID",
        help="对比两次运行。使用 'latest' 对比最近两次，或指定两个 run_id",
    )

    parser.add_argument(
        "--output",
        type=str,
        help="输出HTML报告文件路径",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="列表显示的最大记录数（默认20）",
    )

    args = parser.parse_args()

    # 初始化数据库管理器
    try:
        db = DBManager()
    except Exception as e:
        logger.error(f"数据库连接失败: {e}")
        logger.error("请先运行 python db/init_db.py 初始化数据库")
        sys.exit(1)

    # 列出历史记录
    if args.list:
        list_test_runs(db, args.limit)
        return

    # 对比运行
    if args.compare:
        if len(args.compare) == 1 and args.compare[0] == "latest":
            # 对比最近两次运行
            runs = db.get_latest_test_runs(2)
            if len(runs) < 2:
                logger.error("历史记录不足2条，无法对比")
                sys.exit(1)
            baseline_id = runs[1].run_id
            current_id = runs[0].run_id
        elif len(args.compare) == 2:
            # 对比指定的两次运行
            baseline_id = args.compare[0]
            current_id = args.compare[1]
        else:
            logger.error("--compare 参数错误，请使用 'latest' 或指定两个 run_id")
            sys.exit(1)

        output_file = Path(args.output) if args.output else None
        compare_runs(db, baseline_id, current_id, output_file)
        return

    # 没有指定任何操作，显示帮助
    parser.print_help()


if __name__ == "__main__":
    main()

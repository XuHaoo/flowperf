# -*- coding: utf-8 -*-
# @Time    : 2026/05/20
# @Author  : xuhaoo
# @File    : intelligent_analyzer_demo.py
# @Software: PyCharm

"""
智能分析引擎使用示例
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from analyzer.intelligent_analyzer import IntelligentAnalyzer


def demo_basic_analysis():
    """基础分析示例"""
    print("=" * 60)
    print("智能分析引擎 - 基础分析示例")
    print("=" * 60)

    # 创建分析引擎
    analyzer = IntelligentAnalyzer()

    # 模拟分析数据
    analysis_data = {
        "api_metrics": [
            {
                "api_name": "getUserInfo",
                "average_response_time": 1500,
                "p99_response_time": 3000,
                "request_count": 1000,
                "failure_count": 10,
                "median_response_time": 1400,
                "p95_response_time": 2500,
            },
            {
                "api_name": "getOrderList",
                "average_response_time": 2000,
                "p99_response_time": 4000,
                "request_count": 500,
                "failure_count": 5,
                "median_response_time": 1800,
                "p95_response_time": 3500,
            },
        ]
    }

    # 模拟监控数据
    monitor_data = {
        "trace_data": {
            "getUserInfo": {"db_time_ratio": 0.75, "total_time": 1500},
            "getOrderList": {"db_time_ratio": 0.80, "total_time": 2000},
        },
        "service_metrics": {"user-service": {"cpu_usage_avg": 0.85, "memory_usage_avg": 0.70}},
    }

    # 执行分析
    report = analyzer.analyze("demo_run_001", analysis_data, monitor_data)

    # 打印分析结果
    print(f"\n健康度评分: {report['health_score']}/100")
    print(f"发现瓶颈数量: {report['summary']['total_bottlenecks']}")
    print(f"  - Critical: {report['summary']['critical_issues']}")
    print(f"  - High: {report['summary']['high_issues']}")
    print(f"  - Medium: {report['summary']['medium_issues']}")
    print(f"  - Low: {report['summary']['low_issues']}")

    print("\n瓶颈详情:")
    for i, bottleneck in enumerate(report["bottlenecks"], 1):
        print(
            f"\n{i}. [{bottleneck['severity'].upper()}] {bottleneck['type']} - {bottleneck['target']}"
        )
        print(f"   证据:")
        for evidence in bottleneck["evidence"]:
            print(f"     - {evidence}")

    print("\n优化建议:")
    for i, suggestion in enumerate(report["suggestions"], 1):
        print(f"\n{i}. {suggestion['target']} ({suggestion['type']} - {suggestion['severity']})")
        print(f"   {suggestion['suggestion'][:200]}...")


def demo_health_score():
    """健康度评分示例"""
    print("\n" + "=" * 60)
    print("智能分析引擎 - 健康度评分示例")
    print("=" * 60)

    from analyzer.bottleneck_detector import Bottleneck

    analyzer = IntelligentAnalyzer()

    # 测试不同严重程度的评分
    test_cases = [
        ([], "无瓶颈"),
        ([Bottleneck("database", "low", "api1", {})], "1个低级瓶颈"),
        ([Bottleneck("database", "medium", "api1", {})], "1个中级瓶颈"),
        ([Bottleneck("database", "high", "api1", {})], "1个高级瓶颈"),
        ([Bottleneck("database", "critical", "api1", {})], "1个紧急瓶颈"),
        (
            [
                Bottleneck("database", "critical", "api1", {}),
                Bottleneck("api", "high", "api2", {}),
                Bottleneck("resource", "medium", "service1", {}),
            ],
            "多个瓶颈",
        ),
    ]

    print("\n健康度评分测试:")
    for bottlenecks, description in test_cases:
        score = analyzer.calculate_health_score(bottlenecks, [])
        print(f"  {description:20s} -> 评分: {score:3d}/100")


if __name__ == "__main__":
    # 运行示例
    demo_basic_analysis()
    demo_health_score()

    print("\n" + "=" * 60)
    print("示例运行完成！")
    print("=" * 60)

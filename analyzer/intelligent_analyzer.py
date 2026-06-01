# -*- coding: utf-8 -*-
# @Time    : 2026/05/20
# @Author  : xuhaoo
# @File    : intelligent_analyzer.py
# @Software: PyCharm

"""
智能分析引擎

整合瓶颈检测、建议生成、基线对比等功能，提供完整的性能分析能力
"""

import json
from datetime import datetime
from typing import Dict, List, Optional

from analyzer.baseline_manager import BaselineManager
from analyzer.bottleneck_detector import Bottleneck, BottleneckDetector
from analyzer.suggestion_generator import SuggestionGenerator
from db import DBManager
from utils.logger import get_logger

logger = get_logger(__name__)


class IntelligentAnalyzer:
    """
    智能分析引擎

    整合瓶颈检测、建议生成、基线对比等功能

    使用示例：
        analyzer = IntelligentAnalyzer()

        analysis_data = {
            'api_metrics': [...]
        }

        monitor_data = {
            'trace_data': {...},
            'service_metrics': {...}
        }

        report = analyzer.analyze('test_run_001', analysis_data, monitor_data)

        print(f"健康度评分: {report['health_score']}")
        print(f"发现 {len(report['bottlenecks'])} 个瓶颈")
    """

    def __init__(self, db_manager: DBManager = None):
        """
        初始化智能分析引擎

        Args:
            db_manager: 数据库管理器实例
        """
        self.db = db_manager or DBManager()
        self.bottleneck_detector = BottleneckDetector()
        self.suggestion_generator = SuggestionGenerator()
        self.baseline_manager = BaselineManager(db_manager=self.db)

        logger.info("智能分析引擎初始化完成")

    def analyze(
        self,
        run_id: str,
        analysis_data: Dict,
        monitor_data: Dict,
        performance_analysis: Dict = None,
    ) -> Dict:
        """
        执行完整的智能分析

        Args:
            run_id: 测试运行ID
            analysis_data: 分析数据（包含 api_metrics 等）
            monitor_data: 监控数据（包含 trace_data, service_metrics 等）
            performance_analysis: 性能分析结果（可选，用于统一评分）

        Returns:
            分析报告字典，包含：
            - health_score: 健康度评分 (0-100)
            - bottlenecks: 瓶颈列表
            - suggestions: 优化建议列表
            - baseline_comparison: 基线对比结果（如果有基线）
            - summary: 摘要信息
        """
        logger.info(f"开始智能分析: {run_id}")

        # 1. 检测性能瓶颈
        bottlenecks = self.bottleneck_detector.detect(analysis_data, monitor_data)
        logger.info(f"检测到 {len(bottlenecks)} 个瓶颈")

        # 输出瓶颈详情
        for i, b in enumerate(bottlenecks, 1):
            logger.info(f"  瓶颈 {i}: [{b.severity.upper()}] {b.type} - {b.target}")
            logger.info(f"    证据: {', '.join(b.evidence[:2])}")  # 只显示前2条证据

        # 2. 为每个瓶颈生成优化建议
        suggestions = []
        for bottleneck in bottlenecks:
            suggestion = self.suggestion_generator.generate(bottleneck)
            suggestions.append(
                {
                    "target": bottleneck.target,
                    "type": bottleneck.type,
                    "severity": bottleneck.severity,
                    "suggestion": suggestion,
                }
            )

        # 3. 基线对比（如果有基线）
        baseline_comparison = None
        baselines = self.baseline_manager.list_baselines()
        if baselines:
            # 使用最新的基线进行对比
            latest_baseline = baselines[0]
            baseline_id = latest_baseline.get("baseline_id")

            logger.info(f"使用基线进行对比: {baseline_id}")
            comparison_result = self.baseline_manager.compare_with_baseline(
                baseline_id=baseline_id, current_run_id=run_id
            )

            if comparison_result:
                baseline_comparison = {
                    "baseline_id": baseline_id,
                    "baseline_name": latest_baseline.get("name"),
                    "passed": comparison_result.passed,
                    "issues": [
                        {
                            "level": issue.level,
                            "category": issue.category,
                            "api_name": issue.api_name,
                            "message": issue.message,
                        }
                        for issue in comparison_result.issues
                    ],
                    "summary": comparison_result.summary,
                    "overall_median_rt_change_pct": comparison_result.overall_median_rt_change_pct,
                    "overall_p95_rt_change_pct": comparison_result.overall_p95_rt_change_pct,
                    "degraded_apis": comparison_result.degraded_apis,
                    "improved_apis": comparison_result.improved_apis,
                }

        # 4. 计算健康度评分（同时考虑瓶颈和性能分析结果）
        api_metrics = analysis_data.get("api_metrics", [])
        health_score = self.calculate_health_score(bottlenecks, api_metrics, performance_analysis)

        # 5. 生成摘要信息
        summary = self._generate_summary(bottlenecks, baseline_comparison)

        # 6. 构建分析报告
        report = {
            "run_id": run_id,
            "analysis_time": datetime.now().isoformat(),
            "health_score": health_score,
            "bottlenecks": [
                {
                    "type": b.type,
                    "severity": b.severity,
                    "target": b.target,
                    "metrics": b.metrics,
                    "evidence": b.evidence,
                    "suggestion": b.suggestion,
                }
                for b in bottlenecks
            ],
            "suggestions": suggestions,
            "baseline_comparison": baseline_comparison,
            "summary": summary,
        }

        # 7. 保存分析结果到数据库
        self.save_analysis_report(run_id, report)
        self.save_bottlenecks(run_id, bottlenecks)

        logger.info(f"智能分析完成: 健康度评分 {health_score}, 发现 {len(bottlenecks)} 个瓶颈")

        return report

    def calculate_health_score(
        self, bottlenecks: List[Bottleneck], api_metrics: List, performance_analysis: Dict = None
    ) -> int:
        """
        计算健康度评分（统一评分标准）

        评分规则：
        - 基础分：100

        1. 瓶颈检测扣分：
           - 每个 critical 瓶颈：-20分
           - 每个 high 瓶颈：-10分
           - 每个 medium 瓶颈：-5分
           - 每个 low 瓶颈：-2分

        2. 性能分析扣分（如果提供）：
           - grade = "danger"：-30分
           - grade = "warn"：-15分
           - 每个 danger 级别问题：-5分
           - 每个 warn 级别问题：-2分

        3. 最低分：0分

        Args:
            bottlenecks: 瓶颈列表
            api_metrics: API指标列表
            performance_analysis: 性能分析结果（可选）

        Returns:
            健康度评分 (0-100)
        """
        base_score = 100

        # 1. 按瓶颈严重程度扣分
        severity_penalties = {"critical": 20, "high": 10, "medium": 5, "low": 2}

        for bottleneck in bottlenecks:
            penalty = severity_penalties.get(bottleneck.severity, 0)
            base_score -= penalty

        # 2. 根据性能分析结果扣分
        if performance_analysis:
            grade = performance_analysis.get("grade", "good")
            issues = performance_analysis.get("issues", [])

            # 根据综合评级扣分
            if grade == "danger":
                base_score -= 30
                logger.info("性能分析评级为'危险'，扣除 30 分")
            elif grade == "warn":
                base_score -= 15
                logger.info("性能分析评级为'警告'，扣除 15 分")

            # 根据具体问题扣分
            danger_issues = [i for i in issues if i.get("level") == "danger"]
            warn_issues = [i for i in issues if i.get("level") == "warn"]

            if danger_issues:
                penalty = len(danger_issues) * 5
                base_score -= penalty
                logger.info(f"发现 {len(danger_issues)} 个严重问题，扣除 {penalty} 分")

            if warn_issues:
                penalty = len(warn_issues) * 2
                base_score -= penalty
                logger.info(f"发现 {len(warn_issues)} 个警告问题，扣除 {penalty} 分")

        # 确保分数不低于0
        final_score = max(0, base_score)
        logger.info(f"健康度评分计算完成: {final_score}/100")
        return final_score

    def save_analysis_report(self, run_id: str, report: Dict) -> bool:
        """
        保存分析报告到数据库

        Args:
            run_id: 测试运行ID
            report: 分析报告

        Returns:
            是否保存成功
        """
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()

                # 统计问题数量
                total_issues = len(report["bottlenecks"])
                critical_issues = len(
                    [b for b in report["bottlenecks"] if b["severity"] == "critical"]
                )

                sql = """
                    INSERT INTO intelligent_analysis_reports
                    (run_id, analysis_mode, health_score, total_issues, critical_issues, analysis_data)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """

                cursor.execute(
                    sql,
                    (
                        run_id,
                        "auto",  # 分析模式：auto（自动）
                        report["health_score"],
                        total_issues,
                        critical_issues,
                        json.dumps(report, ensure_ascii=False),
                    ),
                )

                conn.commit()
                logger.info(f"分析报告已保存: {run_id}")
                return True

        except Exception as e:
            logger.error(f"保存分析报告失败: {e}", exc_info=True)
            return False

    def save_bottlenecks(self, run_id: str, bottlenecks: List[Bottleneck]) -> bool:
        """
        保存瓶颈检测结果到数据库

        Args:
            run_id: 测试运行ID
            bottlenecks: 瓶颈列表

        Returns:
            是否保存成功
        """
        if not bottlenecks:
            return True

        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()

                sql = """
                    INSERT INTO bottleneck_detections
                    (run_id, bottleneck_type, severity, target, metrics, evidence, suggestion)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """

                for bottleneck in bottlenecks:
                    cursor.execute(
                        sql,
                        (
                            run_id,
                            bottleneck.type,
                            bottleneck.severity,
                            bottleneck.target,
                            json.dumps(bottleneck.metrics, ensure_ascii=False),
                            json.dumps(bottleneck.evidence, ensure_ascii=False),
                            bottleneck.suggestion,
                        ),
                    )

                conn.commit()
                logger.info(f"已保存 {len(bottlenecks)} 个瓶颈检测结果")
                return True

        except Exception as e:
            logger.error(f"保存瓶颈检测结果失败: {e}", exc_info=True)
            return False

    def _generate_summary(
        self, bottlenecks: List[Bottleneck], baseline_comparison: Optional[Dict]
    ) -> Dict:
        """
        生成摘要信息

        Args:
            bottlenecks: 瓶颈列表
            baseline_comparison: 基线对比结果

        Returns:
            摘要信息字典
        """
        # 统计瓶颈数量
        total_bottlenecks = len(bottlenecks)
        critical_issues = len([b for b in bottlenecks if b.severity == "critical"])
        high_issues = len([b for b in bottlenecks if b.severity == "high"])
        medium_issues = len([b for b in bottlenecks if b.severity == "medium"])
        low_issues = len([b for b in bottlenecks if b.severity == "low"])

        # 按类型统计
        type_counts = {}
        for bottleneck in bottlenecks:
            type_counts[bottleneck.type] = type_counts.get(bottleneck.type, 0) + 1

        summary = {
            "total_bottlenecks": total_bottlenecks,
            "critical_issues": critical_issues,
            "high_issues": high_issues,
            "medium_issues": medium_issues,
            "low_issues": low_issues,
            "bottleneck_types": type_counts,
        }

        # 添加基线对比摘要
        if baseline_comparison:
            summary["baseline_comparison"] = {
                "passed": baseline_comparison["passed"],
                "total_issues": len(baseline_comparison["issues"]),
                "degraded_apis_count": len(baseline_comparison.get("degraded_apis", [])),
                "improved_apis_count": len(baseline_comparison.get("improved_apis", [])),
            }

        return summary

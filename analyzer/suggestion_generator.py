# -*- coding: utf-8 -*-
# @Time    : 2026/05/20
# @Author  : xuhaoo
# @File    : suggestion_generator.py
# @Software: PyCharm

"""
优化建议生成器

根据瓶颈类型和严重程度生成分层优化建议
"""

import random
from typing import Optional

from analyzer.bottleneck_detector import Bottleneck
from analyzer.suggestion_templates import get_template
from utils.logger import get_logger

logger = get_logger(__name__)


class SuggestionGenerator:
    """
    优化建议生成器

    根据问题严重程度生成不同层级的优化建议：
    - 紧急问题（critical 或 deviation > 50%）→ 代码级建议
    - 严重问题（high 或 deviation 20-50%）→ 方案级建议
    - 一般问题（medium 或 deviation 10-20%）→ 诊断级建议

    使用示例：
        generator = SuggestionGenerator()

        bottleneck = Bottleneck(
            type='database',
            severity='critical',
            target='getUserInfo',
            metrics={'avg_response_time': 3000}
        )

        suggestion = generator.generate(bottleneck, deviation=60)
        print(suggestion)
    """

    def __init__(self):
        """初始化建议生成器"""
        logger.info("初始化优化建议生成器")

    def generate(self, bottleneck: Bottleneck, deviation: float = None) -> str:
        """
        生成优化建议

        Args:
            bottleneck: 瓶颈对象
            deviation: 偏离度（百分比），用于判断严重程度

        Returns:
            格式化的优化建议文本
        """
        # 确定建议层级
        level = self.get_suggestion_level(bottleneck.severity, deviation)

        # 获取建议模板
        templates = get_template(bottleneck.type, level)

        if not templates:
            logger.warning(f"未找到 {bottleneck.type} 类型的 {level} 建议模板")
            templates = get_template("default", level)

        # 选择建议（随机选择2-3条）
        num_suggestions = min(3, len(templates))
        selected_suggestions = random.sample(templates, num_suggestions)

        # 格式化建议
        suggestion_text = self._format_suggestion(
            bottleneck=bottleneck,
            level=level,
            suggestions=selected_suggestions,
            deviation=deviation,
        )

        logger.debug(f"为 {bottleneck.target} 生成 {level} 建议")

        return suggestion_text

    def get_suggestion_level(self, severity: str, deviation: float = None) -> str:
        """
        确定建议层级

        优先级：偏离度 > 严重程度

        Args:
            severity: 严重程度 (critical/high/medium/low)
            deviation: 偏离度（百分比）

        Returns:
            建议层级 (code_level/solution_level/diagnostic_level)
        """
        # 如果提供了偏离度，优先根据偏离度判断
        if deviation is not None:
            if deviation > 50:
                return "code_level"
            elif deviation >= 20:
                return "solution_level"
            elif deviation >= 10:
                return "diagnostic_level"

        # 根据严重程度判断
        if severity == "critical":
            return "code_level"
        elif severity == "high":
            return "solution_level"
        else:  # medium, low
            return "diagnostic_level"

    def _format_suggestion(
        self, bottleneck: Bottleneck, level: str, suggestions: list, deviation: float = None
    ) -> str:
        """
        格式化建议文本

        Args:
            bottleneck: 瓶颈对象
            level: 建议层级
            suggestions: 建议列表
            deviation: 偏离度

        Returns:
            格式化的建议文本
        """
        # 层级标题映射
        level_titles = {
            "code_level": "代码级优化建议",
            "solution_level": "方案级优化建议",
            "diagnostic_level": "诊断级优化建议",
        }

        # 类型名称映射
        type_names = {
            "database": "数据库",
            "api": "API接口",
            "resource": "资源",
            "network": "网络",
            "cache": "缓存",
        }

        # 严重程度映射
        severity_names = {"critical": "紧急", "high": "严重", "medium": "中等", "low": "轻微"}

        # 构建建议文本
        lines = []

        # 标题行
        type_name = type_names.get(bottleneck.type, bottleneck.type)
        severity_name = severity_names.get(bottleneck.severity, bottleneck.severity)
        lines.append(f"【{level_titles[level]}】")

        # 问题描述
        problem_desc = f"目标: {bottleneck.target} | 类型: {type_name} | 严重程度: {severity_name}"
        if deviation is not None:
            problem_desc += f" | 偏离基线: {deviation:.1f}%"
        lines.append(problem_desc)

        # 关键指标
        if bottleneck.metrics:
            metrics_desc = self._format_metrics(bottleneck.metrics)
            if metrics_desc:
                lines.append(f"关键指标: {metrics_desc}")

        # 优化建议
        lines.append("\n优化建议:")
        for i, suggestion in enumerate(suggestions, 1):
            # 替换模板变量
            formatted_suggestion = suggestion.replace("{target}", bottleneck.target)
            lines.append(f"{i}. {formatted_suggestion}")

        # 证据（如果有）
        if bottleneck.evidence:
            lines.append("\n问题证据:")
            for evidence in bottleneck.evidence:
                lines.append(f"  - {evidence}")

        return "\n".join(lines)

    def _format_metrics(self, metrics: dict) -> str:
        """
        格式化指标信息

        Args:
            metrics: 指标字典

        Returns:
            格式化的指标文本
        """
        formatted_parts = []

        # 常见指标格式化
        metric_formatters = {
            "avg_response_time": lambda v: f"平均响应时间 {v:.0f}ms",
            "p99_response_time": lambda v: f"P99响应时间 {v:.0f}ms",
            "db_time_ratio": lambda v: f"数据库耗时占比 {v*100:.1f}%",
            "cpu_usage": lambda v: f"CPU使用率 {v*100:.1f}%",
            "memory_usage": lambda v: f"内存使用率 {v*100:.1f}%",
            "request_ratio": lambda v: f"请求占比 {v*100:.1f}%",
            "error_rate": lambda v: f"错误率 {v*100:.2f}%",
        }

        for key, value in metrics.items():
            if key in metric_formatters:
                formatted_parts.append(metric_formatters[key](value))
            elif isinstance(value, (int, float)):
                formatted_parts.append(f"{key} {value:.2f}")

        return ", ".join(formatted_parts[:3])  # 最多显示3个指标

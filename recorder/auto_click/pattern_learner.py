# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : pattern_learner.py
# @Software: PyCharm

"""Pattern Learner - 学习人工点击模式
从人工点击中学习选择器模式，用于自动扩展点击。
"""
from dataclasses import dataclass, asdict
from typing import List, Dict, Set
from pathlib import Path
import json
from collections import Counter
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ClickPattern:
    """点击模式"""
    selector: str
    text: str
    region: str
    tag_name: str
    classes: List[str]
    parent_selector: str
    href_pattern: str  # href的模式（如 /news/*, /product/*）

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'ClickPattern':
        return cls(**data)


class PatternLearner:
    """学习点击模式"""

    def __init__(self, output_file: Path):
        """初始化学习器

        Args:
            output_file: 学习结果保存路径
        """
        self.output_file = output_file
        self.patterns: List[ClickPattern] = []

    def record_click(
        self,
        selector: str,
        text: str,
        region: str,
        tag_name: str,
        classes: List[str],
        parent_selector: str,
        href: str = ""
    ):
        """记录一次点击

        Args:
            selector: 元素选择器
            text: 元素文本
            region: 所属区域
            tag_name: 标签名
            classes: class列表
            parent_selector: 父容器选择器
            href: 链接地址
        """
        # 提取href模式（去掉具体ID/参数）
        href_pattern = self._extract_href_pattern(href)

        pattern = ClickPattern(
            selector=selector,
            text=text,
            region=region,
            tag_name=tag_name,
            classes=classes,
            parent_selector=parent_selector,
            href_pattern=href_pattern
        )

        self.patterns.append(pattern)
        logger.info(f"📝 记录点击模式: {text[:30]} | {selector[:50]}")

    def _extract_href_pattern(self, href: str) -> str:
        """提取href模式

        Examples:
            /news/123 -> /news/*
            /product/detail?id=456 -> /product/detail
            https://example.com/page/789 -> /page/*
        """
        if not href:
            return ""

        # 去掉协议和域名
        if "://" in href:
            href = "/" + href.split("://", 1)[1].split("/", 1)[1] if "/" in href.split("://", 1)[1] else ""

        # 去掉查询参数
        if "?" in href:
            href = href.split("?")[0]

        # 替换数字为通配符
        import re
        href = re.sub(r'/\d+', '/*', href)

        return href

    def analyze_and_save(self) -> Dict:
        """分析模式并保存

        Returns:
            分析结果摘要
        """
        if not self.patterns:
            logger.warning("无点击记录，跳过分析")
            return {}

        logger.info(f"🔍 开始分析 {len(self.patterns)} 条点击记录...")

        # 分析各维度
        analysis = {
            "total_clicks": len(self.patterns),
            "regions": self._analyze_regions(),
            "tag_names": self._analyze_tag_names(),
            "common_classes": self._analyze_classes(),
            "href_patterns": self._analyze_href_patterns(),
            "selector_patterns": self._extract_selector_patterns(),
            "patterns": [p.to_dict() for p in self.patterns]
        }

        # 保存到文件
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_file, 'w', encoding='utf-8') as f:
            json.dump(analysis, f, indent=2, ensure_ascii=False)

        logger.info(f"✅ 学习结果已保存: {self.output_file}")
        self._print_summary(analysis)

        return analysis

    def _analyze_regions(self) -> Dict:
        """分析区域分布"""
        regions = Counter(p.region for p in self.patterns)
        return dict(regions)

    def _analyze_tag_names(self) -> Dict:
        """分析标签名分布"""
        tags = Counter(p.tag_name for p in self.patterns)
        return dict(tags)

    def _analyze_classes(self) -> List[str]:
        """分析常见class"""
        all_classes = []
        for p in self.patterns:
            all_classes.extend(p.classes)

        class_counter = Counter(all_classes)
        # 返回出现次数 >= 2 的class
        return [cls for cls, count in class_counter.most_common() if count >= 2]

    def _analyze_href_patterns(self) -> List[str]:
        """分析href模式"""
        patterns = [p.href_pattern for p in self.patterns if p.href_pattern]
        return list(set(patterns))

    def _extract_selector_patterns(self) -> List[str]:
        """提取选择器模式

        从具体选择器中提取通用模式
        """
        patterns = set()

        for p in self.patterns:
            # 提取class模式
            for cls in p.classes:
                if cls:
                    patterns.add(f"[class*='{cls}']")

            # 提取标签+class组合
            if p.classes:
                for cls in p.classes:
                    if cls:
                        patterns.add(f"{p.tag_name}[class*='{cls}']")

        return sorted(list(patterns))

    def _print_summary(self, analysis: Dict):
        """打印分析摘要"""
        logger.info("=" * 60)
        logger.info("  📊 学习结果摘要")
        logger.info("=" * 60)
        logger.info(f"  总点击次数: {analysis['total_clicks']}")
        logger.info(f"  区域分布: {analysis['regions']}")
        logger.info(f"  标签分布: {analysis['tag_names']}")
        logger.info(f"  常见class: {len(analysis['common_classes'])} 个")
        logger.info(f"  href模式: {len(analysis['href_patterns'])} 个")
        logger.info(f"  选择器模式: {len(analysis['selector_patterns'])} 个")
        logger.info("=" * 60)


class PatternApplier:
    """应用学习的模式"""

    def __init__(self, learned_file: Path):
        """初始化应用器

        Args:
            learned_file: 学习结果文件路径
        """
        self.learned_file = learned_file
        self.analysis = self._load_analysis()

    def _load_analysis(self) -> Dict:
        """加载学习结果"""
        if not self.learned_file.exists():
            logger.warning(f"学习文件不存在: {self.learned_file}")
            return {}

        with open(self.learned_file, 'r', encoding='utf-8') as f:
            analysis = json.load(f)

        logger.info(f"✅ 加载学习结果: {analysis.get('total_clicks', 0)} 条记录")
        return analysis

    def get_enhanced_selectors(self, region: str) -> List[str]:
        """获取增强的选择器列表

        Args:
            region: 区域名称

        Returns:
            选择器列表
        """
        if not self.analysis:
            return []

        selectors = []

        # 1. 添加学习到的选择器模式
        selectors.extend(self.analysis.get('selector_patterns', []))

        # 2. 添加常见class的选择器
        for cls in self.analysis.get('common_classes', []):
            selectors.append(f"[class*='{cls}'] a")
            selectors.append(f"[class*='{cls}'] button")

        # 3. 添加href模式的选择器
        for href_pattern in self.analysis.get('href_patterns', []):
            if href_pattern:
                # 转换为属性选择器
                base_path = href_pattern.replace('/*', '')
                if base_path:
                    selectors.append(f"a[href^='{base_path}']")

        logger.info(f"🎯 为区域 [{region}] 生成 {len(selectors)} 个增强选择器")
        return selectors

    def should_click(self, selector: str, text: str, href: str) -> bool:
        """判断是否应该点击该元素（基于学习结果）

        Args:
            selector: 元素选择器
            text: 元素文本
            href: 链接地址

        Returns:
            是否应该点击
        """
        if not self.analysis:
            return True  # 无学习结果，默认点击

        # 检查href模式是否匹配
        href_pattern = self._extract_href_pattern(href)
        learned_patterns = self.analysis.get('href_patterns', [])

        if href_pattern and learned_patterns:
            # 如果href模式匹配学习结果，优先点击
            for pattern in learned_patterns:
                if pattern in href_pattern or href_pattern in pattern:
                    return True

        return True  # 默认点击

    def _extract_href_pattern(self, href: str) -> str:
        """提取href模式（与PatternLearner保持一致）"""
        if not href:
            return ""

        if "://" in href:
            href = "/" + href.split("://", 1)[1].split("/", 1)[1] if "/" in href.split("://", 1)[1] else ""

        if "?" in href:
            href = href.split("?")[0]

        import re
        href = re.sub(r'/\d+', '/*', href)

        return href
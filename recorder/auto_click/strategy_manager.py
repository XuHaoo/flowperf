# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : strategy_manager.py
# @Software: PyCharm

"""Strategy Manager - manages multiple finding strategies with ranking"""
from typing import List
from pathlib import Path
import json
from playwright.async_api import Page
from recorder.auto_click.strategy_base import FindStrategy
from recorder.auto_click.state_manager import ClickableElement
from utils.logger import get_logger
logger = get_logger(__name__)


class StrategyManager:
    """Manages multiple element finding strategies with adaptive ranking"""

    def __init__(self, strategies: List[FindStrategy], stats_file: Path = None):
        """Initialize strategy manager

        Args:
            strategies: List of FindStrategy instances
            stats_file: Path to save/load strategy statistics (optional)
        """
        self.strategies = strategies
        self.stats_file = stats_file

        # Load previous statistics if available
        if stats_file and stats_file.exists():
            self._load_stats()

    async def find_elements(
        self,
        page: Page,
        region: str
    ) -> List[ClickableElement]:
        """Find elements using all strategies, ranked by success rate

        Args:
            page: Playwright Page object
            region: Region name

        Returns:
            Combined list of unique ClickableElement objects
        """
        # Sort strategies by success rate (highest first)
        sorted_strategies = sorted(
            self.strategies,
            key=lambda s: s.get_success_rate(),
            reverse=True
        )

        logger.debug(f"  策略排序: {[s.name for s in sorted_strategies]}")

        all_elements = []
        seen_signatures = set()  # Deduplicate by (text, href, region)

        for strategy in sorted_strategies:
            try:
                logger.debug(f"  尝试策略: {strategy.name} (成功率: {strategy.get_success_rate():.1%})")

                # Try strategy
                elements = await strategy.find_elements(page, region)

                # Record attempt
                strategy.record_attempt(len(elements))

                # Deduplicate
                for element in elements:
                    signature = (element.text.strip(), element.href, element.region)
                    if signature not in seen_signatures:
                        seen_signatures.add(signature)
                        all_elements.append(element)

                # If we found enough elements, stop trying more strategies
                if len(all_elements) >= 3:
                    logger.debug(f"  已找到足够元素 ({len(all_elements)}个)，停止尝试其他策略")
                    break

            except Exception as e:
                logger.debug(f"  策略 [{strategy.name}] 异常: {e}")
                strategy.record_attempt(0)
                continue

        # Save updated statistics
        if self.stats_file:
            self._save_stats()

        return all_elements

    def _load_stats(self) -> None:
        """Load strategy statistics from file"""
        try:
            with open(self.stats_file, 'r', encoding='utf-8') as f:
                stats = json.load(f)

            for strategy in self.strategies:
                if strategy.name in stats:
                    strategy.success_count = stats[strategy.name].get('success_count', 0)
                    strategy.attempt_count = stats[strategy.name].get('attempt_count', 0)

            logger.debug(f"  加载策略统计: {self.stats_file}")

        except Exception as e:
            logger.debug(f"  加载策略统计失败: {e}")

    def _save_stats(self) -> None:
        """Save strategy statistics to file"""
        try:
            stats = {}
            for strategy in self.strategies:
                stats[strategy.name] = {
                    'success_count': strategy.success_count,
                    'attempt_count': strategy.attempt_count,
                    'success_rate': strategy.get_success_rate()
                }

            # Ensure directory exists
            self.stats_file.parent.mkdir(parents=True, exist_ok=True)

            with open(self.stats_file, 'w', encoding='utf-8') as f:
                json.dump(stats, f, ensure_ascii=False, indent=2)

            logger.debug(f"  保存策略统计: {self.stats_file}")

        except Exception as e:
            logger.debug(f"  保存策略统计失败: {e}")

    def get_stats_summary(self) -> str:
        """Get summary of strategy statistics

        Returns:
            Formatted string with strategy stats
        """
        lines = ["策略统计:"]
        for strategy in sorted(self.strategies, key=lambda s: s.get_success_rate(), reverse=True):
            lines.append(f"  - {strategy}")
        return "\n".join(lines)
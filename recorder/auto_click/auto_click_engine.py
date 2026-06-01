# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : auto_click_engine.py
# @Software: PyCharm

"""AutoClickEngine - Core engine for automated navigation discovery
Orchestrates all modules to execute automated clicking workflow:
1. Initialize all components (registry, finder, state, hover, tracker, strategy)
2. Execute DFS clicking strategy across regions
3. Save trace and return summary
"""
from pathlib import Path
from typing import Optional, Dict, List
from playwright.async_api import Page
from recorder.auto_click.selector_registry import SelectorRegistry
from recorder.auto_click.element_finder import ElementFinder
from recorder.auto_click.state_manager import StateManager, ClickRecord
from recorder.auto_click.hover_handler import HoverHandler
from recorder.auto_click.click_tracker import ClickTracker
from recorder.auto_click.dfs_click_strategy import DFSClickStrategy


class AutoClickEngine:
    """Core engine for automated navigation discovery and clicking

    Integrates all auto-click modules to provide a unified interface for:
    - Discovering clickable elements across regions
    - Executing clicks with retry and hover support
    - Tracking success/failure with screenshots
    - Generating trace reports
    """

    # Default regions to traverse in order
    DEFAULT_REGIONS = ['top_nav', 'left_menu', 'page_tab']

    def __init__(
        self,
        page: Page,
        config_path: Optional[Path] = None,
        output_dir: Optional[Path] = None,
        pattern_applier = None
    ):
        """Initialize AutoClickEngine with all required modules

        Args:
            page: Playwright Page object
            config_path: Path to selector config YAML file.
                        Defaults to config/auto_click_selectors.yaml
            output_dir: Directory for trace files and screenshots.
                       Defaults to current directory / auto_click_output
            pattern_applier: PatternApplier for applying learned patterns (optional)
        """
        self.page = page
        self.pattern_applier = pattern_applier

        # Set default output directory if not provided
        if output_dir is None:
            output_dir = Path.cwd() / "auto_click_output"

        self.output_dir = Path(output_dir)

        # Create output directory if it doesn't exist
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Strategy statistics file
        stats_file = self.output_dir / "strategy_stats.json"

        # Initialize all modules
        self.registry = SelectorRegistry(config_path)
        self.finder = ElementFinder(page, self.registry, stats_file, pattern_applier)
        self.state = StateManager()
        self.hover = HoverHandler()
        self.tracker = ClickTracker(self.output_dir)
        self.strategy = DFSClickStrategy(
            page=page,
            finder=self.finder,
            state_manager=self.state,
            hover_handler=self.hover,
            tracker=self.tracker
        )

    async def execute(self, regions: Optional[List[str]] = None) -> Dict:
        """Execute automated clicking workflow

        Workflow:
        1. Execute DFS clicking strategy across specified regions
        2. Save trace to JSON file
        3. Return summary with statistics

        Args:
            regions: List of regions to traverse.
                    Defaults to ['top_nav', 'left_menu', 'page_tab']

        Returns:
            Dictionary with:
            {
                "success": True,
                "summary": {
                    "total": 25,
                    "success": 23,
                    "failed": 2,
                    "success_rate": "92.0%"
                },
                "trace_file": "path/to/click_trace.json",
                "click_history": [ClickRecord, ...]
            }
        """
        from utils.logger import get_logger
        logger = get_logger(__name__)

        # Use default regions if not specified
        if regions is None:
            regions = self.DEFAULT_REGIONS

        logger.info("=" * 60)
        logger.info("  智能点击引擎开始执行")
        logger.info(f"  遍历区域: {', '.join(regions)}")
        logger.info("=" * 60)

        # Step 1: Execute DFS clicking strategy
        logger.info("开始深度优先遍历点击...")
        await self.strategy.execute(regions)

        # Step 2: Save trace to file
        logger.info("保存点击轨迹...")
        trace_file = self.tracker.save_trace()

        # Step 3: Get summary statistics
        summary = self.tracker.get_summary()

        # Calculate success rate
        total = summary["total"]
        success = summary["success"]

        if total > 0:
            success_rate = f"{(success / total * 100):.1f}%"
        else:
            success_rate = "0.0%"

        # Get click history from state manager
        click_history = self.state.get_click_history()

        logger.info("=" * 60)
        logger.info("  智能点击引擎执行完成")
        logger.info(f"  总计: {total} 个元素")
        logger.info(f"  成功: {success} 个")
        logger.info(f"  失败: {summary['failed']} 个")
        logger.info(f"  成功率: {success_rate}")
        logger.info(f"  轨迹文件: {trace_file}")
        logger.info("=" * 60)

        # Return complete result
        return {
            "success": True,
            "summary": {
                "total": summary["total"],
                "success": summary["success"],
                "failed": summary["failed"],
                "success_rate": success_rate
            },
            "trace_file": str(trace_file),
            "click_history": click_history
        }
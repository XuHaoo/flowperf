# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : selector_registry.py
# @Software: PyCharm

"""Selector Registry for Auto-Click Engine
Loads and manages CSS selector rules from YAML configuration.
"""
from pathlib import Path
from typing import List, Optional, Dict, Any
import yaml

class SelectorRegistry:
    """Registry for managing CSS selectors by region and blacklist rules"""

    def __init__(self, config_path: Optional[Path] = None):
        """Load YAML configuration

        Args:
            config_path: Path to YAML config file.
                        Defaults to config/auto_click_selectors.yaml
        """
        if config_path is None:
            # Default to project root / config / auto_click_selectors.yaml
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config" / "auto_click_selectors.yaml"

        self.config_path = config_path
        self._config: Dict[str, Any] = {}
        self._load_config()
        self.temp_selectors = {}  # 临时选择器（学习模式）

    def add_temp_selector(self, region: str, selector: str):
        """添加临时选择器（不修改配置文件）

        Args:
            region: 区域名称
            selector: 选择器
        """
        if region not in self.temp_selectors:
            self.temp_selectors[region] = []
        self.temp_selectors[region].append(selector)

    def _load_config(self) -> None:
        """Load configuration from YAML file"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config file not found: {self.config_path}")

        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid YAML in config file: {e}")

        # Validate structure
        if not isinstance(self._config.get('regions', {}), dict):
            raise ValueError("Config 'regions' must be a dictionary")
        if not isinstance(self._config.get('blacklist', []), list):
            raise ValueError("Config 'blacklist' must be a list")

    def get_selectors_for_region(self, region: str) -> tuple[str, List[str]]:
        """Get container and item selectors for specified region

        Args:
            region: Region name (top_nav/left_menu/page_tab)

        Returns:
            Tuple of (container_selector, item_selectors)
            - container_selector: CSS selector for region container (empty string if none)
            - item_selectors: List of CSS selectors for clickable items within container
        """
        regions = self._config.get('regions', {})

        if region not in regions:
            return ("", [])

        region_config = regions[region]

        # Get container selector (use first one if multiple)
        container = region_config.get('container', '')
        if container:
            # Take first container selector if comma-separated
            container_selector = container.split(',')[0].strip()
        else:
            container_selector = ""

        # Get item selectors
        item_selectors = region_config.get('selectors', [])

        # 添加临时选择器（学习模式）
        if region in self.temp_selectors:
            item_selectors = item_selectors + self.temp_selectors[region]

        return (container_selector, item_selectors)

    def is_blacklisted(self, selector: str) -> bool:
        """Check if selector is in blacklist

        Args:
            selector: CSS selector string

        Returns:
            True if in blacklist
        """
        blacklist = self._config.get('blacklist', [])
        return selector in blacklist
# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : strategy_base.py
# @Software: PyCharm

"""Base class for element finding strategies"""
from abc import ABC, abstractmethod
from typing import List
from playwright.async_api import Page
from recorder.auto_click.state_manager import ClickableElement
class FindStrategy(ABC):
    """Base class for element finding strategies"""

    def __init__(self, name: str):
        """Initialize strategy

        Args:
            name: Strategy name for logging and ranking
        """
        self.name = name
        self.success_count = 0
        self.attempt_count = 0

    @abstractmethod
    async def find_elements(
        self,
        page: Page,
        region: str,
        **kwargs
    ) -> List[ClickableElement]:
        """Find elements using this strategy

        Args:
            page: Playwright Page object
            region: Region name (top_nav/left_menu/page_tab)
            **kwargs: Additional strategy-specific parameters

        Returns:
            List of ClickableElement objects
        """
        pass

    def record_attempt(self, found_count: int) -> None:
        """Record strategy attempt and success

        Args:
            found_count: Number of elements found
        """
        self.attempt_count += 1
        if found_count > 0:
            self.success_count += 1

    def get_success_rate(self) -> float:
        """Get strategy success rate

        Returns:
            Success rate (0.0 to 1.0)
        """
        if self.attempt_count == 0:
            return 0.0
        return self.success_count / self.attempt_count

    def __repr__(self) -> str:
        rate = self.get_success_rate()
        return f"{self.name} (success: {self.success_count}/{self.attempt_count}, rate: {rate:.1%})"
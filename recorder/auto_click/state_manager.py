# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : state_manager.py
# @Software: PyCharm

"""State management for auto-click engine
Handles deduplication and click history tracking based on region+text.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Set, Tuple, List, Any

@dataclass
class ClickRecord:
    """Record of a click action"""
    region: str
    text: str
    selector: str
    timestamp: datetime
    success: bool
    error_msg: str = ""


@dataclass
class ClickableElement:
    """Represents a clickable element on the page"""
    text: str
    region: str
    selector: str
    locator: Any  # Playwright Locator
    needs_hover: bool
    aria_label: str = ""
    href: str = ""


class StateManager:
    """Manages click state and history for auto-click engine

    Deduplication strategy: (region, text.strip())
    - Same region + same text (after stripping) = same element
    - Prevents duplicate clicks on the same logical element
    """

    def __init__(self, max_history: int = 1000):
        """Initialize StateManager

        Args:
            max_history: Maximum number of click records to keep in history (default: 1000)
        """
        self.max_history = max_history
        self.clicked_elements: Set[Tuple[str, str]] = set()  # (region, text)
        self.click_history: List[ClickRecord] = []

    def is_clicked(self, element: ClickableElement) -> bool:
        """Check if element has been clicked

        Args:
            element: Element to check

        Returns:
            True if element was already clicked, False otherwise
        """
        key = (element.region, (element.text or "").strip())
        return key in self.clicked_elements

    def mark_clicked(self, element: ClickableElement, success: bool, error_msg: str = ""):
        """Mark element as clicked and record in history

        Args:
            element: Element that was clicked
            success: Whether the click succeeded
            error_msg: Error message if click failed
        """
        # Add to deduplication set
        key = (element.region, (element.text or "").strip())
        self.clicked_elements.add(key)

        # Record in history
        record = ClickRecord(
            region=element.region,
            text=element.text or "",
            selector=element.selector,
            timestamp=datetime.now(timezone.utc),
            success=success,
            error_msg=error_msg
        )
        self.click_history.append(record)

        # Limit history length to prevent memory leak
        if len(self.click_history) > self.max_history:
            self.click_history = self.click_history[-self.max_history:]

    def get_click_history(self) -> List[dict]:
        """Get complete click history as dictionaries

        Returns:
            List of click records as dictionaries
        """
        return [
            {
                "region": record.region,
                "text": record.text,
                "selector": record.selector,
                "timestamp": record.timestamp.isoformat(),
                "success": record.success,
                "error": record.error_msg,
            }
            for record in self.click_history
        ]
# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : click_tracker.py
# @Software: PyCharm

"""Click Tracker for Auto-Click Engine
Records click success/failure, captures screenshots on failure, outputs JSON trace.
"""
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Optional
import json
from recorder.auto_click.state_manager import ClickableElement

class ClickTracker:
    """Tracks click actions and generates trace reports

    Records each click attempt with:
    - Success/failure status
    - Element information (region, text, selector)
    - Timestamp
    - Screenshot on failure

    Outputs JSON trace file with summary statistics.
    """

    def __init__(self, output_dir: Path):
        """Initialize ClickTracker

        Args:
            output_dir: Directory for trace file and screenshots
        """
        self.output_dir = output_dir
        self.trace_file = output_dir / "click_trace.json"
        self.screenshot_dir = output_dir / "click_failures"
        self.traces: List[Dict] = []

    async def record_success(self, element: ClickableElement) -> None:
        """Record successful click

        Args:
            element: Element that was successfully clicked
        """
        trace = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "region": element.region,
            "text": element.text,
            "selector": element.selector,
            "status": "success",
            "screenshot": None
        }
        self.traces.append(trace)

    async def record_failure(self, element: ClickableElement, error_msg: str) -> None:
        """Record failed click and capture screenshot

        Args:
            element: Element that failed to click
            error_msg: Error message describing the failure
        """
        # Take screenshot
        screenshot_path = await self._take_screenshot(element)

        trace = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "region": element.region,
            "text": element.text,
            "selector": element.selector,
            "status": "failed",
            "error": error_msg,
            "screenshot": screenshot_path
        }
        self.traces.append(trace)

    async def _take_screenshot(self, element: ClickableElement) -> Optional[str]:
        """Capture screenshot on failure

        Args:
            element: Element to screenshot

        Returns:
            Relative path to screenshot file, or None if screenshot failed
        """
        try:
            # Create screenshot directory if it doesn't exist
            self.screenshot_dir.mkdir(parents=True, exist_ok=True)

            # Generate unique filename with timestamp and region
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            filename = f"{timestamp}_{element.region}.png"
            screenshot_path = self.screenshot_dir / filename

            # Take screenshot
            screenshot_bytes = await element.locator.screenshot()

            # Save to file
            screenshot_path.write_bytes(screenshot_bytes)

            # Return relative path from output_dir
            return f"click_failures/{filename}"

        except Exception:
            # If screenshot fails, return None
            return None

    def save_trace(self) -> Path:
        """Save trace to JSON file

        Returns:
            Path to saved trace file
        """
        summary = self.get_summary()

        data = {
            "total": summary["total"],
            "success": summary["success"],
            "failed": summary["failed"],
            "traces": self.traces
        }

        # Write JSON file with UTF-8 encoding
        with open(self.trace_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return self.trace_file

    def get_summary(self) -> Dict:
        """Get trace summary statistics

        Returns:
            Dictionary with total, success, and failed counts
        """
        total = len(self.traces)
        success = sum(1 for trace in self.traces if trace["status"] == "success")
        failed = sum(1 for trace in self.traces if trace["status"] == "failed")

        return {
            "total": total,
            "success": success,
            "failed": failed
        }
# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : safety_checker.py
# @Software: PyCharm

"""Safety checker for auto-click engine
Filters dangerous elements to prevent accidental destructive actions.
"""
from recorder.auto_click.state_manager import ClickableElement

class SafetyChecker:
    """安全检查器，过滤危险元素"""

    DANGEROUS_KEYWORDS = [
        'delete', 'remove', 'logout', 'signout',
        '删除', '移除', '登出', '退出',
        'submit', 'pay', 'checkout', '提交', '支付'
    ]

    @staticmethod
    def is_safe_to_click(element: ClickableElement) -> bool:
        """检查元素是否安全

        检查范围：
        - element.text（元素文本）
        - element.selector（CSS选择器）
        - element.href（链接地址）

        Args:
            element: 待检查的元素

        Returns:
            True表示安全，False表示危险
        """
        # Collect all attributes to check
        attributes_to_check = [
            element.text,
            element.selector,
            element.href
        ]

        # Check each attribute for dangerous keywords
        for attr in attributes_to_check:
            if attr is None:
                continue

            # Convert to lowercase for case-insensitive comparison
            attr_lower = attr.lower()

            # Check if any dangerous keyword is present
            for keyword in SafetyChecker.DANGEROUS_KEYWORDS:
                if keyword in attr_lower:
                    return False

        return True
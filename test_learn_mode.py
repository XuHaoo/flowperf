# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : test_learn_mode.py
# @Software: PyCharm

"""测试学习模式功能"""
import asyncio
from pathlib import Path
from utils.interactive_menu import MenuResult
from core.workflow import PerfFlowWorkflow
async def test_learn_mode():
    """测试学习模式"""
    print("=== 测试学习模式 ===\n")

    # 创建 MenuResult，模拟用户选择学习模式
    menu_result = MenuResult(
        mode="portal_analysis",
        target="portal",
        login_required=False,
        smart_click_mode="learn",
        max_depth=3,
        max_clicks=50
    )

    print(f"配置: {menu_result}")
    print("\n启动浏览器，请手动点击页面元素...")
    print("点击完成后，按 Ctrl+C 停止录制\n")

    # 创建工作流
    workflow = PerfFlowWorkflow()

    try:
        # 执行工作流
        result = await workflow.run(menu_result)

        print("\n=== 学习完成 ===")
        print(f"HAR 文件: {result.get('har_file')}")
        print(f"学习结果: {result.get('learned_patterns')}")

        # 检查学习结果文件
        patterns_file = Path("learned_patterns.json")
        if patterns_file.exists():
            print(f"\n✓ 学习结果已保存到: {patterns_file}")
            print(f"  文件大小: {patterns_file.stat().st_size} bytes")
        else:
            print("\n✗ 学习结果文件未生成")

    except KeyboardInterrupt:
        print("\n\n用户中断录制")
    except Exception as e:
        print(f"\n✗ 错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_learn_mode())
# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : example_usage.py
# @Software: PyCharm

"""
智能断言和基线管理使用示例
"""

from analyzer.baseline_manager import BaselineManager, BaselineThreshold
from validator import ResponseValidator, RuleType, ValidationRule


def example_validator():
    """响应验证器使用示例"""
    print("\n" + "=" * 80)
    print("  响应验证器使用示例")
    print("=" * 80)

    # 创建验证器
    validator = ResponseValidator()

    # 添加验证规则
    validator.add_rule(
        ValidationRule(
            name="检查HTTP状态码",
            rule_type=RuleType.STATUS_CODE,
            expected_status=200,
        )
    )

    validator.add_rule(
        ValidationRule(
            name="检查业务码",
            rule_type=RuleType.BIZ_CODE,
            biz_code_path="code",
            expected_biz_code=0,
            error_message="业务错误: {biz_code} - {message}",
        )
    )

    validator.add_rule(
        ValidationRule(
            name="响应时间SLA",
            rule_type=RuleType.RESPONSE_TIME,
            max_response_time=500,  # 500ms
            level="warning",
        )
    )

    # 模拟响应数据
    response_body = '{"code": 0, "message": "success", "data": [{"id": 1, "name": "张三"}]}'

    # 执行验证
    results = validator.validate(
        api_name="查询用户列表",
        status_code=200,
        response_time=123.45,
        response_body=response_body,
    )

    # 输出结果
    print(f"\n验证结果:")
    for result in results:
        icon = "✅" if result.passed else "❌"
        print(f"  {icon} [{result.level}] {result.rule_name}: {result.message}")

    # 获取摘要
    summary = validator.get_summary(results)
    print(f"\n摘要:")
    print(f"  总规则数: {summary['total']}")
    print(f"  通过: {summary['passed']}")
    print(f"  失败: {summary['failed']}")
    print(f"  通过率: {summary['pass_rate']:.1f}%")


def example_custom_validation():
    """自定义验证函数示例"""
    print("\n" + "=" * 80)
    print("  自定义验证函数示例")
    print("=" * 80)

    validator = ResponseValidator()

    # 自定义验证函数：检查数据列表不为空
    def check_data_not_empty(**kwargs):
        response_json = kwargs.get("response_json")
        if not response_json:
            return False

        data = response_json.get("data")
        if not data or len(data) == 0:
            return False

        return True

    validator.add_rule(
        ValidationRule(
            name="检查数据列表不为空",
            rule_type=RuleType.CUSTOM,
            custom_func=check_data_not_empty,
            level="warning",
        )
    )

    # 测试
    response_body = '{"code": 0, "data": []}'
    results = validator.validate(
        api_name="查询列表",
        status_code=200,
        response_time=100,
        response_body=response_body,
    )

    for result in results:
        icon = "✅" if result.passed else "❌"
        print(f"  {icon} {result.message}")


def example_baseline_manager():
    """基线管理器使用示例"""
    print("\n" + "=" * 80)
    print("  基线管理器使用示例")
    print("=" * 80)

    manager = BaselineManager()

    # 1. 设置基线
    print("\n1. 设置基线")
    baseline = manager.set_baseline(
        run_id="20260514_100000",  # 替换为实际的 run_id
        name="v1.0 基线",
        description="版本 1.0 的性能基线",
        threshold=BaselineThreshold(
            median_rt_max=200,  # 中位数响应时间不超过 200ms
            p95_rt_max=500,  # P95 响应时间不超过 500ms
            success_rate_min=99.9,  # 成功率不低于 99.9%
            degradation_threshold=10.0,  # 性能下降超过 10% 视为退化
        ),
    )

    if baseline:
        print(f"   ✅ 基线设置成功: {baseline.name}")
    else:
        print("   ⚠️  基线设置失败（可能是 run_id 不存在）")
        return

    # 2. 列出所有基线
    print("\n2. 列出所有基线")
    baselines = manager.list_baselines()
    for bl in baselines:
        print(f"   • {bl['name']} ({bl['baseline_id']})")

    # 3. 对比当前结果与基线
    print("\n3. 对比当前结果与基线")
    result = manager.compare_with_baseline(
        baseline_id=baseline.baseline_id,
        current_run_id="20260514_110000",  # 替换为实际的 run_id
    )

    if result:
        print(f"   结果: {'✅ 通过' if result.passed else '❌ 未通过'}")
        print(f"   发现问题: {result.summary['total_issues']} 个")
        print(f"   性能退化接口: {result.summary['degraded_apis_count']} 个")

        if result.issues:
            print(f"\n   问题详情:")
            for issue in result.issues[:5]:  # 只显示前 5 个
                print(f"     • [{issue.level}] {issue.message}")
    else:
        print("   ⚠️  对比失败（可能是 run_id 不存在）")

    # 4. 趋势分析
    print("\n4. 趋势分析")
    trend = manager.analyze_trend(
        run_ids=["run1", "run2", "run3", "run4"],  # 替换为实际的 run_ids
    )

    if trend:
        print(f"   趋势: {trend.trend}")
        print(f"   连续退化次数: {trend.consecutive_degradations}")

        if trend.issues:
            print(f"   发现的趋势问题:")
            for issue in trend.issues:
                print(f"     • {issue.message}")
    else:
        print("   ⚠️  趋势分析失败（需要至少 2 次测试记录）")


def example_integration():
    """集成使用示例：在压测中使用验证器和基线"""
    print("\n" + "=" * 80)
    print("  集成使用示例")
    print("=" * 80)

    print("""
    在 Locust 脚本中集成验证器：

    from validator import ResponseValidator, ValidationRule, RuleType

    # 在 QueryUser 类中初始化验证器
    class QueryUser(HttpUser):
        def on_start(self):
            self.validator = ResponseValidator()
            self.validator.add_rule(ValidationRule(
                name="检查业务码",
                rule_type=RuleType.BIZ_CODE,
                biz_code_path="code",
                expected_biz_code=0,
            ))

        @task
        def query_api(self):
            response = self.client.get("/api/users")

            # 执行验证
            results = self.validator.validate(
                api_name="查询用户",
                status_code=response.status_code,
                response_time=response.elapsed.total_seconds() * 1000,
                response_body=response.text,
            )

            # 记录验证失败
            for result in results:
                if not result.passed and result.level == "error":
                    response.failure(result.message)

    在 CI/CD 中使用基线对比：

    # 1. 运行压测
    python run.py --users 50 --run-time 300

    # 2. 对比基线（如果失败则退出码非零）
    python baseline_cli.py compare baseline_v1.0 <run_id>

    # 3. 如果对比失败，阻止部署
    if [ $? -ne 0 ]; then
        echo "性能退化，阻止部署"
        exit 1
    fi
    """)


if __name__ == "__main__":
    print("\n" + "=" * 80)
    print("  智能断言和基线管理 - 使用示例")
    print("=" * 80)

    # 运行示例
    example_validator()
    example_custom_validation()
    example_baseline_manager()
    example_integration()

    print("\n" + "=" * 80)
    print("  更多用法请参考:")
    print("    - validator/response_validator.py")
    print("    - analyzer/baseline_manager.py")
    print("    - baseline_cli.py")
    print("=" * 80 + "\n")

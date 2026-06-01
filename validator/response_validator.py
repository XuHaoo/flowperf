# -*- coding: utf-8 -*-
# @Time    : 2026/05/14
# @Author  : xuhaoo
# @File    : response_validator.py
# @Software: PyCharm

"""
响应验证器 - 智能断言和业务校验框架

支持：
1. JSON Schema 验证
2. 业务错误码检查
3. 响应时间 SLA 检查
4. 数据一致性校验
5. 自定义断言规则
"""

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from utils.logger import get_logger

logger = get_logger(__name__)


class RuleType(Enum):
    """验证规则类型"""

    STATUS_CODE = "status_code"  # HTTP 状态码检查
    RESPONSE_TIME = "response_time"  # 响应时间 SLA
    BIZ_CODE = "biz_code"  # 业务错误码
    JSON_SCHEMA = "json_schema"  # JSON Schema 验证
    JSON_PATH = "json_path"  # JSONPath 断言
    REGEX = "regex"  # 正则表达式匹配
    CUSTOM = "custom"  # 自定义函数


@dataclass
class ValidationRule:
    """验证规则定义"""

    name: str  # 规则名称
    rule_type: RuleType  # 规则类型
    enabled: bool = True  # 是否启用
    level: str = "error"  # 级别：error/warning/info

    # 不同类型规则的参数
    expected_status: Optional[int] = None  # 期望的 HTTP 状态码
    max_response_time: Optional[float] = None  # 最大响应时间（ms）
    biz_code_path: Optional[str] = None  # 业务码 JSON 路径（如 "code"）
    expected_biz_code: Optional[Union[int, str]] = None  # 期望的业务码（如 0 表示成功）
    json_schema: Optional[Dict] = None  # JSON Schema 定义
    json_path: Optional[str] = None  # JSONPath 表达式
    json_path_expected: Optional[Any] = None  # JSONPath 期望值
    regex_pattern: Optional[str] = None  # 正则表达式
    regex_field: Optional[str] = None  # 要匹配的字段（body/header）
    custom_func: Optional[Callable] = None  # 自定义验证函数

    # 错误消息模板
    error_message: Optional[str] = None

    # 适用范围（可选，为空表示全局）
    api_pattern: Optional[str] = None  # 接口名称正则匹配


@dataclass
class ValidationResult:
    """验证结果"""

    passed: bool  # 是否通过
    rule_name: str  # 规则名称
    level: str  # 级别
    message: str  # 消息
    details: Dict[str, Any] = field(default_factory=dict)  # 详细信息


class ResponseValidator:
    """
    响应验证器

    使用示例：
        validator = ResponseValidator()

        # 添加全局规则
        validator.add_rule(ValidationRule(
            name="检查HTTP状态码",
            rule_type=RuleType.STATUS_CODE,
            expected_status=200,
        ))

        # 添加业务错误码规则
        validator.add_rule(ValidationRule(
            name="检查业务码",
            rule_type=RuleType.BIZ_CODE,
            biz_code_path="code",
            expected_biz_code=0,
            error_message="业务错误: {biz_code} - {message}",
        ))

        # 添加响应时间 SLA
        validator.add_rule(ValidationRule(
            name="响应时间SLA",
            rule_type=RuleType.RESPONSE_TIME,
            max_response_time=500,  # 500ms
            level="warning",
        ))

        # 验证响应
        results = validator.validate(
            api_name="查询用户列表",
            status_code=200,
            response_time=123.45,
            response_body='{"code": 0, "data": [...]}',
        )
    """

    def __init__(self):
        self.rules: List[ValidationRule] = []
        self._compiled_patterns: Dict[str, re.Pattern] = {}

    def add_rule(self, rule: ValidationRule) -> None:
        """添加验证规则"""
        self.rules.append(rule)

        # 预编译正则表达式
        if rule.api_pattern:
            try:
                self._compiled_patterns[rule.name] = re.compile(rule.api_pattern)
            except re.error as e:
                logger.warning(f"规则 {rule.name} 的 api_pattern 编译失败: {e}")

    def add_rules(self, rules: List[ValidationRule]) -> None:
        """批量添加规则"""
        for rule in rules:
            self.add_rule(rule)

    def load_rules_from_file(self, file_path: Union[str, Path]) -> None:
        """从配置文件加载规则（JSON/YAML）"""
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"规则文件不存在: {file_path}")
            return

        try:
            content = path.read_text(encoding="utf-8")
            if path.suffix == ".json":
                rules_data = json.loads(content)
            elif path.suffix in (".yaml", ".yml"):
                import yaml

                rules_data = yaml.safe_load(content)
            else:
                logger.warning(f"不支持的文件格式: {path.suffix}")
                return

            for rule_data in rules_data.get("rules", []):
                rule = self._parse_rule_from_dict(rule_data)
                if rule:
                    self.add_rule(rule)

            logger.info(f"从 {file_path} 加载了 {len(rules_data.get('rules', []))} 条规则")
        except Exception as e:
            logger.error(f"加载规则文件失败: {e}", exc_info=True)

    def validate(
        self,
        api_name: str,
        status_code: Optional[int] = None,
        response_time: Optional[float] = None,
        response_body: Optional[str] = None,
        response_headers: Optional[Dict[str, str]] = None,
        request_data: Optional[Dict] = None,
    ) -> List[ValidationResult]:
        """
        验证响应

        Args:
            api_name: 接口名称
            status_code: HTTP 状态码
            response_time: 响应时间（ms）
            response_body: 响应体（字符串）
            response_headers: 响应头
            request_data: 请求数据（用于自定义验证）

        Returns:
            验证结果列表
        """
        results = []

        # 解析 JSON 响应体（如果是 JSON）
        response_json = None
        if response_body:
            try:
                response_json = json.loads(response_body)
            except (json.JSONDecodeError, TypeError):
                pass

        # 遍历所有规则
        for rule in self.rules:
            if not rule.enabled:
                continue

            # 检查规则是否适用于当前接口
            if rule.api_pattern:
                pattern = self._compiled_patterns.get(rule.name)
                if pattern and not pattern.search(api_name):
                    continue

            # 执行验证
            try:
                result = self._validate_rule(
                    rule=rule,
                    api_name=api_name,
                    status_code=status_code,
                    response_time=response_time,
                    response_body=response_body,
                    response_json=response_json,
                    response_headers=response_headers,
                    request_data=request_data,
                )
                if result:
                    results.append(result)
            except Exception as e:
                logger.warning(f"规则 {rule.name} 执行失败: {e}", exc_info=True)
                results.append(
                    ValidationResult(
                        passed=False,
                        rule_name=rule.name,
                        level="error",
                        message=f"规则执行异常: {str(e)}",
                    )
                )

        return results

    def _validate_rule(
        self,
        rule: ValidationRule,
        api_name: str,
        status_code: Optional[int],
        response_time: Optional[float],
        response_body: Optional[str],
        response_json: Optional[Dict],
        response_headers: Optional[Dict[str, str]],
        request_data: Optional[Dict],
    ) -> Optional[ValidationResult]:
        """执行单个规则验证"""

        if rule.rule_type == RuleType.STATUS_CODE:
            return self._validate_status_code(rule, status_code)

        elif rule.rule_type == RuleType.RESPONSE_TIME:
            return self._validate_response_time(rule, response_time)

        elif rule.rule_type == RuleType.BIZ_CODE:
            return self._validate_biz_code(rule, response_json)

        elif rule.rule_type == RuleType.JSON_SCHEMA:
            return self._validate_json_schema(rule, response_json)

        elif rule.rule_type == RuleType.JSON_PATH:
            return self._validate_json_path(rule, response_json)

        elif rule.rule_type == RuleType.REGEX:
            return self._validate_regex(rule, response_body, response_headers)

        elif rule.rule_type == RuleType.CUSTOM:
            return self._validate_custom(
                rule,
                api_name,
                status_code,
                response_time,
                response_body,
                response_json,
                response_headers,
                request_data,
            )

        return None

    def _validate_status_code(
        self,
        rule: ValidationRule,
        status_code: Optional[int],
    ) -> ValidationResult:
        """验证 HTTP 状态码"""
        if status_code is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="状态码为空",
            )

        passed = status_code == rule.expected_status
        message = rule.error_message or f"期望状态码 {rule.expected_status}，实际 {status_code}"

        return ValidationResult(
            passed=passed,
            rule_name=rule.name,
            level=rule.level,
            message=message if not passed else f"状态码正确: {status_code}",
            details={"expected": rule.expected_status, "actual": status_code},
        )

    def _validate_response_time(
        self,
        rule: ValidationRule,
        response_time: Optional[float],
    ) -> ValidationResult:
        """验证响应时间 SLA"""
        if response_time is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="响应时间为空",
            )

        passed = response_time <= rule.max_response_time
        message = (
            rule.error_message
            or f"响应时间 {response_time:.2f}ms 超过 SLA {rule.max_response_time}ms"
        )

        return ValidationResult(
            passed=passed,
            rule_name=rule.name,
            level=rule.level,
            message=message if not passed else f"响应时间正常: {response_time:.2f}ms",
            details={"max_allowed": rule.max_response_time, "actual": response_time},
        )

    def _validate_biz_code(
        self,
        rule: ValidationRule,
        response_json: Optional[Dict],
    ) -> ValidationResult:
        """验证业务错误码"""
        if response_json is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="响应体不是有效的 JSON",
            )

        # 提取业务码
        biz_code = self._get_nested_value(response_json, rule.biz_code_path)

        if biz_code is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message=f"未找到业务码字段: {rule.biz_code_path}",
            )

        # 类型转换（支持字符串和数字）
        try:
            if isinstance(rule.expected_biz_code, int):
                biz_code = int(biz_code)
            else:
                biz_code = str(biz_code)
        except (ValueError, TypeError):
            pass

        passed = biz_code == rule.expected_biz_code

        # 提取错误消息（如果有）
        biz_message = (
            self._get_nested_value(response_json, "message")
            or self._get_nested_value(response_json, "msg")
            or self._get_nested_value(response_json, "error")
        )

        if not passed and rule.error_message:
            message = rule.error_message.format(
                biz_code=biz_code,
                message=biz_message or "无错误信息",
            )
        else:
            message = f"业务码: {biz_code}" + (f" - {biz_message}" if biz_message else "")

        return ValidationResult(
            passed=passed,
            rule_name=rule.name,
            level=rule.level,
            message=message,
            details={
                "expected": rule.expected_biz_code,
                "actual": biz_code,
                "biz_message": biz_message,
            },
        )

    def _validate_json_schema(
        self,
        rule: ValidationRule,
        response_json: Optional[Dict],
    ) -> ValidationResult:
        """验证 JSON Schema"""
        if response_json is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="响应体不是有效的 JSON",
            )

        try:
            import jsonschema

            jsonschema.validate(instance=response_json, schema=rule.json_schema)
            return ValidationResult(
                passed=True,
                rule_name=rule.name,
                level=rule.level,
                message="JSON Schema 验证通过",
            )
        except ImportError:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level="warning",
                message="jsonschema 库未安装，跳过验证",
            )
        except jsonschema.ValidationError as e:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message=f"JSON Schema 验证失败: {e.message}",
                details={"error": str(e)},
            )

    def _validate_json_path(
        self,
        rule: ValidationRule,
        response_json: Optional[Dict],
    ) -> ValidationResult:
        """验证 JSONPath 断言"""
        if response_json is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="响应体不是有效的 JSON",
            )

        try:
            from jsonpath_ng import parse

            jsonpath_expr = parse(rule.json_path)
            matches = jsonpath_expr.find(response_json)

            if not matches:
                return ValidationResult(
                    passed=False,
                    rule_name=rule.name,
                    level=rule.level,
                    message=f"JSONPath 未匹配到数据: {rule.json_path}",
                )

            actual_value = matches[0].value
            passed = actual_value == rule.json_path_expected

            return ValidationResult(
                passed=passed,
                rule_name=rule.name,
                level=rule.level,
                message=f"JSONPath 验证{'通过' if passed else '失败'}",
                details={
                    "path": rule.json_path,
                    "expected": rule.json_path_expected,
                    "actual": actual_value,
                },
            )
        except ImportError:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level="warning",
                message="jsonpath-ng 库未安装，跳过验证",
            )
        except Exception as e:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message=f"JSONPath 验证异常: {str(e)}",
            )

    def _validate_regex(
        self,
        rule: ValidationRule,
        response_body: Optional[str],
        response_headers: Optional[Dict[str, str]],
    ) -> ValidationResult:
        """验证正则表达式"""
        target = None

        if rule.regex_field == "body":
            target = response_body
        elif rule.regex_field == "header" and response_headers:
            target = json.dumps(response_headers)
        else:
            target = response_body

        if target is None:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="目标字段为空",
            )

        try:
            pattern = re.compile(rule.regex_pattern)
            match = pattern.search(target)
            passed = match is not None

            return ValidationResult(
                passed=passed,
                rule_name=rule.name,
                level=rule.level,
                message=f"正则匹配{'成功' if passed else '失败'}: {rule.regex_pattern}",
                details={"matched": match.group(0) if match else None},
            )
        except re.error as e:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message=f"正则表达式错误: {str(e)}",
            )

    def _validate_custom(
        self,
        rule: ValidationRule,
        api_name: str,
        status_code: Optional[int],
        response_time: Optional[float],
        response_body: Optional[str],
        response_json: Optional[Dict],
        response_headers: Optional[Dict[str, str]],
        request_data: Optional[Dict],
    ) -> ValidationResult:
        """执行自定义验证函数"""
        if not rule.custom_func:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message="自定义函数未定义",
            )

        try:
            result = rule.custom_func(
                api_name=api_name,
                status_code=status_code,
                response_time=response_time,
                response_body=response_body,
                response_json=response_json,
                response_headers=response_headers,
                request_data=request_data,
            )

            # 支持返回 bool 或 ValidationResult
            if isinstance(result, bool):
                return ValidationResult(
                    passed=result,
                    rule_name=rule.name,
                    level=rule.level,
                    message="自定义验证" + ("通过" if result else "失败"),
                )
            elif isinstance(result, ValidationResult):
                return result
            else:
                return ValidationResult(
                    passed=False,
                    rule_name=rule.name,
                    level=rule.level,
                    message=f"自定义函数返回类型错误: {type(result)}",
                )
        except Exception as e:
            return ValidationResult(
                passed=False,
                rule_name=rule.name,
                level=rule.level,
                message=f"自定义验证异常: {str(e)}",
            )

    @staticmethod
    def _get_nested_value(data: Dict, path: str) -> Any:
        """获取嵌套字典的值（支持点号分隔）"""
        if not path:
            return None

        keys = path.split(".")
        value = data

        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None

        return value

    @staticmethod
    def _parse_rule_from_dict(data: Dict) -> Optional[ValidationRule]:
        """从字典解析规则"""
        try:
            rule_type = RuleType(data.get("rule_type"))
            return ValidationRule(
                name=data.get("name"),
                rule_type=rule_type,
                enabled=data.get("enabled", True),
                level=data.get("level", "error"),
                expected_status=data.get("expected_status"),
                max_response_time=data.get("max_response_time"),
                biz_code_path=data.get("biz_code_path"),
                expected_biz_code=data.get("expected_biz_code"),
                json_schema=data.get("json_schema"),
                json_path=data.get("json_path"),
                json_path_expected=data.get("json_path_expected"),
                regex_pattern=data.get("regex_pattern"),
                regex_field=data.get("regex_field"),
                error_message=data.get("error_message"),
                api_pattern=data.get("api_pattern"),
            )
        except Exception as e:
            logger.warning(f"解析规则失败: {e}")
            return None

    def get_summary(self, results: List[ValidationResult]) -> Dict[str, Any]:
        """获取验证结果摘要"""
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        failed = total - passed

        errors = [r for r in results if not r.passed and r.level == "error"]
        warnings = [r for r in results if not r.passed and r.level == "warning"]

        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": (passed / total * 100) if total > 0 else 100.0,
            "errors": len(errors),
            "warnings": len(warnings),
            "error_messages": [r.message for r in errors],
            "warning_messages": [r.message for r in warnings],
        }

# -*- coding: utf-8 -*-
# @Time    : 2026/05/22
# @Author  : xuhaoo
# @File    : config_validator.py
# @Software: PyCharm

"""
配置验证器
提供配置项验证和友好的错误提示
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse


class ValidationError(Exception):
    """配置验证错误"""

    def __init__(self, field: str, message: str, suggestion: str = ""):
        self.field = field
        self.message = message
        self.suggestion = suggestion
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        """格式化错误消息"""
        msg = f"\n{'='*60}\n"
        msg += f"[ERROR] 配置错误: {self.field}\n"
        msg += f"{'='*60}\n"
        msg += f"问题: {self.message}\n"
        if self.suggestion:
            msg += f"\n[建议] {self.suggestion}\n"
        msg += f"{'='*60}\n"
        return msg


class ConfigValidator:
    """配置验证器"""

    def __init__(self):
        self.errors: List[ValidationError] = []
        self.warnings: List[str] = []

    def validate_required(self, value: Any, field: str, description: str = "") -> bool:
        """
        验证必填项

        Args:
            value: 配置值
            field: 字段名
            description: 字段描述

        Returns:
            bool: 是否通过验证
        """
        if value is None or value == "":
            desc = description or field
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"{desc} 不能为空",
                    suggestion=f"请在 config.yaml 或环境变量中设置 {field}",
                )
            )
            return False
        return True

    def validate_url(self, url: str, field: str, require_scheme: bool = True) -> bool:
        """
        验证 URL 格式

        Args:
            url: URL 字符串
            field: 字段名
            require_scheme: 是否要求包含协议（http/https）

        Returns:
            bool: 是否通过验证
        """
        if not url:
            return True  # 空值由 validate_required 处理

        try:
            parsed = urlparse(url)

            if require_scheme and not parsed.scheme:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"URL 缺少协议: {url}",
                        suggestion="URL 应该以 http:// 或 https:// 开头，例如: http://example.com",
                    )
                )
                return False

            if require_scheme and parsed.scheme not in ["http", "https"]:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"URL 协议不支持: {parsed.scheme}",
                        suggestion="只支持 http 和 https 协议",
                    )
                )
                return False

            if not parsed.netloc:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"URL 格式无效: {url}",
                        suggestion="URL 应该包含主机名，例如: http://example.com",
                    )
                )
                return False

            return True

        except Exception as e:
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"URL 格式错误: {str(e)}",
                    suggestion="请检查 URL 格式是否正确",
                )
            )
            return False

    def validate_port(self, port: Any, field: str) -> bool:
        """
        验证端口号

        Args:
            port: 端口号
            field: 字段名

        Returns:
            bool: 是否通过验证
        """
        if port is None:
            return True

        try:
            port_int = int(port)
            if port_int < 1 or port_int > 65535:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"端口号超出范围: {port}",
                        suggestion="端口号应该在 1-65535 之间",
                    )
                )
                return False
            return True
        except (ValueError, TypeError):
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"端口号格式错误: {port}",
                    suggestion="端口号应该是数字，例如: 3306",
                )
            )
            return False

    def validate_positive_int(self, value: Any, field: str, min_value: int = 1) -> bool:
        """
        验证正整数

        Args:
            value: 值
            field: 字段名
            min_value: 最小值

        Returns:
            bool: 是否通过验证
        """
        if value is None:
            return True

        try:
            int_value = int(value)
            if int_value < min_value:
                self.errors.append(
                    ValidationError(
                        field=field, message=f"值太小: {value}", suggestion=f"应该 >= {min_value}"
                    )
                )
                return False
            return True
        except (ValueError, TypeError):
            self.errors.append(
                ValidationError(
                    field=field, message=f"不是有效的整数: {value}", suggestion="请输入整数值"
                )
            )
            return False

    def validate_range(self, value: Any, field: str, min_val: float, max_val: float) -> bool:
        """
        验证数值范围

        Args:
            value: 值
            field: 字段名
            min_val: 最小值
            max_val: 最大值

        Returns:
            bool: 是否通过验证
        """
        if value is None:
            return True

        try:
            num_value = float(value)
            if num_value < min_val or num_value > max_val:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"值超出范围: {value}",
                        suggestion=f"应该在 {min_val} 到 {max_val} 之间",
                    )
                )
                return False
            return True
        except (ValueError, TypeError):
            self.errors.append(
                ValidationError(
                    field=field, message=f"不是有效的数值: {value}", suggestion="请输入数字"
                )
            )
            return False

    def validate_file_exists(self, path: str, field: str) -> bool:
        """
        验证文件是否存在

        Args:
            path: 文件路径
            field: 字段名

        Returns:
            bool: 是否通过验证
        """
        if not path:
            return True

        file_path = Path(path)
        if not file_path.exists():
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"文件不存在: {path}",
                    suggestion=f"请检查文件路径是否正确，或创建该文件",
                )
            )
            return False

        if not file_path.is_file():
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"路径不是文件: {path}",
                    suggestion="请提供文件路径，而不是目录路径",
                )
            )
            return False

        return True

    def validate_dir_exists(self, path: str, field: str, create_if_missing: bool = False) -> bool:
        """
        验证目录是否存在

        Args:
            path: 目录路径
            field: 字段名
            create_if_missing: 如果不存在是否自动创建

        Returns:
            bool: 是否通过验证
        """
        if not path:
            return True

        dir_path = Path(path)
        if not dir_path.exists():
            if create_if_missing:
                try:
                    dir_path.mkdir(parents=True, exist_ok=True)
                    self.warnings.append(f"✅ 自动创建目录: {path}")
                    return True
                except Exception as e:
                    self.errors.append(
                        ValidationError(
                            field=field,
                            message=f"无法创建目录: {path}",
                            suggestion=f"错误: {str(e)}",
                        )
                    )
                    return False
            else:
                self.errors.append(
                    ValidationError(
                        field=field,
                        message=f"目录不存在: {path}",
                        suggestion=f"请创建目录: mkdir -p {path}",
                    )
                )
                return False

        if not dir_path.is_dir():
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"路径不是目录: {path}",
                    suggestion="请提供目录路径，而不是文件路径",
                )
            )
            return False

        return True

    def validate_enum(self, value: Any, field: str, allowed_values: List[Any]) -> bool:
        """
        验证枚举值

        Args:
            value: 值
            field: 字段名
            allowed_values: 允许的值列表

        Returns:
            bool: 是否通过验证
        """
        if value is None:
            return True

        if value not in allowed_values:
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"无效的值: {value}",
                    suggestion=f"允许的值: {', '.join(map(str, allowed_values))}",
                )
            )
            return False

        return True

    def validate_email(self, email: str, field: str) -> bool:
        """
        验证邮箱格式

        Args:
            email: 邮箱地址
            field: 字段名

        Returns:
            bool: 是否通过验证
        """
        if not email:
            return True

        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        if not re.match(email_pattern, email):
            self.errors.append(
                ValidationError(
                    field=field,
                    message=f"邮箱格式无效: {email}",
                    suggestion="邮箱格式应该是: user@example.com",
                )
            )
            return False

        return True

    def add_warning(self, message: str):
        """添加警告信息"""
        self.warnings.append(f"[WARNING] {message}")

    def has_errors(self) -> bool:
        """是否有错误"""
        return len(self.errors) > 0

    def has_warnings(self) -> bool:
        """是否有警告"""
        return len(self.warnings) > 0

    def get_summary(self) -> str:
        """获取验证摘要"""
        summary = []

        if self.has_errors():
            summary.append(f"\n[ERROR] 发现 {len(self.errors)} 个配置错误:\n")
            for error in self.errors:
                summary.append(str(error))

        if self.has_warnings():
            summary.append(f"\n[WARNING] 发现 {len(self.warnings)} 个警告:\n")
            for warning in self.warnings:
                summary.append(warning)

        if not self.has_errors() and not self.has_warnings():
            summary.append("\n[OK] 配置验证通过！\n")

        return "\n".join(summary)

    def raise_if_errors(self):
        """如果有错误则抛出异常"""
        if self.has_errors():
            raise ValidationError(
                field="配置验证",
                message=f"发现 {len(self.errors)} 个配置错误",
                suggestion="请修复上述错误后重试",
            )


def validate_config(config: Dict[str, Any], strict: bool = True) -> Tuple[bool, str]:
    """
    验证配置

    Args:
        config: 配置字典
        strict: 是否严格模式（有警告也返回失败）

    Returns:
        tuple: (是否通过, 验证摘要)
    """
    validator = ConfigValidator()

    # 验证必填项
    validator.validate_required(config.get("CURRENT_ENV"), "CURRENT_ENV", "当前环境")

    # 验证 URL
    if "GATEWAY_HOST" in config:
        validator.validate_url(config["GATEWAY_HOST"], "GATEWAY_HOST")

    if "GRAFANA_URL" in config:
        validator.validate_url(config["GRAFANA_URL"], "GRAFANA_URL")

    if "SKYWALKING_OAP_URL" in config:
        validator.validate_url(config["SKYWALKING_OAP_URL"], "SKYWALKING_OAP_URL")

    # 验证端口
    if "DB_PORT" in config:
        validator.validate_port(config["DB_PORT"], "DB_PORT")

    # 验证正整数
    if "LOCUST_USERS" in config:
        validator.validate_positive_int(config["LOCUST_USERS"], "LOCUST_USERS", min_value=1)

    if "LOCUST_SPAWN_RATE" in config:
        validator.validate_positive_int(
            config["LOCUST_SPAWN_RATE"], "LOCUST_SPAWN_RATE", min_value=1
        )

    if "LOCUST_RUN_TIME" in config:
        validator.validate_positive_int(config["LOCUST_RUN_TIME"], "LOCUST_RUN_TIME", min_value=1)

    # 验证范围
    if "WAIT_MIN" in config and "WAIT_MAX" in config:
        wait_min = config.get("WAIT_MIN", 0)
        wait_max = config.get("WAIT_MAX", 0)
        if wait_min and wait_max and float(wait_min) > float(wait_max):
            validator.errors.append(
                ValidationError(
                    field="WAIT_MIN/WAIT_MAX",
                    message=f"WAIT_MIN ({wait_min}) 不能大于 WAIT_MAX ({wait_max})",
                    suggestion="请调整等待时间范围",
                )
            )

    # 验证目录
    if "LOCUST_OUTPUT_DIR" in config:
        validator.validate_dir_exists(
            config["LOCUST_OUTPUT_DIR"], "LOCUST_OUTPUT_DIR", create_if_missing=True
        )

    # 验证枚举值
    if "CURRENT_ENV" in config:
        validator.validate_enum(config["CURRENT_ENV"], "CURRENT_ENV", ["dev", "uat", "prod"])

    # 检查数据库配置完整性
    db_fields = ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"]
    db_config_count = sum(1 for field in db_fields if config.get(field))
    if 0 < db_config_count < len(db_fields):
        validator.add_warning(
            f"数据库配置不完整（{db_config_count}/{len(db_fields)}），"
            "部分功能可能无法使用（历史对比、数据持久化）"
        )

    # 检查监控配置
    if config.get("ENABLE_GRAFANA_MONITORING") and not config.get("GRAFANA_URL"):
        validator.add_warning("已启用 Grafana 监控，但未配置 GRAFANA_URL")

    if config.get("ENABLE_SKYWALKING_MONITORING") and not config.get("SKYWALKING_OAP_URL"):
        validator.add_warning("已启用 SkyWalking 监控，但未配置 SKYWALKING_OAP_URL")

    # 生成摘要
    summary = validator.get_summary()

    # 判断是否通过
    passed = not validator.has_errors()
    if strict:
        passed = passed and not validator.has_warnings()

    return passed, summary

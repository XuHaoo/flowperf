# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : yaml_loader.py
# @Software: PyCharm

"""
config/yaml_loader.py — YAML 配置加载器
支持环境变量占位符、配置合并、类型转换
"""
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Union

import yaml


class YAMLConfigLoader:
    """YAML 配置加载器"""

    def __init__(self, config_file: str = "config.yaml"):
        """
        初始化配置加载器

        Args:
            config_file: 配置文件路径（相对于项目根目录）
        """
        self.base_dir = Path(__file__).parent.parent
        self.config_file = self.base_dir / config_file
        self._config = None
        self._env_config = None
        self._load_config()

    def _load_config(self):
        """加载 YAML 配置文件"""
        if not self.config_file.exists():
            raise FileNotFoundError(f"配置文件不存在: {self.config_file}")

        with open(self.config_file, "r", encoding="utf-8") as f:
            self._config = yaml.safe_load(f)

        # 解析当前环境
        current_env = self._resolve_value(self._config.get("current_env", "uat"))

        # 获取公共配置和环境配置
        common_config = self._config.get("common", {})
        env_configs = self._config.get("environments", {})

        if current_env not in env_configs:
            raise ValueError(f"未找到环境配置: {current_env}，可用环境: {list(env_configs.keys())}")

        env_specific_config = env_configs[current_env]

        # 合并配置：环境配置覆盖公共配置
        self._env_config = self._merge_config(common_config, env_specific_config)
        self._env_config["_current_env"] = current_env

    def _merge_config(self, base: Dict, override: Dict) -> Dict:
        """
        深度合并配置字典

        Args:
            base: 基础配置（公共配置）
            override: 覆盖配置（环境配置）

        Returns:
            合并后的配置
        """
        result = base.copy()

        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                # 递归合并嵌套字典
                result[key] = self._merge_config(result[key], value)
            else:
                # 直接覆盖
                result[key] = value

        return result

    def _resolve_value(self, value: Any) -> Any:
        """
        解析配置值，支持环境变量占位符

        格式：
        - ${VAR_NAME}：从环境变量读取，不存在则报错
        - ${VAR_NAME:default}：从环境变量读取，不存在则使用默认值

        Args:
            value: 原始配置值

        Returns:
            解析后的值
        """
        if not isinstance(value, str):
            return value

        # 匹配 ${VAR_NAME} 或 ${VAR_NAME:default}
        pattern = r"\$\{([^}:]+)(?::([^}]*))?\}"

        def replace_env_var(match):
            var_name = match.group(1)
            default_value = match.group(2)

            # 从环境变量获取值
            env_value = os.getenv(var_name)

            if env_value is not None:
                return env_value
            elif default_value is not None:
                return default_value
            else:
                raise ValueError(f"环境变量 {var_name} 未设置且没有默认值")

        # 替换所有占位符
        resolved = re.sub(pattern, replace_env_var, value)

        return resolved

    def _resolve_dict(self, config: Dict) -> Dict:
        """递归解析字典中的所有值"""
        result = {}
        for key, value in config.items():
            if isinstance(value, dict):
                result[key] = self._resolve_dict(value)
            elif isinstance(value, list):
                result[key] = [self._resolve_value(v) for v in value]
            else:
                result[key] = self._resolve_value(value)
        return result

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号路径）

        Args:
            key: 配置键，支持点号分隔的路径（如 'grafana.url'）
            default: 默认值

        Returns:
            配置值
        """
        keys = key.split(".")
        value = self._env_config

        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        # 解析环境变量占位符
        return self._resolve_value(value)

    def get_int(self, key: str, default: int = 0) -> int:
        """获取整数配置"""
        value = self.get(key, default)
        try:
            return int(value)
        except (ValueError, TypeError):
            return default

    def get_float(self, key: str, default: float = 0.0) -> float:
        """获取浮点数配置"""
        value = self.get(key, default)
        try:
            return float(value)
        except (ValueError, TypeError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        """获取布尔配置"""
        value = self.get(key, default)

        if isinstance(value, bool):
            return value

        if isinstance(value, str):
            return value.lower() in ("true", "yes", "1", "on")

        return bool(value)

    def get_list(self, key: str, default: List = None) -> List:
        """获取列表配置"""
        value = self.get(key, default or [])

        if isinstance(value, list):
            return [self._resolve_value(v) for v in value]

        # 如果是字符串，尝试按逗号分割
        if isinstance(value, str):
            if not value.strip():
                return []
            return [v.strip() for v in value.split(",") if v.strip()]

        return default or []

    def get_dict(self, key: str, default: Dict = None) -> Dict:
        """获取字典配置"""
        value = self.get(key, default or {})

        if isinstance(value, dict):
            return self._resolve_dict(value)

        return default or {}

    def get_env(self) -> str:
        """获取当前环境"""
        return self._env_config.get("_current_env", "uat")

    def get_all(self) -> Dict:
        """获取完整的环境配置（已解析）"""
        return self._resolve_dict(self._env_config)

    def reload(self):
        """重新加载配置文件"""
        self._load_config()


# 全局配置加载器实例
yaml_config_loader = YAMLConfigLoader()


# 便捷函数
def get_config(key: str, default: Any = None) -> Any:
    """获取配置值"""
    return yaml_config_loader.get(key, default)


def get_env() -> str:
    """获取当前环境"""
    return yaml_config_loader.get_env()


def reload_config():
    """重新加载配置"""
    yaml_config_loader.reload()

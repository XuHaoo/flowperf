# -*- coding: utf-8 -*-
# @Time    : 2026/05/15
# @Author  : xuhaoo
# @File    : env_loader.py
# @Software: PyCharm

"""
环境配置加载器
支持多环境配置（dev/uat/prod）和配置热加载
"""

import os
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional

from dotenv import dotenv_values, load_dotenv


class ConfigLoader:
    """配置加载器，支持多环境和热加载"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "_initialized"):
            return

        self._initialized = True
        self.base_dir = Path(__file__).parent.parent
        self._current_env = None
        self._config_cache: Dict[str, str] = {}
        self._last_modified: Dict[str, float] = {}
        self._callbacks: list[Callable] = []
        self._watch_thread: Optional[threading.Thread] = None
        self._watching = False

        # 加载初始配置
        self.load_config()

    def get_env(self) -> str:
        """获取当前环境"""
        if self._current_env:
            return self._current_env

        # 优先从环境变量读取
        env = os.getenv("ENV", os.getenv("ENVIRONMENT", "uat"))
        self._current_env = env.lower()
        return self._current_env

    def set_env(self, env: str):
        """设置当前环境"""
        if env.lower() not in ["dev", "uat", "prod"]:
            raise ValueError(f"Invalid environment: {env}. Must be one of: dev, uat, prod")

        self._current_env = env.lower()
        os.environ["ENV"] = self._current_env
        self.load_config()

    def get_env_file_path(self, env: Optional[str] = None) -> Path:
        """获取环境配置文件路径"""
        env = env or self.get_env()
        return self.base_dir / f".env.{env}"

    def load_config(self, force: bool = False) -> Dict[str, str]:
        """
        加载配置

        Args:
            force: 是否强制重新加载

        Returns:
            配置字典
        """
        env = self.get_env()
        env_file = self.get_env_file_path(env)

        # 检查文件是否存在
        if not env_file.exists():
            print(f"Warning: Environment file {env_file} not found, falling back to .env")
            env_file = self.base_dir / ".env"
            if not env_file.exists():
                print(f"Warning: Default .env file not found")
                return self._config_cache

        # 检查文件是否被修改
        current_mtime = env_file.stat().st_mtime
        last_mtime = self._last_modified.get(str(env_file), 0)

        if not force and current_mtime <= last_mtime:
            return self._config_cache

        # 加载配置
        try:
            # 使用 dotenv_values 读取配置但不覆盖环境变量
            new_config = dotenv_values(env_file)

            # 更新环境变量
            for key, value in new_config.items():
                if value is not None:
                    os.environ[key] = value

            self._config_cache = dict(new_config)
            self._last_modified[str(env_file)] = current_mtime

            print(f"Configuration loaded from {env_file}")

            # 触发回调
            self._trigger_callbacks()

            return self._config_cache
        except Exception as e:
            print(f"Error loading configuration from {env_file}: {e}")
            return self._config_cache

    def reload_config(self):
        """重新加载配置"""
        return self.load_config(force=True)

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """获取配置值"""
        return os.getenv(key, default)

    def get_int(self, key: str, default: int = 0) -> int:
        """获取整数配置值"""
        value = self.get(key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        """获取布尔配置值"""
        value = self.get(key)
        if value is None:
            return default
        return value.lower() in ("true", "1", "yes", "on")

    def get_float(self, key: str, default: float = 0.0) -> float:
        """获取浮点数配置值"""
        value = self.get(key)
        if value is None:
            return default
        try:
            return float(value)
        except ValueError:
            return default

    def register_callback(self, callback: Callable):
        """注册配置变更回调"""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable):
        """取消注册配置变更回调"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _trigger_callbacks(self):
        """触发所有回调"""
        for callback in self._callbacks:
            try:
                callback()
            except Exception as e:
                print(f"Error in config callback: {e}")

    def start_watching(self, interval: float = 5.0):
        """
        启动配置文件监控

        Args:
            interval: 检查间隔（秒）
        """
        if self._watching:
            return

        self._watching = True
        self._watch_thread = threading.Thread(
            target=self._watch_config_file, args=(interval,), daemon=True
        )
        self._watch_thread.start()
        print(f"Configuration hot-reload started (checking every {interval}s)")

    def stop_watching(self):
        """停止配置文件监控"""
        self._watching = False
        if self._watch_thread:
            self._watch_thread.join(timeout=1)
            self._watch_thread = None
        print("Configuration hot-reload stopped")

    def _watch_config_file(self, interval: float):
        """监控配置文件变化"""
        while self._watching:
            try:
                self.load_config()
            except Exception as e:
                print(f"Error watching config file: {e}")
            time.sleep(interval)

    def get_all_config(self) -> Dict[str, str]:
        """获取所有配置"""
        return self._config_cache.copy()

    def print_config(self, mask_sensitive: bool = True):
        """
        打印当前配置

        Args:
            mask_sensitive: 是否遮蔽敏感信息
        """
        print(f"\n{'='*60}")
        print(f"Current Environment: {self.get_env().upper()}")
        print(f"Config File: {self.get_env_file_path()}")
        print(f"{'='*60}")

        sensitive_keys = ["password", "token", "key", "secret", "api_key"]

        for key, value in sorted(self._config_cache.items()):
            if mask_sensitive and any(s in key.lower() for s in sensitive_keys):
                value = "***MASKED***"
            print(f"{key}: {value}")

        print(f"{'='*60}\n")


# 全局配置加载器实例
config_loader = ConfigLoader()


def get_config_loader() -> ConfigLoader:
    """获取配置加载器实例"""
    return config_loader


def reload_config():
    """重新加载配置"""
    return config_loader.reload_config()


def get_env() -> str:
    """获取当前环境"""
    return config_loader.get_env()


def set_env(env: str):
    """设置当前环境"""
    config_loader.set_env(env)


def start_hot_reload(interval: float = 5.0):
    """启动配置热加载"""
    config_loader.start_watching(interval)


def stop_hot_reload():
    """停止配置热加载"""
    config_loader.stop_watching()

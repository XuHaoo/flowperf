# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:21
# @Author  : xuhaoo
# @File    : settings.py
# @Software: PyCharm

"""
config/settings.py — 全局配置中心
支持两种配置方式：
1. YAML 配置文件（推荐）：config.yaml
2. 环境变量 + .env 文件（向后兼容）

优先级：环境变量 > YAML 配置 > 默认值
"""

import os
from pathlib import Path

from config.env_loader import config_loader

# 尝试加载 YAML 配置（如果存在）
try:
    from config.yaml_loader import yaml_config_loader

    USE_YAML_CONFIG = True
    print(f"[OK] Using YAML config: config.yaml (env: {yaml_config_loader.get_env()})")
except Exception as e:
    USE_YAML_CONFIG = False
    print(f"[OK] Using .env config (env: {config_loader.get_env()})")


def get_config_value(yaml_key: str, env_key: str, default):
    """
    统一配置获取函数

    优先级：环境变量 > YAML 配置 > 默认值

    Args:
        yaml_key: YAML 配置键（点号分隔路径）
        env_key: 环境变量键
        default: 默认值
    """
    # 优先从环境变量获取
    env_value = os.getenv(env_key)
    if env_value is not None:
        return env_value

    # 其次从 YAML 配置获取
    if USE_YAML_CONFIG:
        yaml_value = yaml_config_loader.get(yaml_key)
        if yaml_value is not None:
            return yaml_value

    # 最后从 .env 文件获取
    return config_loader.get(env_key, default)


def get_config_int(yaml_key: str, env_key: str, default: int) -> int:
    """获取整数配置"""
    if USE_YAML_CONFIG:
        return yaml_config_loader.get_int(yaml_key, default)
    return config_loader.get_int(env_key, default)


def get_config_bool(yaml_key: str, env_key: str, default: bool) -> bool:
    """获取布尔配置"""
    if USE_YAML_CONFIG:
        return yaml_config_loader.get_bool(yaml_key, default)
    return config_loader.get_bool(env_key, default)


def get_config_list(yaml_key: str, env_key: str, default: list) -> list:
    """获取列表配置"""
    if USE_YAML_CONFIG:
        return yaml_config_loader.get_list(yaml_key, default)

    # .env 方式：逗号分隔
    value = config_loader.get(env_key, "")
    if value:
        return [v.strip() for v in value.split(",") if v.strip()]
    return default


# ── 环境配置 ──────────────────────────────────────────────────
# 当前环境：dev/uat/prod
CURRENT_ENV = yaml_config_loader.get_env() if USE_YAML_CONFIG else config_loader.get_env()

# ── 路径 ──────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
HAR_OUTPUT_DIR: Path = BASE_DIR / "har_files"
HAR_ARCHIVE_DIR: Path = BASE_DIR / "har_archive"
LOCUST_OUTPUT_DIR: Path = BASE_DIR / "locust_output"
LOCUST_REPORT_DIR: Path = BASE_DIR / "locust_output" / "reports"
PERF_ACCOUNTS_FILE: Path = BASE_DIR / "perf_accounts.txt"

# ── 账号凭证 ──────────────────────────────────────────────────
USERNAME: str = get_config_value("auth.username", "PF_USERNAME", "XXX")
PASSWORD: str = get_config_value("auth.password", "PF_PASSWORD", "XXX")
PERF_PASSWORD: str = get_config_value("auth.perf_password", "PF_PERF_PASSWORD", "XXX")
PERF_LOGIN_API: str = get_config_value(
    "auth.login_api",
    "PF_PERF_LOGIN_API",
    "https://example.com/api/v1/accounts/login",
)

# ── 目标站点 ──────────────────────────────────────────────────
LOGIN_URL: str = get_config_value(
    "target.login_url",
    "PF_LOGIN_URL",
    "https://example.com/",
)
LOGIN_SUCCESS_URL_KEYWORD: str = get_config_value(
    "target.login_success_keyword", "PF_LOGIN_SUCCESS_KEYWORD", "example.com"
)
GATEWAY_HOST: str = get_config_value(
    "target.gateway_host", "PF_GATEWAY_HOST", "http://gateway.example.com"
)

# ── 网关 & Swagger ────────────────────────────────────────────
SWAGGER_URL_TEMPLATE: str = f"{GATEWAY_HOST}/{{server_name}}/v2/api-docs"
SWAGGER_TIMEOUT: int = get_config_int("swagger.timeout", "PF_SWAGGER_TIMEOUT", 10)
SWAGGER_CACHE_ENABLED: bool = get_config_bool(
    "swagger.cache_enabled", "PF_SWAGGER_CACHE_ENABLED", True
)

# ── Playwright 录制 ───────────────────────────────────────────
HEADLESS: bool = get_config_bool("playwright.headless", "PF_HEADLESS", False)
RECORD_WAIT_SECONDS: int = get_config_int("playwright.record_wait_seconds", "PF_RECORD_WAIT", 60)
PAGE_TIMEOUT_MS: int = get_config_int("playwright.page_timeout_ms", "PF_PAGE_TIMEOUT_MS", 30000)
VIEWPORT_WIDTH: int = get_config_int("playwright.viewport_width", "PF_VIEWPORT_WIDTH", 1920)
VIEWPORT_HEIGHT: int = get_config_int("playwright.viewport_height", "PF_VIEWPORT_HEIGHT", 1080)
IGNORE_HTTPS_ERRORS: bool = get_config_bool(
    "playwright.ignore_https_errors", "PF_IGNORE_HTTPS_ERRORS", True
)
RECORD_HAR_MODE: str = get_config_value("playwright.record_har_mode", "PF_RECORD_HAR_MODE", "full")
RECORD_HAR_CONTENT: str = get_config_value(
    "playwright.record_har_content", "PF_RECORD_HAR_CONTENT", "attach"
)

# ── Locust 生成 ───────────────────────────────────────────────
ALLOWED_METHODS: set = set(
    get_config_list("locust_generator.allowed_methods", "PF_ALLOWED_METHODS", ["GET"])
)
LOCUST_WAIT_MIN: float = float(
    get_config_value("locust_generator.wait_min", "PF_LOCUST_WAIT_MIN", "1.0")
)
LOCUST_WAIT_MAX: float = float(
    get_config_value("locust_generator.wait_max", "PF_LOCUST_WAIT_MAX", "3.0")
)

# ── Locust 压测执行 ───────────────────────────────────────────
LOCUST_USERS: int = get_config_int("locust.users", "PF_LOCUST_USERS", 10)
LOCUST_SPAWN_RATE: int = get_config_int("locust.spawn_rate", "PF_LOCUST_SPAWN_RATE", 2)
LOCUST_RUN_TIME: int = get_config_int("locust.run_time", "PF_LOCUST_RUN_TIME", 60)

# ── Header 提取 ───────────────────────────────────────────────
AUTH_HEADER_CANDIDATES: list = get_config_list(
    "headers.auth_candidates",
    "PF_AUTH_HEADER_CANDIDATES",
    [
        "Authorization",
        "accessToken",
        "X-Token",
        "X-Auth-Token",
        "X-Access-Token",
        "token",
        "access_token",
    ],
)
COMMON_HEADER_CANDIDATES: list = get_config_list(
    "headers.common_candidates",
    "PF_COMMON_HEADER_CANDIDATES",
    [
        "Content-Type",
        "Accept",
        "X-Requested-With",
        "X-App-Version",
        "X-Platform",
        "channel",
        "source",
    ],
)

# ── 性能优化开关 ──────────────────────────────────────────────
ENABLE_BIZ_ERROR_CHECK: bool = get_config_bool(
    "performance.enable_biz_error_check", "PF_ENABLE_BIZ_ERROR_CHECK", True
)
ENABLE_DETAILED_FAILURE_LOG: bool = get_config_bool(
    "performance.enable_detailed_failure_log", "PF_ENABLE_DETAILED_FAILURE_LOG", True
)
REQUEST_TIMEOUT: int = get_config_int("performance.request_timeout", "PF_REQUEST_TIMEOUT", 30)
CONNECTION_POOL_SIZE: int = get_config_int(
    "performance.connection_pool_size", "PF_CONNECTION_POOL_SIZE", 10
)
CONNECTION_POOL_MAXSIZE: int = get_config_int(
    "performance.connection_pool_maxsize", "PF_CONNECTION_POOL_MAXSIZE", 10
)

# ── Grafana 监控集成 ──────────────────────────────────────────
GRAFANA_URL: str = get_config_value("grafana.url", "PF_GRAFANA_URL", "http://192.0.2.1:3001")
GRAFANA_USERNAME: str = get_config_value("grafana.username", "PF_GRAFANA_USERNAME", "admin")
GRAFANA_PASSWORD: str = get_config_value(
    "grafana.password", "PF_GRAFANA_PASSWORD", "XXX"
)
ENABLE_GRAFANA_MONITORING: bool = get_config_bool(
    "grafana.enabled", "PF_ENABLE_GRAFANA_MONITORING", True
)
GRAFANA_MONITOR_SERVICES: list = get_config_list(
    "grafana.services",
    "PF_GRAFANA_MONITOR_SERVICES",
    [
        "agent",
        "apigateway",
        "manager",
        "search",
    ],
)

# Grafana 服务 namespace 映射（可选，用于加速查找或指定特定 namespace）
GRAFANA_SERVICE_NAMESPACES: dict = get_config_value(
    "grafana.service_namespaces",
    "PF_GRAFANA_SERVICE_NAMESPACES",
    {},
)

# ── SkyWalking 监控集成 ───────────────────────────────────────
SKYWALKING_OAP_URL: str = get_config_value(
    "skywalking.oap_url", "PF_SKYWALKING_OAP_URL", "http://XXXXX:8080"
)
ENABLE_SKYWALKING_MONITORING: bool = get_config_bool(
    "skywalking.enabled", "PF_ENABLE_SKYWALKING_MONITORING", True
)
SKYWALKING_MONITOR_SERVICES: list = get_config_list(
    "skywalking.services", "PF_SKYWALKING_MONITOR_SERVICES", GRAFANA_MONITOR_SERVICES
)

# ── 慢SQL监控配置 ─────────────────────────────────────────────
def get_slow_sql_config() -> dict:
    """获取慢SQL监控配置"""
    if USE_YAML_CONFIG:
        return yaml_config_loader.get_dict("slow_sql", {
            "enabled": True,
            "top_n": 10,
            "latency_threshold": 1000,
            "severity_thresholds": {
                "critical": 5000,
                "high": 2000,
                "medium": 1000
            }
        })
    # 向后兼容：从环境变量获取
    return {
        "enabled": get_config_bool("slow_sql.enabled", "PF_SLOW_SQL_ENABLED", True),
        "top_n": get_config_int("slow_sql.top_n", "PF_SLOW_SQL_TOP_N", 10),
        "latency_threshold": get_config_int("slow_sql.latency_threshold", "PF_SLOW_SQL_LATENCY_THRESHOLD", 1000),
        "severity_thresholds": {
            "critical": get_config_int("slow_sql.severity.critical", "PF_SLOW_SQL_SEVERITY_CRITICAL", 5000),
            "high": get_config_int("slow_sql.severity.high", "PF_SLOW_SQL_SEVERITY_HIGH", 2000),
            "medium": get_config_int("slow_sql.severity.medium", "PF_SLOW_SQL_SEVERITY_MEDIUM", 1000),
        }
    }

SLOW_SQL_CONFIG: dict = get_slow_sql_config()

# ── 企业微信通知 ──────────────────────────────────────────────
WECOM_WEBHOOK_URL: str = get_config_value("wecom.webhook_url", "PF_WECOM_WEBHOOK_URL", "")
ENABLE_WECOM_NOTIFICATION: bool = get_config_bool(
    "wecom.enabled", "PF_ENABLE_WECOM_NOTIFICATION", False
)
REPORT_URL_PREFIX: str = get_config_value("wecom.report_url_prefix", "PF_REPORT_URL_PREFIX", "")
WECOM_MENTIONED_USERS: list = get_config_list(
    "wecom.mentioned_users", "PF_WECOM_MENTIONED_USERS", []
)


# ── 配置热加载 ────────────────────────────────────────────────
def reload_settings():
    """重新加载所有配置"""
    if USE_YAML_CONFIG:
        yaml_config_loader.reload()
        print(f"[OK] YAML config reloaded (env: {yaml_config_loader.get_env()})")
    else:
        config_loader.reload_config()
        print(f"[OK] .env config reloaded (env: {config_loader.get_env()})")

    # 重新加载所有全局变量
    global CURRENT_ENV, USERNAME, PASSWORD, PERF_PASSWORD, PERF_LOGIN_API
    global LOGIN_URL, LOGIN_SUCCESS_URL_KEYWORD, GATEWAY_HOST
    global HEADLESS, RECORD_WAIT_SECONDS, LOCUST_USERS, LOCUST_SPAWN_RATE, LOCUST_RUN_TIME
    global ENABLE_BIZ_ERROR_CHECK, ENABLE_DETAILED_FAILURE_LOG, REQUEST_TIMEOUT
    global CONNECTION_POOL_SIZE, CONNECTION_POOL_MAXSIZE
    global GRAFANA_URL, GRAFANA_USERNAME, GRAFANA_PASSWORD, ENABLE_GRAFANA_MONITORING
    global SKYWALKING_OAP_URL, ENABLE_SKYWALKING_MONITORING
    global WECOM_WEBHOOK_URL, ENABLE_WECOM_NOTIFICATION, REPORT_URL_PREFIX

    CURRENT_ENV = yaml_config_loader.get_env() if USE_YAML_CONFIG else config_loader.get_env()
    USERNAME = get_config_value("auth.username", "PF_USERNAME", "XXX")
    PASSWORD = get_config_value("auth.password", "PF_PASSWORD", "XXX")
    PERF_PASSWORD = get_config_value("auth.perf_password", "PF_PERF_PASSWORD", "XXX")
    PERF_LOGIN_API = get_config_value(
        "auth.login_api",
        "PF_PERF_LOGIN_API",
        "https://example.com/api/v1/accounts/login",
    )
    LOGIN_URL = get_config_value(
        "target.login_url",
        "PF_LOGIN_URL",
        "https://example.com/",
    )
    LOGIN_SUCCESS_URL_KEYWORD = get_config_value(
        "target.login_success_keyword", "PF_LOGIN_SUCCESS_KEYWORD", "example.com"
    )
    GATEWAY_HOST = get_config_value(
        "target.gateway_host", "PF_GATEWAY_HOST", "http://gateway.example.com"
    )
    HEADLESS = get_config_bool("playwright.headless", "PF_HEADLESS", False)
    RECORD_WAIT_SECONDS = get_config_int("playwright.record_wait_seconds", "PF_RECORD_WAIT", 60)
    LOCUST_USERS = get_config_int("locust.users", "PF_LOCUST_USERS", 10)
    LOCUST_SPAWN_RATE = get_config_int("locust.spawn_rate", "PF_LOCUST_SPAWN_RATE", 2)
    LOCUST_RUN_TIME = get_config_int("locust.run_time", "PF_LOCUST_RUN_TIME", 60)
    ENABLE_BIZ_ERROR_CHECK = get_config_bool(
        "performance.enable_biz_error_check", "PF_ENABLE_BIZ_ERROR_CHECK", True
    )
    ENABLE_DETAILED_FAILURE_LOG = get_config_bool(
        "performance.enable_detailed_failure_log", "PF_ENABLE_DETAILED_FAILURE_LOG", True
    )
    REQUEST_TIMEOUT = get_config_int("performance.request_timeout", "PF_REQUEST_TIMEOUT", 30)
    CONNECTION_POOL_SIZE = get_config_int(
        "performance.connection_pool_size", "PF_CONNECTION_POOL_SIZE", 10
    )
    CONNECTION_POOL_MAXSIZE = get_config_int(
        "performance.connection_pool_maxsize", "PF_CONNECTION_POOL_MAXSIZE", 10
    )
    GRAFANA_URL = get_config_value("grafana.url", "PF_GRAFANA_URL", "http://192.0.2.1:3001")
    GRAFANA_USERNAME = get_config_value("grafana.username", "PF_GRAFANA_USERNAME", "admin")
    GRAFANA_PASSWORD = get_config_value(
        "grafana.password", "PF_GRAFANA_PASSWORD", "XXX"
    )
    ENABLE_GRAFANA_MONITORING = get_config_bool(
        "grafana.enabled", "PF_ENABLE_GRAFANA_MONITORING", True
    )
    SKYWALKING_OAP_URL = get_config_value(
        "skywalking.oap_url", "PF_SKYWALKING_OAP_URL", "http://192.0.2.2:9080"
    )
    ENABLE_SKYWALKING_MONITORING = get_config_bool(
        "skywalking.enabled", "PF_ENABLE_SKYWALKING_MONITORING", True
    )
    WECOM_WEBHOOK_URL = get_config_value("wecom.webhook_url", "PF_WECOM_WEBHOOK_URL", "")
    ENABLE_WECOM_NOTIFICATION = get_config_bool(
        "wecom.enabled", "PF_ENABLE_WECOM_NOTIFICATION", False
    )
    REPORT_URL_PREFIX = get_config_value("wecom.report_url_prefix", "PF_REPORT_URL_PREFIX", "")

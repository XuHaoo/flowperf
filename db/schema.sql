-- flowperf 性能测试历史数据库表结构
-- 自动生成于数据库导出

-- 创建数据库
CREATE DATABASE IF NOT EXISTS perf_flow DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE perf_flow;

-- test_runs 表
CREATE TABLE IF NOT EXISTS `test_runs` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  `run_id` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '运行ID（时间戳格式：20260511_153020）',
  `run_time` datetime NOT NULL COMMENT '运行时间',
  `har_file_path` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'HAR文件路径',
  `locust_file_path` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Locust脚本路径',
  `report_file_path` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT '报告文件路径',
  `users` int DEFAULT NULL COMMENT '并发用户数',
  `spawn_rate` int DEFAULT NULL COMMENT '启动速率',
  `duration` int DEFAULT NULL COMMENT '持续时间（秒）',
  `gateway_host` varchar(200) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT '网关地址',
  `version_tag` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT '版本标签（可选，如v1.2.0）',
  `weight_strategy` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT 'mixed' COMMENT '权重策略（uniform=统一权重, mixed=混合权重）',
  `recording_method` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT '录制方式（auto=自动登录录制, manual=手动录制）',
  `notes` text COLLATE utf8mb4_unicode_ci COMMENT '备注信息',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `run_id` (`run_id`),
  KEY `idx_run_time` (`run_time`),
  KEY `idx_version_tag` (`version_tag`),
  KEY `idx_run_id` (`run_id`),
  KEY `idx_weight_strategy` (`weight_strategy`),
  KEY `idx_recording_method` (`recording_method`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='测试运行记录表';

-- api_metrics 表
CREATE TABLE IF NOT EXISTS `api_metrics` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  `run_id` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '关联test_runs.run_id',
  `api_name` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '接口名称（中文描述）',
  `api_url` varchar(1000) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT '接口URL路径',
  `method` varchar(10) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'HTTP方法（GET/POST等）',
  `request_count` int DEFAULT '0' COMMENT '请求总数',
  `failure_count` int DEFAULT '0' COMMENT '失败数',
  `median_response_time` float DEFAULT NULL COMMENT '中位数响应时间(ms)',
  `average_response_time` float DEFAULT NULL COMMENT '平均响应时间(ms)',
  `min_response_time` float DEFAULT NULL COMMENT '最小响应时间(ms)',
  `max_response_time` float DEFAULT NULL COMMENT '最大响应时间(ms)',
  `p90_response_time` float DEFAULT NULL COMMENT '90分位响应时间(ms)',
  `p95_response_time` float DEFAULT NULL COMMENT '95分位响应时间(ms)',
  `p99_response_time` float DEFAULT NULL COMMENT '99分位响应时间(ms)',
  `requests_per_second` float DEFAULT NULL COMMENT 'RPS（每秒请求数）',
  `failures_per_second` float DEFAULT NULL COMMENT '每秒失败数',
  `average_content_size` int DEFAULT NULL COMMENT '平均响应大小(bytes)',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_run_api` (`run_id`,`api_name`),
  KEY `idx_api_name` (`api_name`),
  KEY `idx_run_id` (`run_id`),
  CONSTRAINT `api_metrics_ibfk_1` FOREIGN KEY (`run_id`) REFERENCES `test_runs` (`run_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='接口性能数据表';

-- service_monitor_metrics 表
CREATE TABLE IF NOT EXISTS `service_monitor_metrics` (
  `id` int NOT NULL AUTO_INCREMENT,
  `run_id` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `service_name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `metric_name` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `timestamps` text COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'JSON array: timestamp list (milliseconds)',
  `values` text COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'JSON array: metric value list',
  `unit` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT '' COMMENT 'Unit (%, MB, KB/s, etc.)',
  `namespace` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'K8s namespace',
  `avg_value` decimal(10,2) DEFAULT NULL COMMENT 'Average value',
  `max_value` decimal(10,2) DEFAULT NULL COMMENT 'Maximum value',
  `min_value` decimal(10,2) DEFAULT NULL COMMENT 'Minimum value',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_run_id` (`run_id`),
  KEY `idx_service_name` (`service_name`),
  KEY `idx_metric_name` (`metric_name`),
  CONSTRAINT `service_monitor_metrics_ibfk_1` FOREIGN KEY (`run_id`) REFERENCES `test_runs` (`run_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Service monitoring metrics table';

-- skywalking_metrics 表
CREATE TABLE IF NOT EXISTS `skywalking_metrics` (
  `id` int NOT NULL AUTO_INCREMENT,
  `run_id` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL,
  `data_json` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_run_id` (`run_id`),
  KEY `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- bottleneck_detections 表
CREATE TABLE IF NOT EXISTS `bottleneck_detections` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `run_id` varchar(50) NOT NULL COMMENT '运行ID',
  `bottleneck_type` varchar(50) NOT NULL COMMENT '瓶颈类型: database/api/resource/network/cache',
  `severity` varchar(20) NOT NULL COMMENT '严重程度: critical/high/medium/low',
  `target` varchar(200) NOT NULL COMMENT '目标对象',
  `metrics` json DEFAULT NULL COMMENT '相关指标',
  `evidence` json DEFAULT NULL COMMENT '证据列表',
  `suggestion` text COMMENT '优化建议',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_run` (`run_id`),
  KEY `idx_type` (`bottleneck_type`),
  KEY `idx_severity` (`severity`),
  KEY `idx_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='瓶颈检测结果表 - 存储检测到的性能瓶颈及优化建议';

-- intelligent_analysis_reports 表
CREATE TABLE IF NOT EXISTS `intelligent_analysis_reports` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `run_id` varchar(50) NOT NULL COMMENT '运行ID',
  `analysis_mode` varchar(20) DEFAULT 'testing' COMMENT '分析模式: testing/production',
  `health_score` int DEFAULT '0' COMMENT '健康度评分0-100',
  `total_issues` int DEFAULT '0' COMMENT '问题总数',
  `critical_issues` int DEFAULT '0' COMMENT '严重问题数',
  `analysis_data` json DEFAULT NULL COMMENT '完整分析数据',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `run_id` (`run_id`),
  KEY `idx_run` (`run_id`),
  KEY `idx_mode` (`analysis_mode`),
  KEY `idx_score` (`health_score`),
  KEY `idx_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='智能分析报告表 - 存储完整的智能分析报告数据';

-- monitoring_precheck_reports 表
CREATE TABLE IF NOT EXISTS `monitoring_precheck_reports` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `run_id` varchar(50) NOT NULL COMMENT '测试运行ID',
  `grafana_status` varchar(20) DEFAULT 'unknown' COMMENT 'Grafana状态: healthy/warning/error/unknown',
  `skywalking_status` varchar(20) DEFAULT 'unknown' COMMENT 'SkyWalking状态: healthy/warning/error/unknown',
  `overall_status` varchar(20) DEFAULT 'unknown' COMMENT '总体状态: healthy/warning/error/unknown',
  `issues` text COMMENT '问题列表(JSON数组)',
  `recommendations` text COMMENT '建议列表(JSON数组)',
  `data_json` longtext COMMENT '完整预检查数据(JSON)',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_run_id` (`run_id`),
  KEY `idx_created_at` (`created_at`),
  KEY `idx_overall_status` (`overall_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='监控预检查报告表 - 存储测试前的监控系统健康检查结果';

-- monitoring_validation_reports 表
CREATE TABLE IF NOT EXISTS `monitoring_validation_reports` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `run_id` varchar(50) NOT NULL COMMENT '测试运行ID',
  `overall_health_score` int DEFAULT '0' COMMENT '总体健康度评分(0-100)',
  `overall_status` varchar(20) DEFAULT 'unknown' COMMENT '总体状态: excellent/good/warning/poor/unknown',
  `grafana_services_found` int DEFAULT '0' COMMENT 'Grafana找到的服务数',
  `grafana_services_total` int DEFAULT '0' COMMENT 'Grafana配置的服务总数',
  `grafana_coverage_percent` decimal(5,2) DEFAULT '0.00' COMMENT 'Grafana数据覆盖率(%)',
  `skywalking_services_found` int DEFAULT '0' COMMENT 'SkyWalking找到的服务数',
  `skywalking_services_total` int DEFAULT '0' COMMENT 'SkyWalking配置的服务总数',
  `recommendations` text COMMENT '建议列表(JSON数组)',
  `data_json` longtext COMMENT '完整验证数据(JSON)',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_run_id` (`run_id`),
  KEY `idx_created_at` (`created_at`),
  KEY `idx_health_score` (`overall_health_score`),
  KEY `idx_overall_status` (`overall_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='监控数据验证报告表 - 存储测试后的监控数据完整性验证结果';

-- performance_baselines 表
CREATE TABLE IF NOT EXISTS `performance_baselines` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT '主键ID',
  `metric_name` varchar(100) NOT NULL COMMENT '指标名称',
  `metric_type` varchar(50) NOT NULL COMMENT '指标类型：endpoint/service/system',
  `target_name` varchar(200) NOT NULL COMMENT '目标名称',
  `baseline_value` decimal(10,2) NOT NULL COMMENT '基线值',
  `confidence_interval` decimal(10,2) DEFAULT '0.00' COMMENT '置信区间',
  `sample_size` int DEFAULT '0' COMMENT '样本数量',
  `calculation_method` varchar(50) DEFAULT 'percentile' COMMENT '计算方法',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  KEY `idx_metric` (`metric_name`,`target_name`),
  KEY `idx_type` (`metric_type`),
  KEY `idx_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='性能基线表 - 存储各类性能指标的基线数据';

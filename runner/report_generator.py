# -*- coding: utf-8 -*-
# @Time    : 2026/03/27 16:17
# @Author  : xuhaoo
# @File    : report_generator.py
# @Software: PyCharm

"""
runner/report_generator.py

统一报告生成器。
将压测统计、压测分析结论、页面性能分析整合到同一个 HTML 文件，
通过 Tab 切换，无需打开多个页面。

Tab 结构：
  Tab 1  压测总览    — 总览卡片 + 趋势图 + 接口明细表
  Tab 2  性能分析    — 综合评级 + 问题接口 + 趋势判断 + 优化建议
  Tab 3  页面性能    — HAR 指标 + 资源分布 + TOP慢请求 + 错误请求
"""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from analyzer.intelligent_analyzer import IntelligentAnalyzer
from runner.page_perf_analyzer import PagePerfAnalyzer, PagePerfResult
from runner.result_analyzer import AnalysisResult, ResultAnalyzer
from utils.encoding_utils import detect_encoding
from utils.logger import get_logger

logger = get_logger(__name__)


class DecimalEncoder(json.JSONEncoder):
    """自定义JSON编码器，处理Decimal和datetime类型"""

    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.strftime("%Y-%m-%d %H:%M:%S")
        return super(DecimalEncoder, self).default(obj)


def generate(
    stats_csv: Path,
    history_csv: Path,
    har_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
    test_config: dict = None,
    name_url_map_path: Optional[Path] = None,
    current_run_id: Optional[str] = None,
) -> Optional[Path]:
    """
    生成统一的多 Tab HTML 报告。

    Args:
        stats_csv:   Locust *_stats.csv
        history_csv: Locust *_stats_history.csv
        har_path:    HAR 文件路径（用于页面性能分析，可选）
        output_path: 输出路径，None 时自动命名
        test_config: 压测配置信息 {"users":10,"run_time":60,...}
        current_run_id: 当前运行ID（用于历史对比）

    Returns:
        生成的 HTML 路径，失败返回 None
    """
    try:
        import pandas as pd
    except ImportError:
        logger.warning("未安装 pandas，跳过报告生成。执行: pip install pandas")
        return None

    if not stats_csv.exists() or not history_csv.exists():
        logger.warning(f"CSV 文件不存在: {stats_csv} / {history_csv}")
        return None

    logger.info(f"  stats   CSV : {stats_csv}")
    logger.info(f"  history CSV : {history_csv}")

    # ── 读取 CSV ─────────────────────────────────────────────
    try:
        df_stats = pd.read_csv(
            stats_csv, encoding=detect_encoding(stats_csv), encoding_errors="replace"
        )
        df_history = pd.read_csv(
            history_csv, encoding=detect_encoding(history_csv), encoding_errors="replace"
        )
        logger.info(f"  CSV 行数: stats={len(df_stats)}, history={len(df_history)}")
    except Exception as e:
        logger.warning(f"读取 CSV 失败: {e}", exc_info=True)
        return None

    # ── 读取 name→URL 映射 ───────────────────────────────────
    name_url_map: dict = {}  # name -> url 字符串（供现有渲染用）
    api_inventory: list = []  # 接口清单列表（供表格展示）
    if name_url_map_path and name_url_map_path.exists():
        try:
            raw = json.loads(name_url_map_path.read_text(encoding="utf-8"))
            for name, val in raw.items():
                if isinstance(val, dict):
                    name_url_map[name] = val.get("url", "")
                    api_inventory.append(
                        {
                            "name": name,
                            "url": val.get("url", ""),
                            "method": val.get("method", "GET"),
                            "har_status": val.get("har_status", 0),
                        }
                    )
                else:
                    # 旧格式兼容：值直接是 url 字符串
                    name_url_map[name] = val
                    api_inventory.append(
                        {
                            "name": name,
                            "url": val,
                            "method": "GET",
                            "har_status": 0,
                        }
                    )
        except Exception as e:
            logger.warning(f"读取 name_url_map 失败: {e}")

    # ── 历史对比分析 ─────────────────────────────────────────
    comparison_result = None
    trend_data = None
    if current_run_id:
        try:
            from analyzer.history_comparator import HistoryComparator
            from db import DBManager

            db = DBManager()

            # 获取当前运行的录制方式
            current_run = db.get_test_run(current_run_id)
            current_recording_method = current_run.recording_method if current_run else None

            # 获取相同录制方式的历史测试
            if current_recording_method:
                # 按录制方式查询
                same_method_runs = db.get_test_runs_by_recording_method(
                    current_recording_method, limit=20
                )
                # 排除当前运行
                baseline_candidates = [r for r in same_method_runs if r.run_id != current_run_id]

                if len(baseline_candidates) >= 1:
                    # 有相同录制方式的历史数据，选择最近的一次
                    baseline_run = baseline_candidates[0]
                    logger.info(
                        f"  对比基线: {baseline_run.run_id} "
                        f"(录制方式: {baseline_run.recording_method}, "
                        f"共 {len(baseline_candidates)} 条相同录制方式的历史数据)"
                    )

                    comparator = HistoryComparator(db)
                    comparison_result = comparator.compare_runs(baseline_run.run_id, current_run_id)
                    if comparison_result:
                        logger.info(
                            f"  对比完成: {len(comparison_result.degraded_apis)} 个接口性能下降"
                        )
                else:
                    logger.info(
                        f"  跳过历史对比: 没有相同录制方式({current_recording_method})的历史数据"
                    )
            else:
                # 没有录制方式信息，使用原逻辑（向后兼容）
                recent_runs = db.get_latest_test_runs(10)
                baseline_run = None

                for run in recent_runs:
                    if run.run_id != current_run_id:
                        baseline_run = run
                        break

                if baseline_run:
                    logger.info(f"  对比基线: {baseline_run.run_id} (录制方式: 未指定)")
                    comparator = HistoryComparator(db)
                    comparison_result = comparator.compare_runs(baseline_run.run_id, current_run_id)
                    if comparison_result:
                        logger.info(
                            f"  对比完成: {len(comparison_result.degraded_apis)} 个接口性能下降"
                        )

            # 获取性能趋势数据（最近10次测试）
            trend_data = db.get_performance_trend(limit=10)
            if trend_data:
                logger.info(f"  趋势数据: 获取到 {len(trend_data)} 次历史测试数据")

        except Exception as e:
            logger.warning(f"历史对比失败: {e}")

    # ── 压测分析 ─────────────────────────────────────────────
    # 找最近的 failure_report
    failure_json = _find_latest(stats_csv.parent, "failure_report_*.json")
    analyzer = ResultAnalyzer()
    analysis = analyzer.analyze(stats_csv, history_csv, failure_json, test_config)

    # 将 name_url_map 回填到 analysis 各列表
    if analysis and name_url_map:
        for item in analysis.top_slow:
            item.setdefault("url", name_url_map.get(item["name"], ""))
        for item in analysis.top_failure:
            if not item.get("url"):
                item["url"] = name_url_map.get(item["name"], "")
        for item in analysis.top_longtail:
            item.setdefault("url", name_url_map.get(item["name"], ""))

    # ── 页面性能分析 ─────────────────────────────────────────
    page_perf: Optional[PagePerfResult] = None
    har_details: Optional[dict] = None
    if har_path and har_path.exists():
        analyzer = PagePerfAnalyzer()
        page_perf = analyzer.analyze(har_path)
        if page_perf:
            logger.info(f"  页面性能: {page_perf.entry_count} 个请求已分析")

        # HAR 详细分析
        har_details = analyzer.analyze_har_details(har_path)
        if har_details:
            logger.info(
                f"  HAR 详细分析: {har_details['unique_apis']} 个唯一接口，共 {har_details['total_requests']} 次调用"
            )

    # ── 服务监控数据 ─────────────────────────────────────────
    monitor_metrics = None
    skywalking_metrics = None
    test_run_timing = None
    if current_run_id:
        try:
            from db import DBManager

            db = DBManager()

            # 获取测试运行时间信息
            with db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT run_time, duration
                    FROM test_runs
                    WHERE run_id = %s
                """,
                    (current_run_id,),
                )
                result = cursor.fetchone()
                if result:
                    from datetime import timedelta

                    run_time = result["run_time"]
                    duration = result["duration"]
                    end_time = run_time + timedelta(seconds=duration)
                    test_run_timing = {
                        "start_time": run_time.strftime("%Y-%m-%d %H:%M:%S"),
                        "end_time": end_time.strftime("%Y-%m-%d %H:%M:%S"),
                        "duration": duration,
                    }
                    logger.info(
                        f"  测试时间: {test_run_timing['start_time']} ~ {test_run_timing['end_time']}"
                    )

            # 获取 Grafana 监控数据
            monitor_metrics = db.get_service_monitor_metrics(current_run_id)
            if monitor_metrics:
                logger.info(f"  Grafana 监控: 获取到 {len(monitor_metrics)} 条监控数据")

            # 获取 SkyWalking 监控数据
            skywalking_data = db.get_skywalking_metrics(current_run_id)
            if skywalking_data:
                skywalking_metrics = skywalking_data.get_data()
                logger.info(f"  SkyWalking 监控: 获取到数据")
        except Exception as e:
            logger.warning(f"查询监控数据失败: {e}")

    # ── 自动问题检测 ─────────────────────────────────────────
    enhanced_issues = []
    if analysis:
        try:
            from analyzer.issue_detector import IssueDetector

            detector = IssueDetector()
            enhanced_issues = detector.detect_all(
                analysis_result=analysis,
                monitor_metrics=monitor_metrics,
                comparison_result=comparison_result,
            )
            if enhanced_issues:
                logger.info(f"  问题检测: 发现 {len(enhanced_issues)} 个问题")
                # 替换原有的 issues 列表
                analysis.issues = enhanced_issues
        except Exception as e:
            logger.warning(f"自动问题检测失败: {e}")

    # ── 智能分析 ─────────────────────────────────────────────
    intelligent_report = None
    if current_run_id and analysis:
        try:
            logger.info("  开始智能分析...")
            analyzer = IntelligentAnalyzer()

            # 准备分析数据
            analysis_data = _prepare_analysis_data(df_stats)

            # 准备监控数据
            monitor_data = {
                "trace_data": skywalking_metrics or {},
                "service_metrics": monitor_metrics or [],
            }

            # 准备性能分析结果（用于统一评分）
            performance_analysis = _analysis_to_dict(analysis) if analysis else None

            # 执行智能分析
            intelligent_report = analyzer.analyze(
                current_run_id, analysis_data, monitor_data, performance_analysis
            )
            if intelligent_report:
                logger.info(
                    f"  智能分析完成: 健康度评分 {intelligent_report['health_score']}, "
                    f"发现 {len(intelligent_report['bottlenecks'])} 个瓶颈"
                )
        except Exception as e:
            logger.warning(f"智能分析失败: {e}", exc_info=True)

    # ── 渲染 HTML ────────────────────────────────────────────
    if output_path is None:
        # 使用传入的 run_id 保持文件名一致性
        ts = current_run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = stats_csv.parent / f"beauty_report_{ts}.html"

    try:
        stats_json = df_stats.to_json(orient="records", force_ascii=False)
        history_json = df_history.to_json(orient="records", force_ascii=False)
        analysis_json = (
            json.dumps(_analysis_to_dict(analysis), ensure_ascii=False, cls=DecimalEncoder)
            if analysis
            else "null"
        )
        page_json = (
            json.dumps(_page_perf_to_dict(page_perf), ensure_ascii=False, cls=DecimalEncoder)
            if page_perf
            else "null"
        )
        har_details_json = (
            json.dumps(har_details, ensure_ascii=False, cls=DecimalEncoder)
            if har_details
            else "null"
        )
        comparison_json = (
            json.dumps(
                _comparison_to_dict(comparison_result), ensure_ascii=False, cls=DecimalEncoder
            )
            if comparison_result
            else "null"
        )
        trend_json = (
            json.dumps(_trend_to_dict(trend_data), ensure_ascii=False, cls=DecimalEncoder)
            if trend_data
            else "null"
        )
        monitor_json = (
            json.dumps(_monitor_to_dict(monitor_metrics), ensure_ascii=False, cls=DecimalEncoder)
            if monitor_metrics
            else "null"
        )
        skywalking_json = (
            json.dumps(skywalking_metrics, ensure_ascii=False, cls=DecimalEncoder)
            if skywalking_metrics
            else "null"
        )
        test_timing_json = (
            json.dumps(test_run_timing, ensure_ascii=False, cls=DecimalEncoder)
            if test_run_timing
            else "null"
        )
        intelligent_json = (
            json.dumps(
                _intelligent_to_dict(intelligent_report), ensure_ascii=False, cls=DecimalEncoder
            )
            if intelligent_report
            else "null"
        )
        name_url_json = json.dumps(name_url_map, ensure_ascii=False, cls=DecimalEncoder)
        inventory_json = json.dumps(api_inventory, ensure_ascii=False, cls=DecimalEncoder)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cfg_str = json.dumps(test_config or {}, ensure_ascii=False, cls=DecimalEncoder)

        html = (
            _HTML_TEMPLATE.replace("__NOW__", now_str)
            .replace("__STATS_JSON__", stats_json)
            .replace("__HISTORY_JSON__", history_json)
            .replace("__ANALYSIS_JSON__", analysis_json)
            .replace("__PAGE_JSON__", page_json)
            .replace("__HAR_DETAILS_JSON__", har_details_json)
            .replace("__COMPARISON_JSON__", comparison_json)
            .replace("__TREND_JSON__", trend_json)
            .replace("__MONITOR_JSON__", monitor_json)
            .replace("__SKYWALKING_JSON__", skywalking_json)
            .replace("__TEST_TIMING__", test_timing_json)
            .replace("__INTELLIGENT_JSON__", intelligent_json)
            .replace("__NAME_URL_MAP__", name_url_json)
            .replace("__API_INVENTORY__", inventory_json)
            .replace("__TEST_CONFIG__", cfg_str)
        )

        output_path.write_text(html, encoding="utf-8")
        logger.info(f"✨ 美化报告已生成: {output_path}")
        return output_path
    except Exception as e:
        logger.warning(f"生成报告失败: {e}", exc_info=True)
        return None


def _find_latest(directory: Path, pattern: str) -> Optional[Path]:
    files = sorted(directory.glob(pattern), key=lambda f: f.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _analysis_to_dict(a: Optional[AnalysisResult]) -> Optional[dict]:
    if a is None:
        return None
    return {
        "grade": a.grade,
        "grade_label": a.grade_label,
        "grade_color": a.grade_color,
        "total_requests": a.total_requests,
        "total_failures": a.total_failures,
        "success_rate": round(a.success_rate, 2),
        "avg_rt_ms": round(a.avg_rt_ms, 1),
        "p90_ms": round(a.p90_ms, 1),
        "p99_ms": round(a.p99_ms, 1),
        "peak_qps": round(a.peak_qps, 1),
        "issues": a.issues,
        "top_slow": a.top_slow,
        "top_failure": a.top_failure,
        "top_longtail": a.top_longtail,
        "suggestions": a.suggestions,
        "trend_rt_rising": a.trend_rt_rising,
        "trend_qps_plateau": a.trend_qps_plateau,
        "trend_warmup_secs": a.trend_warmup_secs,
        "failure_by_status": a.failure_by_status,
        "failure_by_api": a.failure_by_api,
        "failure_peak_phase": a.failure_peak_phase,
        "failure_url_map": a.failure_url_map,
        "custom_total_requests": a.custom_total_requests,
        "custom_status_200": a.custom_status_200,
        "custom_biz_error": a.custom_biz_error,
        "custom_biz_error_text": a.custom_biz_error_text,
        "custom_by_api": a.custom_by_api,
    }


def _page_perf_to_dict(p: Optional[PagePerfResult]) -> Optional[dict]:
    if p is None:
        return None
    return {
        "har_file": p.har_file,
        "entry_count": p.entry_count,
        "error_count": p.error_count,
        "total_size_kb": round(p.total_size_kb, 1),
        "avg_dns_ms": round(p.avg_dns_ms, 1),
        "avg_tcp_ms": round(p.avg_tcp_ms, 1),
        "avg_ssl_ms": round(p.avg_ssl_ms, 1),
        "avg_ttfb_ms": round(p.avg_ttfb_ms, 1),
        "avg_download_ms": round(p.avg_download_ms, 1),
        "avg_total_ms": round(p.avg_total_ms, 1),
        "by_type": p.by_type,
        "by_domain": p.by_domain,
        "status_dist": p.status_dist,
        "timing_phases": p.timing_phases,
        "top_slow": p.top_slow,
        "top_large": p.top_large,
        "error_requests": p.error_requests,
        "issues": p.issues,
        "suggestions": p.suggestions,
    }


def _comparison_to_dict(c) -> Optional[dict]:
    """将对比结果转换为字典"""
    if c is None:
        return None

    def api_comp_to_dict(api):
        return {
            "api_name": api.api_name,
            "api_url": api.api_url,
            "status": api.status,
            "baseline_median_rt": api.baseline_median_rt,
            "current_median_rt": api.current_median_rt,
            "median_rt_change_pct": api.median_rt_change_pct,
            "baseline_p95_rt": api.baseline_p95_rt,
            "current_p95_rt": api.current_p95_rt,
            "p95_rt_change_pct": api.p95_rt_change_pct,
            "baseline_rps": api.baseline_rps,
            "current_rps": api.current_rps,
            "rps_change_pct": api.rps_change_pct,
            "baseline_failure_rate": api.baseline_failure_rate,
            "current_failure_rate": api.current_failure_rate,
        }

    return {
        "baseline_run_id": c.baseline_run.run_id,
        "baseline_version": c.baseline_run.version_tag or "无",
        "baseline_time": c.baseline_run.run_time.strftime("%Y-%m-%d %H:%M:%S"),
        "current_run_id": c.current_run.run_id,
        "current_version": c.current_run.version_tag or "无",
        "current_time": c.current_run.run_time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_apis_baseline": c.total_apis_baseline,
        "total_apis_current": c.total_apis_current,
        "overall_median_rt_change_pct": c.overall_median_rt_change_pct,
        "overall_p95_rt_change_pct": c.overall_p95_rt_change_pct,
        "overall_rps_change_pct": c.overall_rps_change_pct,
        "new_apis": [api_comp_to_dict(api) for api in c.new_apis],
        "removed_apis": [api_comp_to_dict(api) for api in c.removed_apis],
        "improved_apis": [api_comp_to_dict(api) for api in c.improved_apis[:20]],  # 最多20个
        "degraded_apis": [api_comp_to_dict(api) for api in c.degraded_apis[:20]],
        "improved_count": len(c.improved_apis),
        "degraded_count": len(c.degraded_apis),
        "new_count": len(c.new_apis),
        "removed_count": len(c.removed_apis),
        "unchanged_count": len(c.unchanged_apis),
    }


def _trend_to_dict(trend_data: Optional[List]) -> Optional[dict]:
    """将趋势数据转换为字典"""
    if not trend_data:
        return None

    return {
        "labels": [item["run_time"].strftime("%m-%d %H:%M") for item in trend_data],
        "run_ids": [item["run_id"] for item in trend_data],
        "versions": [item.get("version_tag") or "无" for item in trend_data],
        "avg_median_rt": [round(float(item["avg_median_rt"] or 0), 2) for item in trend_data],
        "avg_p95_rt": [round(float(item["avg_p95_rt"] or 0), 2) for item in trend_data],
        "avg_p99_rt": [round(float(item["avg_p99_rt"] or 0), 2) for item in trend_data],
        "total_rps": [round(float(item["total_rps"] or 0), 2) for item in trend_data],
        "total_requests": [int(item["total_requests"] or 0) for item in trend_data],
        "total_failures": [int(item["total_failures"] or 0) for item in trend_data],
        "api_count": [int(item["api_count"] or 0) for item in trend_data],
        "users": [int(item["users"] or 0) for item in trend_data],
    }


def _monitor_to_dict(monitor_metrics: Optional[List]) -> Optional[dict]:
    """将服务监控数据转换为字典"""
    if not monitor_metrics:
        return None

    # 按服务分组
    services_dict = {}
    for metric in monitor_metrics:
        service_name = metric.service_name
        if service_name not in services_dict:
            services_dict[service_name] = {
                "name": service_name,
                "namespace": metric.namespace,
                "metrics": {},
                "metric_count": 0,
            }

        # 解析JSON数据
        try:
            timestamps = json.loads(metric.timestamps)
            values = json.loads(metric.values)

            services_dict[service_name]["metrics"][metric.metric_name] = {
                "timestamps": timestamps,
                "values": values,
                "unit": metric.unit,
                "avg": round(float(metric.avg_value), 2) if metric.avg_value else 0,
                "max": round(float(metric.max_value), 2) if metric.max_value else 0,
                "min": round(float(metric.min_value), 2) if metric.min_value else 0,
            }
            services_dict[service_name]["metric_count"] += 1
        except Exception as e:
            logger.warning(f"解析监控数据失败: {e}")

    return {"services": list(services_dict.values())}


def _intelligent_to_dict(report: Optional[dict]) -> Optional[dict]:
    """将智能分析报告转换为字典"""
    if not report:
        return None

    return {
        "health_score": report.get("health_score", 0),
        "bottlenecks": report.get("bottlenecks", []),
        "suggestions": report.get("suggestions", []),
        "summary": report.get("summary", {}),
        "baseline_comparison": report.get("baseline_comparison"),
    }


def _prepare_analysis_data(df_stats) -> dict:
    """从 Locust stats 准备智能分析所需的数据"""
    api_metrics = []

    for _, row in df_stats.iterrows():
        # 跳过聚合行
        name = str(row.get("Name") or row.get("Type") or "").strip()
        if name == "Aggregated" or not name:
            continue

        # 提取指标
        def get_value(col_name, default=0):
            val = row.get(col_name, default)
            try:
                return float(val) if val else default
            except (ValueError, TypeError):
                return default

        api_metrics.append(
            {
                "api_name": name,
                "request_count": int(get_value("Request Count", 0)),
                "failure_count": int(get_value("Failure Count", 0)),
                "average_response_time": get_value("Average Response Time", 0),
                "median_response_time": get_value("Median Response Time", 0),
                "p90_response_time": get_value("90%", 0),
                "p95_response_time": get_value("95%", 0),
                "p99_response_time": get_value("99%", 0),
                "max_response_time": get_value("Max Response Time", 0),
                "rps": get_value("Requests/s", 0),
            }
        )

    return {"api_metrics": api_metrics}


# ─────────────────────────────────────────────────────────────
#  HTML 模板（三 Tab）
# ─────────────────────────────────────────────────────────────
_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>性能测试报告</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://cdn.jsdelivr.net/npm/font-awesome@4.7.0/css/font-awesome.min.css" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.8/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.0.1/dist/chartjs-plugin-annotation.min.js"></script>
<script>
// Register Chart.js components (required for Chart.js 4.x)
if (typeof Chart !== 'undefined') {
  Chart.register(
    Chart.LineController,
    Chart.LineElement,
    Chart.PointElement,
    Chart.LinearScale,
    Chart.CategoryScale,
    Chart.Title,
    Chart.Tooltip,
    Chart.Legend,
    Chart.Filler
  );
  console.log('[Chart.js] Components registered successfully');
}
</script>
<style>
  body{font-family:'Segoe UI',system-ui,sans-serif}
  .tab-btn{transition:all .2s}
  .tab-btn.active{background:#1d4ed8;color:#fff;border-color:#1d4ed8}
  .tab-pane{display:none}.tab-pane.active{display:block}
  .stat-card{transition:transform .15s,box-shadow .15s}
  .stat-card:hover{transform:translateY(-2px);box-shadow:0 6px 20px rgba(0,0,0,.1)}
  th{position:sticky;top:0;background:#f9fafb;z-index:1}
  .badge-ok{background:#dcfce7;color:#16a34a}
  .badge-warn{background:#fef9c3;color:#b45309}
  .badge-fail{background:#fee2e2;color:#dc2626}
  .issue-danger{border-left:3px solid #dc2626;background:#fff5f5}
  .issue-warn{border-left:3px solid #d97706;background:#fffbeb}
  .grade-good{color:#16a34a}.grade-warn{color:#d97706}.grade-danger{color:#dc2626}
  tr:hover td{background:#f8faff}
  .progress-bar{height:6px;border-radius:3px;background:#e5e7eb;overflow:hidden}
  .progress-fill{height:100%;border-radius:3px;transition:width .6s}
</style>
</head>
<body class="bg-gray-50 min-h-screen">
<div class="max-w-7xl mx-auto py-6 px-4">

  <!-- 标题 -->
  <div class="text-center mb-6">
    <h1 class="text-3xl font-bold text-blue-700"><i class="fa fa-bar-chart mr-2"></i>性能测试报告</h1>
    <p class="text-gray-400 mt-1 text-sm">生成时间：__NOW__</p>
  </div>

  <!-- Tab 导航 -->
  <div class="flex gap-2 mb-6 border-b border-gray-200 pb-0">
    <button class="tab-btn active px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium" onclick="switchTab('perf')">
      <i class="fa fa-tachometer mr-1"></i>压测总览
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('analysis')">
      <i class="fa fa-search mr-1"></i>性能分析
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('intelligent')" id="intelligent-tab-btn" style="display:none">
      <i class="fa fa-magic mr-1"></i>智能分析
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('inventory')">
      <i class="fa fa-list-alt mr-1"></i>接口清单
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('page')">
      <i class="fa fa-globe mr-1"></i>页面性能
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('har')" id="har-tab-btn" style="display:none">
      <i class="fa fa-file-code-o mr-1"></i>HAR 分析
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('monitor')" id="monitor-tab-btn" style="display:none">
      <i class="fa fa-server mr-1"></i>服务监控
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('comparison')" id="comparison-tab-btn" style="display:none">
      <i class="fa fa-exchange mr-1"></i>历史对比
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('trend')" id="trend-tab-btn" style="display:none">
      <i class="fa fa-line-chart mr-1"></i>性能趋势
    </button>
  </div>

  <!-- ════════════ Tab 1：压测总览 ════════════ -->
  <div id="tab-perf" class="tab-pane active">
    <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-4" id="cards"></div>
    <!-- 自定义统计指标（压测运行时收集） -->
    <div id="custom-cards-section" style="display:none" class="mb-6">
      <p class="text-xs text-gray-400 mb-2 ml-1"><i class="fa fa-flask mr-1"></i>自定义统计指标</p>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4" id="custom-cards"></div>
    </div>
    <div class="grid grid-cols-1 md:grid-cols-2 gap-5 mb-5">
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-clock-o mr-1 text-blue-500"></i>响应时间趋势 (ms)</h3>
        <canvas id="rtChart" height="160"></canvas>
      </div>
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-line-chart mr-1 text-green-500"></i>QPS 趋势</h3>
        <canvas id="qpsChart" height="160"></canvas>
      </div>
    </div>
    <div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <h3 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-users mr-1 text-purple-500"></i>并发用户数趋势</h3>
      <canvas id="userChart" height="70"></canvas>
    </div>
    <div class="bg-white p-6 rounded-xl shadow-sm">
      <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-table mr-1 text-orange-500"></i>接口性能明细</h3>
      <div class="overflow-x-auto" style="max-height:440px">
        <table class="w-full text-xs border-collapse">
          <thead><tr class="text-gray-500 uppercase tracking-wide border-b text-xs">
            <th class="p-3 text-left min-w-48">接口名称</th>
            <th class="p-3 text-right">请求数</th><th class="p-3 text-right">失败数</th>
            <th class="p-3 text-right">失败率</th><th class="p-3 text-right">平均(ms)</th>
            <th class="p-3 text-right">P50</th><th class="p-3 text-right">P90</th>
            <th class="p-3 text-right">P95</th><th class="p-3 text-right">P99</th>
            <th class="p-3 text-right">最大(ms)</th><th class="p-3 text-right">QPS</th>
          </tr></thead>
          <tbody id="apiBody" class="divide-y divide-gray-50"></tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- ════════════ Tab 2：性能分析 ════════════ -->
  <div id="tab-analysis" class="tab-pane">
    <div id="analysisContent" class="text-gray-400 text-center py-20">暂无分析数据</div>
  </div>

  <!-- ════════════ Tab 3：智能分析 ════════════ -->
  <div id="tab-intelligent" class="tab-pane">
    <div id="intelligentContent" class="text-gray-400 text-center py-20">暂无智能分析数据</div>
  </div>

  <!-- ════════════ Tab 4：接口清单 ════════════ -->
  <div id="tab-inventory" class="tab-pane">
    <div class="bg-white p-6 rounded-xl shadow-sm">
      <div class="flex items-center justify-between mb-4">
        <h3 class="font-semibold text-gray-700 text-sm"><i class="fa fa-list-alt mr-1 text-blue-500"></i>接口清单
          <span id="inventory-count" class="ml-2 text-xs text-gray-400"></span>
        </h3>
      </div>
      <div class="overflow-x-auto" style="max-height:600px">
        <table class="w-full text-xs border-collapse">
          <thead><tr class="text-gray-500 uppercase tracking-wide border-b text-xs">
            <th class="p-3 text-left">#</th>
            <th class="p-3 text-left min-w-32">接口名称</th>
            <th class="p-3 text-left">接口路径</th>
            <th class="p-3 text-center">方法</th>
            <th class="p-3 text-center">HAR状态码</th>
          </tr></thead>
          <tbody id="inventoryBody" class="divide-y divide-gray-50"></tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- ════════════ Tab 4：页面性能 ════════════ -->
  <div id="tab-page" class="tab-pane">
    <div id="pageContent" class="text-gray-400 text-center py-20">暂无页面性能数据（需提供 HAR 文件）</div>
  </div>

  <!-- ════════════ Tab 5：HAR 分析 ════════════ -->
  <div id="tab-har" class="tab-pane">
    <div id="harContent" class="text-gray-400 text-center py-20">暂无 HAR 详细分析数据（需提供 HAR 文件）</div>
  </div>

  <!-- ════════════ Tab 6：服务监控 ════════════ -->
  <div id="tab-monitor" class="tab-pane">
    <div id="monitorContent" class="text-gray-400 text-center py-20">暂无服务监控数据（需启用 Grafana 监控）</div>
  </div>

  <!-- ════════════ Tab 7：历史对比 ════════════ -->
  <div id="tab-comparison" class="tab-pane">
    <div id="comparisonContent" class="text-gray-400 text-center py-20">暂无历史对比数据（需要至少2次测试记录）</div>
  </div>

  <!-- ════════════ Tab 8：性能趋势 ════════════ -->
  <div id="tab-trend" class="tab-pane">
    <div id="trendContent" class="text-gray-400 text-center py-20">暂无趋势数据（需要至少2次测试记录）</div>
  </div>

  <p class="text-center text-gray-300 text-xs mt-6">由 flowperf 自动生成</p>
</div>

<script>
// ── 数据注入 ────────────────────────────────────────────────
const stats    = __STATS_JSON__;
const history  = __HISTORY_JSON__;
const analysis = __ANALYSIS_JSON__;
const pagePef  = __PAGE_JSON__;
const harDetails = __HAR_DETAILS_JSON__;
const comparison = __COMPARISON_JSON__;
const trendData = __TREND_JSON__;
const monitorData = __MONITOR_JSON__;
const skywalkingData = __SKYWALKING_JSON__;
const testTiming = __TEST_TIMING__;
const intelligentData = __INTELLIGENT_JSON__;
const testCfg  = __TEST_CONFIG__;
const nameUrlMap = __NAME_URL_MAP__;
const apiInventory = __API_INVENTORY__;

// ── Tab 切换 ─────────────────────────────────────────────────
function switchTab(name) {
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => {
    b.classList.remove('active');
    b.classList.add('bg-white','text-gray-600');
  });
  document.getElementById('tab-' + name).classList.add('active');
  const btns = document.querySelectorAll('.tab-btn');
  const idx = ['perf','analysis','intelligent','inventory','page','har','monitor','comparison','trend'].indexOf(name);
  if (idx >= 0) {
    btns[idx].classList.add('active');
    btns[idx].classList.remove('bg-white','text-gray-600');
  }
}

// ── 工具 ─────────────────────────────────────────────────────
const fmt    = v => { const n=parseFloat(v); return isNaN(n)?'-':Math.round(n).toLocaleString(); };
const fv     = (v,d='-') => (v===undefined||v===null||String(v).trim()==='')?d:v;
const col    = (row,...keys) => { for(const k of keys){const v=row[k]; if(v!==undefined&&v!==null&&String(v).trim()!=='') return v;} return null; };
const badge  = r => parseFloat(r)===0?'badge-ok':parseFloat(r)<5?'badge-warn':'badge-fail';
const mkLine = (id,data,color,fill=false,labels) => {
  const el=document.getElementById(id); if(!el) return;
  new Chart(el,{type:'line',data:{labels,datasets:[{data,borderColor:color,
    backgroundColor:fill?color+'22':'transparent',fill,tension:.3,pointRadius:0,borderWidth:2}]},
    options:{responsive:true,animation:false,plugins:{legend:{display:false}},
      scales:{x:{ticks:{maxTicksLimit:10,font:{size:10}},grid:{display:false}},
              y:{ticks:{font:{size:10}},grid:{color:'#f3f4f6'}}}}});
};

// ════════════ Tab 1 渲染 ════════════
const aggRow  = stats.find(r=>String(col(r,'Name','Type')||'').trim()==='Aggregated')||{};
const apiRows = stats.filter(r=>String(col(r,'Name','Type')||'').trim()!=='Aggregated');
const totalReq  = parseInt(col(aggRow,'Request Count','Requests')||0);
const totalFail = parseInt(col(aggRow,'Failure Count','Failures')||0);
const avgRt     = parseFloat(col(aggRow,'Average Response Time')||0);
const p99Val    = parseFloat(col(aggRow,'99%','99% Response Time')||0);
const peakQps   = history.length?Math.max(...history.map(h=>parseFloat(col(h,'Requests/s','Current RPS')||0))):0;
const sucPct    = totalReq?((totalReq-totalFail)/totalReq*100).toFixed(2):'100.00';

// 卡片
[
  {label:'总请求数',val:totalReq.toLocaleString(),icon:'fa-send',border:'border-blue-500'},
  {label:'成功率',val:sucPct+'%',icon:'fa-check-circle',border:'border-green-500',
   color:parseFloat(sucPct)>=99?'text-green-600':parseFloat(sucPct)>=95?'text-yellow-600':'text-red-600'},
  {label:'平均响应(ms)',val:Math.round(avgRt)+' ms',icon:'fa-clock-o',border:'border-orange-500'},
  {label:'峰值 QPS',val:Math.round(peakQps),icon:'fa-bolt',border:'border-purple-500'},
  {label:'P99(ms)',val:Math.round(p99Val)+' ms',icon:'fa-signal',border:'border-red-400'},
  {label:'失败请求',val:totalFail.toLocaleString(),icon:'fa-warning',border:'border-gray-400',
   color:totalFail>0?'text-red-500 font-bold':'text-green-600'},
].forEach(c=>{
  document.getElementById('cards').innerHTML+=`
    <div class="stat-card bg-white p-5 rounded-xl shadow-sm border-l-4 ${c.border}">
      <p class="text-xs text-gray-400 mb-1"><i class="fa ${c.icon} mr-1"></i>${c.label}</p>
      <p class="text-xl font-bold ${c.color||'text-gray-800'}">${c.val}</p>
    </div>`;
});

// 自定义统计卡片（来自压测运行时收集）
if (analysis && analysis.custom_total_requests > 0) {
  const bizErrColor = analysis.custom_biz_error > 0 ? 'text-red-500 font-bold' : 'text-green-600';
  const s200Pct = analysis.custom_total_requests > 0
    ? (analysis.custom_status_200 / analysis.custom_total_requests * 100).toFixed(1) : '0.0';
  [
    {label:'接口总请求数',val:analysis.custom_total_requests.toLocaleString(),icon:'fa-list',border:'border-blue-400'},
    {label:'状态码 200',val:analysis.custom_status_200.toLocaleString()+' ('+s200Pct+'%)',icon:'fa-check',border:'border-green-400'},
    {label:'业务错误数',val:analysis.custom_biz_error.toLocaleString(),icon:'fa-exclamation-triangle',border:'border-red-400',color:bizErrColor,
     title:analysis.custom_biz_error_text||''},
  ].forEach(c=>{
    document.getElementById('custom-cards').innerHTML+=`
      <div class="stat-card bg-white p-5 rounded-xl shadow-sm border-l-4 ${c.border}" ${c.title?'title="'+c.title+'"':''}>
        <p class="text-xs text-gray-400 mb-1"><i class="fa ${c.icon} mr-1"></i>${c.label}</p>
        <p class="text-xl font-bold ${c.color||'text-gray-800'}">${c.val}</p>
        ${c.title?'<p class="text-xs text-gray-300 mt-1 truncate">'+c.title+'</p>':''}
      </div>`;
  });
  document.getElementById('custom-cards-section').style.display = '';
}

// 接口表格
apiRows.forEach(item=>{
  const req=parseInt(col(item,'Request Count','Requests')||0);
  const fail=parseInt(col(item,'Failure Count','Failures')||0);
  const rate=req?(fail/req*100).toFixed(1):'0.0';
  document.getElementById('apiBody').innerHTML+=`<tr>
    <td class="p-3 font-medium text-gray-800 max-w-xs truncate" title="${fv(col(item,'Name'))}">${fv(col(item,'Name'))}</td>
    <td class="p-3 text-right">${req.toLocaleString()}</td>
    <td class="p-3 text-right ${fail>0?'text-red-500 font-semibold':''}">${fail}</td>
    <td class="p-3 text-right"><span class="px-2 py-0.5 rounded-full text-xs font-medium ${badge(rate)}">${rate}%</span></td>
    <td class="p-3 text-right">${fmt(col(item,'Average Response Time'))}</td>
    <td class="p-3 text-right">${fmt(col(item,'Median Response Time','50%'))}</td>
    <td class="p-3 text-right">${fmt(col(item,'90%','90% Response Time'))}</td>
    <td class="p-3 text-right">${fmt(col(item,'95%','95% Response Time'))}</td>
    <td class="p-3 text-right">${fmt(col(item,'99%','99% Response Time'))}</td>
    <td class="p-3 text-right">${fmt(col(item,'Max Response Time'))}</td>
    <td class="p-3 text-right font-medium text-blue-600">${parseFloat(col(item,'Requests/s','Current RPS')||0).toFixed(1)}</td>
  </tr>`;
});

// 图表
const times = history.map(h=>{const d=new Date((parseFloat(col(h,'Timestamp')||0))*1000);return d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit'});});
mkLine('rtChart',  history.map(h=>parseFloat(col(h,'Total Average Response Time','Average Response Time')||0)),'#3b82f6',false,times);
mkLine('qpsChart', history.map(h=>parseFloat(col(h,'Requests/s','Current RPS')||0)),'#10b981',true,times);
mkLine('userChart',history.map(h=>parseInt(col(h,'User Count','Users')||0)),'#8b5cf6',true,times);


// ════════════ Tab 2：性能分析 ════════════
if (analysis) {
  const gradeIcon = analysis.grade==='good'?'fa-check-circle':analysis.grade==='warn'?'fa-exclamation-triangle':'fa-times-circle';
  let html = `
  <div class="grid grid-cols-1 md:grid-cols-3 gap-5 mb-6">
    <!-- 综合评级 -->
    <div class="bg-white p-6 rounded-xl shadow-sm flex flex-col items-center justify-center">
      <i class="fa ${gradeIcon} text-5xl mb-3" style="color:${analysis.grade_color}"></i>
      <p class="text-2xl font-bold" style="color:${analysis.grade_color}">${analysis.grade_label}</p>
      <p class="text-gray-400 text-sm mt-1">综合评级</p>
    </div>
    <!-- 核心指标 -->
    <div class="bg-white p-5 rounded-xl shadow-sm md:col-span-2">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm">核心指标</h4>
      <div class="grid grid-cols-2 gap-3 text-sm">
        <div><span class="text-gray-400">成功率</span><span class="ml-2 font-bold ${analysis.success_rate>=99?'text-green-600':analysis.success_rate>=95?'text-yellow-600':'text-red-600'}">${analysis.success_rate}%</span></div>
        <div><span class="text-gray-400">总请求</span><span class="ml-2 font-bold">${analysis.total_requests.toLocaleString()}</span></div>
        <div><span class="text-gray-400">平均响应</span><span class="ml-2 font-bold">${Math.round(analysis.avg_rt_ms)} ms</span></div>
        <div><span class="text-gray-400">失败请求</span><span class="ml-2 font-bold ${analysis.total_failures>0?'text-red-500':''}">${analysis.total_failures}</span></div>
        <div><span class="text-gray-400">P90</span><span class="ml-2 font-bold">${Math.round(analysis.p90_ms)} ms</span></div>
        <div><span class="text-gray-400">P99</span><span class="ml-2 font-bold ${analysis.p99_ms>2000?'text-red-500':''}">${Math.round(analysis.p99_ms)} ms</span></div>
        <div><span class="text-gray-400">峰值 QPS</span><span class="ml-2 font-bold">${analysis.peak_qps.toFixed(1)}</span></div>
      </div>
    </div>
  </div>`;

  // 问题列表（增强版：分类展示 + 优化建议）
  if (analysis.issues.length) {
    // 按严重程度和分类分组
    const dangerIssues = analysis.issues.filter(i => i.level === 'danger');
    const warnIssues = analysis.issues.filter(i => i.level === 'warn');

    // 按分类分组
    const categoryLabels = {
      'performance': '性能问题',
      'reliability': '可靠性问题',
      'resource': '资源问题',
      'degradation': '性能退化'
    };
    const categoryIcons = {
      'performance': 'fa-tachometer',
      'reliability': 'fa-shield',
      'resource': 'fa-server',
      'degradation': 'fa-line-chart'
    };

    html += `<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <h4 class="font-semibold text-gray-700 mb-4 text-sm">
        <i class="fa fa-exclamation-circle mr-1 text-red-500"></i>
        自动问题清单（${analysis.issues.length} 项）
        ${dangerIssues.length > 0 ? `<span class="ml-2 px-2 py-0.5 bg-red-100 text-red-600 text-xs rounded">严重 ${dangerIssues.length}</span>` : ''}
        ${warnIssues.length > 0 ? `<span class="ml-2 px-2 py-0.5 bg-yellow-100 text-yellow-600 text-xs rounded">警告 ${warnIssues.length}</span>` : ''}
      </h4>
      <div class="space-y-2">`;

    analysis.issues.forEach((iss, idx) => {
      const apis = iss.apis && iss.apis.length ? iss.apis : [];
      const apisHtml = apis.map(name => {
        const url = nameUrlMap[name] || '';
        return `<div class="mt-1 text-xs text-gray-500 truncate" title="${url}">
          <i class="fa fa-angle-right mr-1"></i><span class="font-medium">${name}</span>${url ? ' — <span class="text-gray-400">'+url+'</span>' : ''}
        </div>`;
      }).join('');

      const categoryLabel = categoryLabels[iss.category] || iss.category;
      const categoryIcon = categoryIcons[iss.category] || 'fa-info-circle';
      const levelIcon = iss.level === 'danger' ? '🔴' : '🟡';

      html += `<div class="issue-${iss.level} px-4 py-3 rounded text-sm">
        <div class="flex items-start justify-between">
          <div class="flex-1">
            <div class="flex items-center gap-2 mb-1">
              <span>${levelIcon}</span>
              <span class="font-medium">${iss.text}</span>
              <span class="px-2 py-0.5 bg-gray-100 text-gray-600 text-xs rounded">
                <i class="fa ${categoryIcon} mr-1"></i>${categoryLabel}
              </span>
            </div>
            ${apisHtml}
            ${iss.suggestion ? `<div class="mt-2 text-xs text-gray-600 bg-blue-50 px-3 py-2 rounded border-l-2 border-blue-400">
              <i class="fa fa-lightbulb-o mr-1 text-blue-500"></i><strong>建议：</strong>${iss.suggestion}
            </div>` : ''}
          </div>
        </div>
      </div>`;
    });

    html += `</div></div>`;
  } else {
    html += `<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <div class="text-center py-4 text-gray-400">
        <i class="fa fa-check-circle text-4xl mb-2 text-green-400"></i>
        <p class="text-sm">未发现明显问题 ✓</p>
      </div>
    </div>`;
  }

  // 三列：慢接口、高失败、长尾
  const sections = [
    {title:'慢接口 TOP', icon:'fa-clock-o', color:'text-orange-500', data:analysis.top_slow,
     cols:['name','avg_ms','p99_ms','ratio'], headers:['接口','平均(ms)','P99(ms)','倍数']},
    {title:'长尾接口', icon:'fa-random', color:'text-purple-500', data:analysis.top_longtail,
     cols:['name','ratio','avg_ms','p99_ms'], headers:['接口','P99/均值','平均(ms)','P99(ms)']},
  ];
  html += `<div class="grid grid-cols-1 md:grid-cols-3 gap-5 mb-5">`;
  sections.forEach(s=>{
    html+=`<div class="bg-white p-4 rounded-xl shadow-sm">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa ${s.icon} mr-1 ${s.color}"></i>${s.title}</h4>`;
    if(s.data&&s.data.length){
      html+=`<div class="space-y-3">`;
      s.data.forEach((item,i)=>{
        const url = item.url || nameUrlMap[item.name] || '';
        html+=`<div class="text-xs py-1.5 border-b border-gray-50">
          <div class="flex justify-between items-center">
            <span class="text-gray-700 font-medium truncate max-w-40" title="${item.name}">${i+1}. ${item.name}</span>
            <span class="text-gray-500 font-mono ml-2">${item[s.cols[1]]||''}</span>
          </div>
          ${url?`<div class="mt-1 text-gray-400 truncate" title="${url}"><i class="fa fa-link mr-1"></i>${url}</div>`:''}
        </div>`;
      });
      html+=`</div>`;
    } else {
      html+=`<p class="text-gray-300 text-xs text-center py-4">无异常接口 ✓</p>`;
    }
    html+=`</div>`;
  });
  // 高失败接口（单独渲染以展示接口路径）
  html+=`<div class="bg-white p-4 rounded-xl shadow-sm">
    <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-warning mr-1 text-red-500"></i>高失败接口</h4>`;
  if(analysis.top_failure&&analysis.top_failure.length){
    html+=`<div class="space-y-3">`;
    analysis.top_failure.forEach((item,i)=>{
    const url = item.url || nameUrlMap[item.name] || '';
      html+=`<div class="text-xs py-1.5 border-b border-gray-50">
        <div class="flex justify-between items-center">
          <span class="text-gray-700 font-medium truncate max-w-40" title="${item.name}">${i+1}. ${item.name}</span>
          <span class="text-red-500 font-mono font-bold ml-2">${item.failure_rate||''}</span>
        </div>
        <div class="flex justify-between text-gray-400 mt-0.5">
          <span>失败 ${item.failures} / 共 ${item.requests}</span>
        </div>
        ${url?`<div class="mt-1 text-gray-400 truncate" title="${url}"><i class="fa fa-link mr-1"></i>${url}</div>`:''}
      </div>`;
    });
    html+=`</div>`;
  } else {
    html+=`<p class="text-gray-300 text-xs text-center py-4">无异常接口 ✓</p>`;
  }
  html+=`</div>`;
  html+=`</div>`;

  // 趋势判断
  html+=`<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
    <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-line-chart mr-1 text-blue-500"></i>趋势判断</h4>
    <div class="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
      <div class="flex items-center gap-2">
        <span class="${analysis.trend_rt_rising?'text-red-500':'text-green-600'}">${analysis.trend_rt_rising?'⚠️ 响应时间持续上升':'✅ 响应时间平稳'}</span>
      </div>
      <div class="flex items-center gap-2">
        <span class="${analysis.trend_qps_plateau?'text-yellow-600':'text-green-600'}">${analysis.trend_qps_plateau?'📊 QPS 存在平台期':'✅ QPS 线性增长'}</span>
      </div>
      <div class="flex items-center gap-2">
        <span class="${analysis.trend_warmup_secs>3?'text-yellow-600':'text-green-600'}">${analysis.trend_warmup_secs>3?'🔥 预热期约 '+analysis.trend_warmup_secs+'s':'✅ 无明显预热期'}</span>
      </div>
    </div>
  </div>`;

  // 失败原因
  if(Object.keys(analysis.failure_by_status||{}).length){
    html+=`<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-bug mr-1 text-red-500"></i>失败原因分类</h4>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mb-3">`;
    Object.entries(analysis.failure_by_status).forEach(([code,cnt])=>{
      const cls=code.startsWith('5')?'border-red-400 bg-red-50':'border-yellow-400 bg-yellow-50';
      html+=`<div class="border-l-4 ${cls} px-3 py-2 rounded">
        <p class="font-bold">HTTP ${code}</p><p class="text-gray-500">${cnt} 次</p>
      </div>`;
    });
    html+=`</div>`;
    if(analysis.failure_peak_phase)
      html+=`<p class="text-sm text-gray-500">📍 失败集中时段：${analysis.failure_peak_phase}</p>`;
    html+=`</div>`;
  }

  // 优化建议
  html+=`<div class="bg-white p-5 rounded-xl shadow-sm">
    <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-lightbulb-o mr-1 text-yellow-500"></i>优化建议</h4>
    <ol class="space-y-2 text-sm text-gray-700 list-decimal list-inside">`;
  analysis.suggestions.forEach(s=>{ html+=`<li class="py-1">${s}</li>`; });
  html+=`</ol></div>`;

  document.getElementById('analysisContent').innerHTML = html;
}

// ════════════ Tab 3：智能分析 ════════════
if (intelligentData && intelligentData.health_score !== undefined) {
  document.getElementById('intelligent-tab-btn').style.display = 'block';

  const id = intelligentData;
  let html = `
    <!-- 健康度评分 -->
    <div class="bg-gradient-to-br from-blue-50 to-purple-50 p-6 rounded-xl shadow-sm mb-6">
      <div class="flex items-center justify-between">
        <div class="flex-1">
          <h3 class="font-semibold text-gray-700 mb-2 text-sm">
            <i class="fa fa-heartbeat mr-1 text-red-500"></i>系统健康度评分
          </h3>
          <p class="text-xs text-gray-500 mb-3">基于瓶颈检测和性能指标的综合评估</p>
          <div class="text-xs text-gray-600 bg-white bg-opacity-60 p-3 rounded-lg">
            <p class="font-medium mb-1">评分规则：</p>
            <ul class="space-y-0.5 ml-2">
              <li>• 基础分 100，根据问题严重程度扣分</li>
              <li>• 瓶颈检测：critical -20分，high -10分，medium -5分，low -2分</li>
              <li>• 性能分析：危险评级 -30分，警告评级 -15分</li>
              <li>• 具体问题：严重问题 -5分/个，警告问题 -2分/个</li>
            </ul>
          </div>
        </div>
        <div class="text-center">
          <div class="relative inline-flex items-center justify-center w-24 h-24">
            <svg class="transform -rotate-90 w-24 h-24">
              <circle cx="48" cy="48" r="40" stroke="#e5e7eb" stroke-width="8" fill="none" />
              <circle cx="48" cy="48" r="40"
                stroke="${id.health_score >= 80 ? '#10b981' : id.health_score >= 60 ? '#f59e0b' : '#ef4444'}"
                stroke-width="8" fill="none"
                stroke-dasharray="${2 * Math.PI * 40}"
                stroke-dashoffset="${2 * Math.PI * 40 * (1 - id.health_score / 100)}"
                stroke-linecap="round" />
            </svg>
            <div class="absolute inset-0 flex items-center justify-center">
              <span class="text-3xl font-bold ${id.health_score >= 80 ? 'text-green-600' : id.health_score >= 60 ? 'text-orange-600' : 'text-red-600'}">
                ${id.health_score}
              </span>
            </div>
          </div>
          <p class="text-xs text-gray-500 mt-2">
            ${id.health_score >= 80 ? '健康' : id.health_score >= 60 ? '一般' : '需要关注'}
          </p>
        </div>
      </div>
    </div>

    <!-- 摘要信息 -->
    <div class="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-red-500">
        <p class="text-xs text-gray-400 mb-1">严重问题</p>
        <p class="text-2xl font-bold ${id.summary.critical_issues > 0 ? 'text-red-600' : 'text-green-600'}">
          ${id.summary.critical_issues || 0}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-orange-500">
        <p class="text-xs text-gray-400 mb-1">高风险问题</p>
        <p class="text-2xl font-bold ${id.summary.high_issues > 0 ? 'text-orange-600' : 'text-green-600'}">
          ${id.summary.high_issues || 0}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-yellow-500">
        <p class="text-xs text-gray-400 mb-1">中风险问题</p>
        <p class="text-2xl font-bold ${id.summary.medium_issues > 0 ? 'text-yellow-600' : 'text-green-600'}">
          ${id.summary.medium_issues || 0}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-blue-500">
        <p class="text-xs text-gray-400 mb-1">低风险问题</p>
        <p class="text-2xl font-bold text-blue-600">
          ${id.summary.low_issues || 0}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-purple-500">
        <p class="text-xs text-gray-400 mb-1">总瓶颈数</p>
        <p class="text-2xl font-bold text-purple-600">
          ${id.summary.total_bottlenecks || 0}
        </p>
      </div>
    </div>
  `;

  // 瓶颈列表
  if (id.bottlenecks && id.bottlenecks.length > 0) {
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-exclamation-triangle mr-1 text-red-500"></i>
          检测到的性能瓶颈 (${id.bottlenecks.length})
        </h3>
        <div class="space-y-3">
    `;

    const severityConfig = {
      'critical': { icon: '🔴', color: 'border-red-500 bg-red-50', textColor: 'text-red-700', label: '严重' },
      'high': { icon: '🟠', color: 'border-orange-500 bg-orange-50', textColor: 'text-orange-700', label: '高' },
      'medium': { icon: '🟡', color: 'border-yellow-500 bg-yellow-50', textColor: 'text-yellow-700', label: '中' },
      'low': { icon: '🔵', color: 'border-blue-500 bg-blue-50', textColor: 'text-blue-700', label: '低' }
    };

    const typeLabels = {
      'slow_api': '慢接口',
      'high_error_rate': '高错误率',
      'resource_bottleneck': '资源瓶颈',
      'database_slow': '数据库慢查询',
      'service_degradation': '服务降级',
      'memory_leak': '内存泄漏',
      'cpu_high': 'CPU过高',
      'connection_pool': '连接池问题'
    };

    id.bottlenecks.forEach((bottleneck, idx) => {
      const config = severityConfig[bottleneck.severity] || severityConfig['medium'];
      const typeLabel = typeLabels[bottleneck.type] || bottleneck.type;

      html += `
        <div class="border-l-4 ${config.color} p-4 rounded">
          <div class="flex items-start justify-between mb-2">
            <div class="flex items-center gap-2">
              <span class="text-xl">${config.icon}</span>
              <div>
                <span class="font-semibold ${config.textColor}">${typeLabel}</span>
                <span class="ml-2 px-2 py-0.5 bg-white rounded text-xs ${config.textColor}">
                  ${config.label}风险
                </span>
              </div>
            </div>
          </div>

          <div class="ml-7">
            <p class="text-sm text-gray-700 mb-2">
              <strong>目标：</strong>${bottleneck.target}
            </p>

            ${bottleneck.evidence && bottleneck.evidence.length > 0 ? `
              <div class="text-xs text-gray-600 mb-2">
                <strong>证据：</strong>
                <ul class="list-disc list-inside mt-1 space-y-1">
                  ${bottleneck.evidence.map(e => `<li>${e}</li>`).join('')}
                </ul>
              </div>
            ` : ''}

            ${bottleneck.suggestion ? `
              <div class="mt-2 bg-blue-50 border-l-2 border-blue-400 px-3 py-2 rounded text-xs">
                <i class="fa fa-lightbulb-o mr-1 text-blue-600"></i>
                <strong class="text-blue-700">优化建议：</strong>
                <span class="text-gray-700">${bottleneck.suggestion}</span>
              </div>
            ` : ''}

            ${bottleneck.metrics && Object.keys(bottleneck.metrics).length > 0 ? `
              <details class="mt-2">
                <summary class="text-xs text-gray-500 cursor-pointer hover:text-gray-700">
                  查看详细指标
                </summary>
                <div class="mt-2 bg-gray-50 p-2 rounded text-xs font-mono">
                  ${Object.entries(bottleneck.metrics).map(([k, v]) =>
                    `<div class="flex justify-between py-1 border-b border-gray-200">
                      <span class="text-gray-600">${k}:</span>
                      <span class="text-gray-800 font-semibold">${typeof v === 'number' ? v.toFixed(2) : v}</span>
                    </div>`
                  ).join('')}
                </div>
              </details>
            ` : ''}
          </div>
        </div>
      `;
    });

    html += `</div></div>`;
  } else {
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <div class="text-center py-8">
          <i class="fa fa-check-circle text-6xl text-green-400 mb-3"></i>
          <p class="text-lg font-semibold text-gray-700">未检测到性能瓶颈</p>
          <p class="text-sm text-gray-500 mt-2">系统运行良好</p>
        </div>
      </div>
    `;
  }

  // 优化建议
  if (id.suggestions && id.suggestions.length > 0) {
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-lightbulb-o mr-1 text-yellow-500"></i>
          智能优化建议 (${id.suggestions.length})
        </h3>
        <div class="space-y-3">
    `;

    id.suggestions.forEach((sugg, idx) => {
      const severityConfig = {
        'critical': { color: 'bg-red-50 border-red-200', icon: 'fa-exclamation-circle text-red-500' },
        'high': { color: 'bg-orange-50 border-orange-200', icon: 'fa-warning text-orange-500' },
        'medium': { color: 'bg-yellow-50 border-yellow-200', icon: 'fa-info-circle text-yellow-500' },
        'low': { color: 'bg-blue-50 border-blue-200', icon: 'fa-info text-blue-500' }
      };
      const config = severityConfig[sugg.severity] || severityConfig['medium'];

      html += `
        <div class="border ${config.color} p-4 rounded-lg">
          <div class="flex items-start gap-3">
            <i class="fa ${config.icon} mt-1"></i>
            <div class="flex-1">
              <div class="flex items-center gap-2 mb-2">
                <span class="font-semibold text-gray-700">${sugg.target}</span>
                <span class="px-2 py-0.5 bg-white rounded text-xs text-gray-600">
                  ${sugg.type}
                </span>
              </div>
              <p class="text-sm text-gray-700">${sugg.suggestion}</p>
            </div>
          </div>
        </div>
      `;
    });

    html += `</div></div>`;
  }

  // 基线对比（如果有）
  if (id.baseline_comparison) {
    const bc = id.baseline_comparison;
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-exchange mr-1 text-purple-500"></i>
          基线对比结果
        </h3>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
          <div class="text-center p-3 bg-gray-50 rounded">
            <p class="text-xs text-gray-500 mb-1">基线</p>
            <p class="font-semibold text-gray-700 text-sm">${bc.baseline_name || bc.baseline_id}</p>
          </div>
          <div class="text-center p-3 ${bc.passed ? 'bg-green-50' : 'bg-red-50'} rounded">
            <p class="text-xs text-gray-500 mb-1">验证结果</p>
            <p class="font-semibold ${bc.passed ? 'text-green-600' : 'text-red-600'}">
              ${bc.passed ? '✓ 通过' : '✗ 未通过'}
            </p>
          </div>
          <div class="text-center p-3 bg-gray-50 rounded">
            <p class="text-xs text-gray-500 mb-1">性能退化接口</p>
            <p class="font-semibold text-red-600">${bc.degraded_apis ? bc.degraded_apis.length : 0}</p>
          </div>
          <div class="text-center p-3 bg-gray-50 rounded">
            <p class="text-xs text-gray-500 mb-1">性能提升接口</p>
            <p class="font-semibold text-green-600">${bc.improved_apis ? bc.improved_apis.length : 0}</p>
          </div>
        </div>
        ${bc.issues && bc.issues.length > 0 ? `
          <div class="mt-4">
            <p class="text-xs font-semibold text-gray-600 mb-2">对比问题 (${bc.issues.length})</p>
            <div class="space-y-2">
              ${bc.issues.slice(0, 5).map(issue => `
                <div class="text-xs p-2 bg-gray-50 rounded border-l-2 ${issue.level === 'error' ? 'border-red-500' : 'border-yellow-500'}">
                  <span class="font-medium">${issue.api_name || '整体'}:</span>
                  <span class="text-gray-600">${issue.message}</span>
                </div>
              `).join('')}
              ${bc.issues.length > 5 ? `<p class="text-xs text-gray-400 text-center">... 还有 ${bc.issues.length - 5} 个问题</p>` : ''}
            </div>
          </div>
        ` : ''}
      </div>
    `;
  }

  document.getElementById('intelligentContent').innerHTML = html;
}

// ════════════ Tab 4：页面性能 ════════════
if (pagePef) {
  const p = pagePef;
  let html = `
  <!-- 指标卡片 -->
  <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5">
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-blue-500">
      <p class="text-xs text-gray-400">总请求数</p><p class="text-xl font-bold">${p.entry_count}</p></div>
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-red-400">
      <p class="text-xs text-gray-400">错误请求</p><p class="text-xl font-bold ${p.error_count>0?'text-red-500':''}">${p.error_count}</p></div>
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-green-500">
      <p class="text-xs text-gray-400">总传输大小</p><p class="text-xl font-bold">${p.total_size_kb.toFixed(0)} KB</p></div>
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-orange-500">
      <p class="text-xs text-gray-400">平均 TTFB</p><p class="text-xl font-bold ${p.avg_ttfb_ms>500?'text-red-500':''}">${Math.round(p.avg_ttfb_ms)} ms</p></div>
  </div>

  <!-- 时序瀑布：各阶段平均耗时 -->
  <div class="bg-white p-5 rounded-xl shadow-sm mb-5">
    <h4 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-align-left mr-1 text-blue-500"></i>平均请求各阶段耗时 (ms)</h4>
    <div class="space-y-3">`;
  const phases = p.timing_phases;
  const maxPhase = Math.max(...Object.values(phases), 1);
  const phaseColors = {'DNS 解析':'#6366f1','TCP 连接':'#3b82f6','SSL 握手':'#0ea5e9','等待(TTFB)':'#f59e0b','数据下载':'#10b981'};
  Object.entries(phases).forEach(([name,ms])=>{
    const w=Math.round(ms/maxPhase*100);
    const color=phaseColors[name]||'#94a3b8';
    html+=`<div>
      <div class="flex justify-between text-xs text-gray-500 mb-1"><span>${name}</span><span>${ms} ms</span></div>
      <div class="progress-bar"><div class="progress-fill" style="width:${w}%;background:${color}"></div></div>
    </div>`;
  });
  html+=`</div></div>

  <!-- 资源类型 & 域名分布 -->
  <div class="grid grid-cols-1 md:grid-cols-2 gap-5 mb-5">
    <div class="bg-white p-5 rounded-xl shadow-sm">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-pie-chart mr-1 text-purple-500"></i>资源类型分布</h4>
      <div class="space-y-2">`;
  Object.entries(p.by_type).slice(0,8).forEach(([t,d])=>{
    html+=`<div class="flex justify-between items-center text-xs py-1 border-b border-gray-50">
      <span class="text-gray-700 font-medium">${t}</span>
      <div class="flex gap-4 text-gray-500">
        <span>${d.count} 个</span>
        <span>${d.size_kb} KB</span>
        <span class="text-blue-500">${d.avg_ms} ms</span>
      </div>
    </div>`;
  });
  html+=`</div></div>
    <div class="bg-white p-5 rounded-xl shadow-sm">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-server mr-1 text-green-500"></i>域名分布 TOP10</h4>
      <div class="space-y-2">`;
  Object.entries(p.by_domain).slice(0,8).forEach(([d,info])=>{
    html+=`<div class="flex justify-between items-center text-xs py-1 border-b border-gray-50">
      <span class="text-gray-700 truncate max-w-40" title="${d}">${d}</span>
      <div class="flex gap-3 text-gray-500">
        <span>${info.count} 个</span>
        <span>${info.size_kb} KB</span>
      </div>
    </div>`;
  });
  html+=`</div></div></div>

  <!-- 最慢请求 & 最大资源 -->
  <div class="grid grid-cols-1 md:grid-cols-2 gap-5 mb-5">
    <div class="bg-white p-5 rounded-xl shadow-sm">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-hourglass-half mr-1 text-red-500"></i>最慢请求 TOP10</h4>
      <div class="overflow-x-auto"><table class="w-full text-xs">
        <thead><tr class="text-gray-400 border-b"><th class="p-2 text-left">URL</th><th class="p-2 text-right">耗时(ms)</th><th class="p-2 text-right">大小(KB)</th></tr></thead>
        <tbody>`;
  p.top_slow.forEach(item=>{
    html+=`<tr class="border-b border-gray-50 hover:bg-gray-50">
      <td class="p-2 text-gray-600 max-w-xs truncate" title="${item.url}">${item.url}</td>
      <td class="p-2 text-right font-bold text-red-500">${item.total_ms}</td>
      <td class="p-2 text-right text-gray-500">${item.size_kb}</td>
    </tr>`;
  });
  html+=`</tbody></table></div></div>
    <div class="bg-white p-5 rounded-xl shadow-sm">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-file mr-1 text-orange-500"></i>最大资源 TOP10</h4>
      <div class="overflow-x-auto"><table class="w-full text-xs">
        <thead><tr class="text-gray-400 border-b"><th class="p-2 text-left">URL</th><th class="p-2 text-right">大小(KB)</th><th class="p-2 text-right">类型</th></tr></thead>
        <tbody>`;
  p.top_large.forEach(item=>{
    html+=`<tr class="border-b border-gray-50 hover:bg-gray-50">
      <td class="p-2 text-gray-600 max-w-xs truncate" title="${item.url}">${item.url}</td>
      <td class="p-2 text-right font-bold text-orange-500">${item.size_kb}</td>
      <td class="p-2 text-right text-gray-500">${item.type}</td>
    </tr>`;
  });
  html+=`</tbody></table></div></div></div>`;

  // 错误请求
  if(p.error_requests&&p.error_requests.length){
    html+=`<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-times-circle mr-1 text-red-500"></i>错误请求（${p.error_requests.length} 条）</h4>
      <div class="overflow-x-auto" style="max-height:220px"><table class="w-full text-xs">
        <thead><tr class="text-gray-400 border-b"><th class="p-2 text-left">URL</th><th class="p-2 text-right">状态码</th><th class="p-2 text-right">类型</th><th class="p-2 text-right">耗时(ms)</th></tr></thead>
        <tbody>`;
    p.error_requests.forEach(item=>{
      html+=`<tr class="border-b border-gray-50">
        <td class="p-2 text-gray-600 max-w-xs truncate" title="${item.url}">${item.url}</td>
        <td class="p-2 text-right font-bold text-red-500">${item.status}</td>
        <td class="p-2 text-right text-gray-500">${item.type}</td>
        <td class="p-2 text-right">${item.ms}</td>
      </tr>`;
    });
    html+=`</tbody></table></div></div>`;
  }

  // 问题 & 建议
  if(p.issues&&p.issues.length){
    html+=`<div class="bg-white p-5 rounded-xl shadow-sm mb-5">
      <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-exclamation-circle mr-1 text-red-500"></i>发现的问题</h4>
      <div class="space-y-2">`;
    p.issues.forEach(iss=>{html+=`<div class="issue-${iss.level} px-4 py-2.5 rounded text-sm">${iss.level==='danger'?'🔴':'🟡'} ${iss.text}</div>`;});
    html+=`</div></div>`;
  }
  html+=`<div class="bg-white p-5 rounded-xl shadow-sm">
    <h4 class="font-semibold text-gray-700 mb-3 text-sm"><i class="fa fa-lightbulb-o mr-1 text-yellow-500"></i>优化建议</h4>
    <ol class="space-y-2 text-sm text-gray-700 list-decimal list-inside">`;
  p.suggestions.forEach(s=>{html+=`<li class="py-1">${s}</li>`;});
  html+=`</ol></div>`;

  document.getElementById('pageContent').innerHTML = html;
}

// ════════════ Tab 5：HAR 详细分析 ════════════
if (harDetails && harDetails.api_calls && harDetails.api_calls.length > 0) {
  document.getElementById('har-tab-btn').style.display = 'block';

  const hd = harDetails;
  let html = `
  <!-- 统计卡片 -->
  <div class="grid grid-cols-2 md:grid-cols-3 gap-4 mb-5">
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-blue-500">
      <p class="text-xs text-gray-400">接口总数</p><p class="text-xl font-bold">${hd.unique_apis}</p></div>
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-green-500">
      <p class="text-xs text-gray-400">总请求次数</p><p class="text-xl font-bold">${hd.total_requests}</p></div>
    <div class="stat-card bg-white p-4 rounded-xl shadow-sm border-l-4 border-orange-500">
      <p class="text-xs text-gray-400">平均每接口调用</p><p class="text-xl font-bold">${(hd.total_requests/hd.unique_apis).toFixed(1)} 次</p></div>
  </div>

  <!-- 接口调用统计表格 -->
  <div class="bg-white p-5 rounded-xl shadow-sm">
    <div class="flex justify-between items-center mb-4">
      <h4 class="font-semibold text-gray-700 text-sm"><i class="fa fa-list mr-1 text-blue-500"></i>接口调用详细统计</h4>
      <div class="flex gap-2">
        <button onclick="sortHarTable('call_count')" class="px-3 py-1 text-xs bg-blue-50 text-blue-600 rounded hover:bg-blue-100">按调用次数</button>
        <button onclick="sortHarTable('avg_time_ms')" class="px-3 py-1 text-xs bg-orange-50 text-orange-600 rounded hover:bg-orange-100">按平均耗时</button>
        <button onclick="sortHarTable('error_count')" class="px-3 py-1 text-xs bg-red-50 text-red-600 rounded hover:bg-red-100">按错误次数</button>
      </div>
    </div>
    <div class="overflow-x-auto" style="max-height:600px">
      <table class="w-full text-xs" id="harTable">
        <thead class="sticky top-0 bg-white">
          <tr class="text-gray-400 border-b">
            <th class="p-2 text-left">接口 URL</th>
            <th class="p-2 text-center">HTTP 方法</th>
            <th class="p-2 text-center">调用次数</th>
            <th class="p-2 text-right">平均耗时(ms)</th>
            <th class="p-2 text-right">最小耗时(ms)</th>
            <th class="p-2 text-right">最大耗时(ms)</th>
            <th class="p-2 text-right">总大小(KB)</th>
            <th class="p-2 text-center">成功次数</th>
            <th class="p-2 text-center">错误次数</th>
            <th class="p-2 text-center">状态码分布</th>
          </tr>
        </thead>
        <tbody id="harTableBody">`;

  hd.api_calls.forEach((api, idx) => {
    const errorClass = api.error_count > 0 ? 'bg-red-50' : '';
    const avgTimeClass = api.avg_time_ms > 1000 ? 'text-red-500 font-bold' :
                         api.avg_time_ms > 500 ? 'text-orange-500' : 'text-green-600';
    const errorRate = api.call_count > 0 ? ((api.error_count / api.call_count) * 100).toFixed(1) : '0.0';
    const statuses = Object.entries(api.status_codes).map(([s, c]) => `${s}:${c}`).join(', ');

    html += `<tr class="border-b border-gray-50 hover:bg-gray-50 ${errorClass}"
                 data-call-count="${api.call_count}"
                 data-avg-time-ms="${api.avg_time_ms}"
                 data-error-count="${api.error_count}">
      <td class="p-2 text-gray-700 max-w-md">
        <div class="truncate" title="${api.url}">${api.url}</div>
      </td>
      <td class="p-2 text-center">
        <span class="px-2 py-1 rounded text-xs font-medium ${api.method === 'GET' ? 'bg-blue-100 text-blue-700' :
                                                              api.method === 'POST' ? 'bg-green-100 text-green-700' :
                                                              api.method === 'PUT' ? 'bg-yellow-100 text-yellow-700' :
                                                              api.method === 'DELETE' ? 'bg-red-100 text-red-700' :
                                                              'bg-gray-100 text-gray-700'}">${api.method}</span>
      </td>
      <td class="p-2 text-center font-bold text-blue-600">${api.call_count}</td>
      <td class="p-2 text-right ${avgTimeClass}">${api.avg_time_ms}</td>
      <td class="p-2 text-right text-gray-600">${api.min_time_ms}</td>
      <td class="p-2 text-right text-gray-600">${api.max_time_ms}</td>
      <td class="p-2 text-right text-gray-600">${api.total_size_kb}</td>
      <td class="p-2 text-center text-green-600">${api.success_count}</td>
      <td class="p-2 text-center ${api.error_count > 0 ? 'text-red-500 font-bold' : 'text-green-600'}">${api.error_count} ${api.error_count > 0 ? '(' + errorRate + '%)' : ''}</td>
      <td class="p-2 text-center text-xs text-gray-500">${statuses}</td>
    </tr>`;
  });

  html += `</tbody></table></div></div>`;

  document.getElementById('harContent').innerHTML = html;
}

// HAR 表格排序函数
function sortHarTable(sortBy) {
  const tbody = document.getElementById('harTableBody');
  if (!tbody) return;

  const rows = Array.from(tbody.querySelectorAll('tr'));
  rows.sort((a, b) => {
    const aVal = parseFloat(a.dataset[sortBy.replace(/_/g, '')]);
    const bVal = parseFloat(b.dataset[sortBy.replace(/_/g, '')]);
    return bVal - aVal;
  });

  tbody.innerHTML = '';
  rows.forEach(row => tbody.appendChild(row));
}

// ════════════ Tab 3：接口清单 ════════════
if (apiInventory && apiInventory.length) {
  document.getElementById('inventory-count').textContent = `共 ${apiInventory.length} 个接口`;
  const tbody = document.getElementById('inventoryBody');

  apiInventory.forEach((item, i) => {
    const statusCls = item.har_status === 200 ? 'text-green-600' :
                      item.har_status >= 400  ? 'text-red-500 font-bold' : 'text-gray-500';

    tbody.innerHTML += `<tr class="hover:bg-gray-50">
      <td class="p-3 text-gray-400">${i+1}</td>
      <td class="p-3 font-medium text-gray-800 max-w-xs">
        <span class="truncate block max-w-48" title="${item.name}">${item.name}</span>
      </td>
      <td class="p-3 text-gray-500 max-w-sm">
        <span class="truncate block max-w-96 font-mono text-xs" title="${item.url}">${item.url}</span>
      </td>
      <td class="p-3 text-center">
        <span class="px-2 py-0.5 rounded text-xs font-medium ${item.method==='GET'?'bg-blue-50 text-blue-600':'bg-orange-50 text-orange-600'}">${item.method}</span>
      </td>
      <td class="p-3 text-center font-mono ${statusCls}">${item.har_status||'-'}</td>
    </tr>`;
  });
}

// ════════════ Tab 5：历史对比 ════════════
if (comparison && comparison.baseline_run_id) {
  // 显示对比 Tab
  document.getElementById('comparison-tab-btn').style.display = 'block';

  const c = comparison;
  let html = `
    <div class="bg-white p-6 rounded-xl shadow-sm mb-5">
      <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-info-circle mr-1 text-blue-500"></i>对比信息</h3>
      <div class="grid grid-cols-2 gap-4">
        <div class="border-l-4 border-blue-500 pl-4">
          <div class="text-xs text-gray-400 mb-1">基线版本</div>
          <div class="font-semibold text-gray-800">${c.baseline_run_id}</div>
          <div class="text-xs text-gray-500 mt-1">${c.baseline_version} · ${c.baseline_time}</div>
          <div class="text-xs text-gray-400 mt-1">接口数量: ${c.total_apis_baseline}</div>
        </div>
        <div class="border-l-4 border-green-500 pl-4">
          <div class="text-xs text-gray-400 mb-1">当前版本</div>
          <div class="font-semibold text-gray-800">${c.current_run_id}</div>
          <div class="text-xs text-gray-500 mt-1">${c.current_version} · ${c.current_time}</div>
          <div class="text-xs text-gray-400 mt-1">接口数量: ${c.total_apis_current}</div>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-2 md:grid-cols-5 gap-4 mb-5">
      <div class="bg-gradient-to-br from-green-50 to-green-100 p-4 rounded-xl">
        <div class="text-xs text-green-600 mb-1">性能提升</div>
        <div class="text-2xl font-bold text-green-700">${c.improved_count}</div>
      </div>
      <div class="bg-gradient-to-br from-red-50 to-red-100 p-4 rounded-xl">
        <div class="text-xs text-red-600 mb-1">性能下降</div>
        <div class="text-2xl font-bold text-red-700">${c.degraded_count}</div>
      </div>
      <div class="bg-gradient-to-br from-blue-50 to-blue-100 p-4 rounded-xl">
        <div class="text-xs text-blue-600 mb-1">新增接口</div>
        <div class="text-2xl font-bold text-blue-700">${c.new_count}</div>
      </div>
      <div class="bg-gradient-to-br from-gray-50 to-gray-100 p-4 rounded-xl">
        <div class="text-xs text-gray-600 mb-1">删除接口</div>
        <div class="text-2xl font-bold text-gray-700">${c.removed_count}</div>
      </div>
      <div class="bg-gradient-to-br from-purple-50 to-purple-100 p-4 rounded-xl">
        <div class="text-xs text-purple-600 mb-1">无变化</div>
        <div class="text-2xl font-bold text-purple-700">${c.unchanged_count}</div>
      </div>
    </div>`;

  // 整体性能变化
  if (c.overall_median_rt_change_pct !== null) {
    const medianCls = c.overall_median_rt_change_pct < 0 ? 'text-green-600' : 'text-red-600';
    const p95Cls = c.overall_p95_rt_change_pct < 0 ? 'text-green-600' : 'text-red-600';
    const rpsCls = c.overall_rps_change_pct > 0 ? 'text-green-600' : 'text-red-600';

    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-5">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-line-chart mr-1 text-purple-500"></i>整体性能变化</h3>
        <div class="grid grid-cols-3 gap-4">
          <div class="text-center p-4 bg-gray-50 rounded-lg">
            <div class="text-xs text-gray-500 mb-2">中位数响应时间</div>
            <div class="text-2xl font-bold ${medianCls}">${c.overall_median_rt_change_pct > 0 ? '+' : ''}${c.overall_median_rt_change_pct.toFixed(1)}%</div>
          </div>
          <div class="text-center p-4 bg-gray-50 rounded-lg">
            <div class="text-xs text-gray-500 mb-2">P95 响应时间</div>
            <div class="text-2xl font-bold ${p95Cls}">${c.overall_p95_rt_change_pct > 0 ? '+' : ''}${c.overall_p95_rt_change_pct.toFixed(1)}%</div>
          </div>
          <div class="text-center p-4 bg-gray-50 rounded-lg">
            <div class="text-xs text-gray-500 mb-2">总 RPS</div>
            <div class="text-2xl font-bold ${rpsCls}">${c.overall_rps_change_pct > 0 ? '+' : ''}${c.overall_rps_change_pct.toFixed(1)}%</div>
          </div>
        </div>
      </div>`;
  }

  // 性能下降的接口
  if (c.degraded_apis && c.degraded_apis.length > 0) {
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-5">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-warning mr-1 text-red-500"></i>性能下降的接口 (${c.degraded_count})</h3>
        <div class="overflow-x-auto" style="max-height:400px">
          <table class="w-full text-xs border-collapse">
            <thead><tr class="text-gray-500 uppercase tracking-wide border-b text-xs">
              <th class="p-3 text-left min-w-48">接口名称</th>
              <th class="p-3 text-right">基线中位数RT</th>
              <th class="p-3 text-right">当前中位数RT</th>
              <th class="p-3 text-right">中位数RT变化</th>
              <th class="p-3 text-right">P95 RT变化</th>
              <th class="p-3 text-right">RPS变化</th>
            </tr></thead>
            <tbody class="divide-y divide-gray-50">`;

    c.degraded_apis.forEach(api => {
      const medianChange = api.median_rt_change_pct !== null ? `<span class="text-red-600 font-semibold">+${api.median_rt_change_pct.toFixed(1)}%</span>` : '-';
      const p95Change = api.p95_rt_change_pct !== null ? `<span class="text-red-600">+${api.p95_rt_change_pct.toFixed(1)}%</span>` : '-';
      const rpsChange = api.rps_change_pct !== null ? `<span class="${api.rps_change_pct > 0 ? 'text-green-600' : 'text-red-600'}">${api.rps_change_pct > 0 ? '+' : ''}${api.rps_change_pct.toFixed(1)}%</span>` : '-';

      html += `<tr class="hover:bg-gray-50">
        <td class="p-3 font-medium text-gray-800">${api.api_name}</td>
        <td class="p-3 text-right text-gray-600">${api.baseline_median_rt !== null ? api.baseline_median_rt.toFixed(1) + 'ms' : '-'}</td>
        <td class="p-3 text-right text-gray-600">${api.current_median_rt !== null ? api.current_median_rt.toFixed(1) + 'ms' : '-'}</td>
        <td class="p-3 text-right">${medianChange}</td>
        <td class="p-3 text-right">${p95Change}</td>
        <td class="p-3 text-right">${rpsChange}</td>
      </tr>`;
    });

    html += `</tbody></table></div></div>`;
  }

  // 性能提升的接口
  if (c.improved_apis && c.improved_apis.length > 0) {
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-5">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-check-circle mr-1 text-green-500"></i>性能提升的接口 (${c.improved_count})</h3>
        <div class="overflow-x-auto" style="max-height:400px">
          <table class="w-full text-xs border-collapse">
            <thead><tr class="text-gray-500 uppercase tracking-wide border-b text-xs">
              <th class="p-3 text-left min-w-48">接口名称</th>
              <th class="p-3 text-right">基线中位数RT</th>
              <th class="p-3 text-right">当前中位数RT</th>
              <th class="p-3 text-right">中位数RT变化</th>
              <th class="p-3 text-right">P95 RT变化</th>
              <th class="p-3 text-right">RPS变化</th>
            </tr></thead>
            <tbody class="divide-y divide-gray-50">`;

    c.improved_apis.forEach(api => {
      const medianChange = api.median_rt_change_pct !== null ? `<span class="text-green-600 font-semibold">${api.median_rt_change_pct.toFixed(1)}%</span>` : '-';
      const p95Change = api.p95_rt_change_pct !== null ? `<span class="text-green-600">${api.p95_rt_change_pct.toFixed(1)}%</span>` : '-';
      const rpsChange = api.rps_change_pct !== null ? `<span class="${api.rps_change_pct > 0 ? 'text-green-600' : 'text-red-600'}">${api.rps_change_pct > 0 ? '+' : ''}${api.rps_change_pct.toFixed(1)}%</span>` : '-';

      html += `<tr class="hover:bg-gray-50">
        <td class="p-3 font-medium text-gray-800">${api.api_name}</td>
        <td class="p-3 text-right text-gray-600">${api.baseline_median_rt !== null ? api.baseline_median_rt.toFixed(1) + 'ms' : '-'}</td>
        <td class="p-3 text-right text-gray-600">${api.current_median_rt !== null ? api.current_median_rt.toFixed(1) + 'ms' : '-'}</td>
        <td class="p-3 text-right">${medianChange}</td>
        <td class="p-3 text-right">${p95Change}</td>
        <td class="p-3 text-right">${rpsChange}</td>
      </tr>`;
    });

    html += `</tbody></table></div></div>`;
  }

  // 新增和删除的接口
  if ((c.new_apis && c.new_apis.length > 0) || (c.removed_apis && c.removed_apis.length > 0)) {
    html += `<div class="grid grid-cols-2 gap-5">`;

    if (c.new_apis && c.new_apis.length > 0) {
      html += `
        <div class="bg-white p-6 rounded-xl shadow-sm">
          <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-plus-circle mr-1 text-blue-500"></i>新增接口 (${c.new_count})</h3>
          <div class="space-y-2">`;
      c.new_apis.slice(0, 10).forEach(api => {
        html += `<div class="text-sm text-gray-700 py-1 px-2 bg-blue-50 rounded">${api.api_name}</div>`;
      });
      if (c.new_apis.length > 10) {
        html += `<div class="text-xs text-gray-400 text-center pt-2">... 还有 ${c.new_apis.length - 10} 个</div>`;
      }
      html += `</div></div>`;
    }

    if (c.removed_apis && c.removed_apis.length > 0) {
      html += `
        <div class="bg-white p-6 rounded-xl shadow-sm">
          <h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-minus-circle mr-1 text-gray-500"></i>删除接口 (${c.removed_count})</h3>
          <div class="space-y-2">`;
      c.removed_apis.slice(0, 10).forEach(api => {
        html += `<div class="text-sm text-gray-700 py-1 px-2 bg-gray-50 rounded">${api.api_name}</div>`;
      });
      if (c.removed_apis.length > 10) {
        html += `<div class="text-xs text-gray-400 text-center pt-2">... 还有 ${c.removed_apis.length - 10} 个</div>`;
      }
      html += `</div></div>`;
    }

    html += `</div>`;
  }

  document.getElementById('comparisonContent').innerHTML = html;
}

// ══════════════════════════════════════════════════════════════
//  渲染性能趋势图表
// ══════════════════════════════════════════════════════════════
if (trendData && trendData.labels && trendData.labels.length >= 2) {
  document.getElementById('trend-tab-btn').style.display = 'block';

  const html = `
    <div class="space-y-6">
      <!-- 趋势说明 -->
      <div class="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <h3 class="font-semibold text-blue-800 mb-2">
          <i class="fa fa-info-circle mr-2"></i>性能趋势分析
        </h3>
        <p class="text-sm text-blue-700">
          展示最近 ${trendData.labels.length} 次测试的性能趋势变化，帮助识别性能回归和优化效果。
        </p>
      </div>

      <!-- 响应时间趋势 -->
      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="font-semibold text-gray-800 mb-4">
          <i class="fa fa-clock-o mr-2 text-blue-500"></i>响应时间趋势
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">中位数响应时间 (ms)</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendMedianRtChart"></canvas>
            </div>
          </div>
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">P95 响应时间 (ms)</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendP95RtChart"></canvas>
            </div>
          </div>
        </div>
      </div>

      <!-- 吞吐量趋势 -->
      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="font-semibold text-gray-800 mb-4">
          <i class="fa fa-line-chart mr-2 text-green-500"></i>吞吐量趋势
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">总 RPS (请求/秒)</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendRpsChart"></canvas>
            </div>
          </div>
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">总请求数</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendRequestsChart"></canvas>
            </div>
          </div>
        </div>
      </div>

      <!-- 稳定性趋势 -->
      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="font-semibold text-gray-800 mb-4">
          <i class="fa fa-shield mr-2 text-red-500"></i>稳定性趋势
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">失败请求数</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendFailuresChart"></canvas>
            </div>
          </div>
          <div style="height: 220px;">
            <p class="text-xs text-gray-500 mb-2">成功率 (%)</p>
            <div style="height: 200px; position: relative;">
              <canvas id="trendSuccessRateChart"></canvas>
            </div>
          </div>
        </div>
      </div>

      <!-- 测试详情表格 -->
      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="font-semibold text-gray-800 mb-4">
          <i class="fa fa-table mr-2 text-purple-500"></i>测试记录详情
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-600">
              <tr>
                <th class="px-3 py-2 text-left">测试时间</th>
                <th class="px-3 py-2 text-left">版本</th>
                <th class="px-3 py-2 text-right">并发数</th>
                <th class="px-3 py-2 text-right">接口数</th>
                <th class="px-3 py-2 text-right">中位RT(ms)</th>
                <th class="px-3 py-2 text-right">P95 RT(ms)</th>
                <th class="px-3 py-2 text-right">RPS</th>
                <th class="px-3 py-2 text-right">总请求</th>
                <th class="px-3 py-2 text-right">失败数</th>
                <th class="px-3 py-2 text-right">成功率</th>
              </tr>
            </thead>
            <tbody class="text-gray-700">
              ${trendData.labels.map((label, i) => {
                const successRate = trendData.total_requests[i] > 0
                  ? ((trendData.total_requests[i] - trendData.total_failures[i]) / trendData.total_requests[i] * 100).toFixed(2)
                  : 100;
                const successRateClass = parseFloat(successRate) >= 99 ? 'text-green-600' : parseFloat(successRate) >= 95 ? 'text-yellow-600' : 'text-red-600';
                return `
                  <tr class="border-t border-gray-100 hover:bg-gray-50">
                    <td class="px-3 py-2">${label}</td>
                    <td class="px-3 py-2">${trendData.versions[i]}</td>
                    <td class="px-3 py-2 text-right">${trendData.users[i]}</td>
                    <td class="px-3 py-2 text-right">${trendData.api_count[i]}</td>
                    <td class="px-3 py-2 text-right">${trendData.avg_median_rt[i].toFixed(1)}</td>
                    <td class="px-3 py-2 text-right">${trendData.avg_p95_rt[i].toFixed(1)}</td>
                    <td class="px-3 py-2 text-right">${trendData.total_rps[i].toFixed(1)}</td>
                    <td class="px-3 py-2 text-right">${trendData.total_requests[i].toLocaleString()}</td>
                    <td class="px-3 py-2 text-right ${trendData.total_failures[i] > 0 ? 'text-red-600 font-semibold' : ''}">${trendData.total_failures[i]}</td>
                    <td class="px-3 py-2 text-right ${successRateClass} font-semibold">${successRate}%</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  document.getElementById('trendContent').innerHTML = html;

  // 渲染图表
  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: {
      mode: 'index',
      intersect: false
    },
    plugins: {
      legend: { display: false },
      tooltip: {
        enabled: true,
        mode: 'index',
        intersect: false,
        position: 'average',
        animation: {
          duration: 0
        },
        external: null,
        callbacks: {
          title: (items) => {
            const idx = items[0].dataIndex;
            return `${trendData.labels[idx]} (${trendData.versions[idx]})`;
          }
        }
      }
    },
    scales: {
      x: {
        ticks: { maxTicksLimit: 10, font: { size: 10 } },
        grid: { display: false }
      },
      y: {
        ticks: { font: { size: 10 } },
        grid: { color: '#f3f4f6' },
        beginAtZero: true
      }
    }
  };

  // 中位数响应时间
  new Chart(document.getElementById('trendMedianRtChart'), {
    type: 'line',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: trendData.avg_median_rt,
        borderColor: '#3b82f6',
        backgroundColor: '#3b82f622',
        fill: true,
        tension: 0.3,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2
      }]
    },
    options: chartOptions
  });

  // P95 响应时间
  new Chart(document.getElementById('trendP95RtChart'), {
    type: 'line',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: trendData.avg_p95_rt,
        borderColor: '#8b5cf6',
        backgroundColor: '#8b5cf622',
        fill: true,
        tension: 0.3,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2
      }]
    },
    options: chartOptions
  });

  // RPS
  new Chart(document.getElementById('trendRpsChart'), {
    type: 'line',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: trendData.total_rps,
        borderColor: '#10b981',
        backgroundColor: '#10b98122',
        fill: true,
        tension: 0.3,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2
      }]
    },
    options: chartOptions
  });

  // 总请求数
  new Chart(document.getElementById('trendRequestsChart'), {
    type: 'bar',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: trendData.total_requests,
        backgroundColor: '#06b6d4',
        borderColor: '#0891b2',
        borderWidth: 1
      }]
    },
    options: chartOptions
  });

  // 失败请求数
  new Chart(document.getElementById('trendFailuresChart'), {
    type: 'line',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: trendData.total_failures,
        borderColor: '#ef4444',
        backgroundColor: '#ef444422',
        fill: true,
        tension: 0.3,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2
      }]
    },
    options: chartOptions
  });

  // 成功率
  const successRates = trendData.total_requests.map((total, i) => {
    return total > 0 ? ((total - trendData.total_failures[i]) / total * 100) : 100;
  });

  new Chart(document.getElementById('trendSuccessRateChart'), {
    type: 'line',
    data: {
      labels: trendData.labels,
      datasets: [{
        data: successRates,
        borderColor: '#22c55e',
        backgroundColor: '#22c55e22',
        fill: true,
        tension: 0.3,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2
      }]
    },
    options: {
      ...chartOptions,
      scales: {
        ...chartOptions.scales,
        y: {
          ...chartOptions.scales.y,
          min: 90,
          max: 100
        }
      }
    }
  });
}

// ════════════ 服务监控渲染 ════════════
// 注意：这段代码构建 Grafana 监控数据的 HTML，但不立即渲染
// 实际渲染会在 SkyWalking 渲染代码中统一处理，避免内容覆盖
let grafanaHtml = '';
if (monitorData && monitorData.services && monitorData.services.length > 0) {
  document.getElementById('monitor-tab-btn').style.display = 'block';

  // 构建 Grafana 监控内容（不立即渲染）
  grafanaHtml = '<div class="space-y-6">';

  // 添加 Grafana 数据源标题
  grafanaHtml += '<div class="bg-gradient-to-r from-orange-50 to-orange-100 border-l-4 border-orange-500 p-4 rounded">';
  grafanaHtml += '<h2 class="font-semibold text-gray-800 text-base"><i class="fa fa-line-chart mr-2 text-orange-500"></i>Grafana 监控数据</h2>';
  grafanaHtml += '<p class="text-xs text-gray-600 mt-1">基础设施监控：CPU、内存、网络等系统级指标</p>';
  grafanaHtml += '</div>';

  let html = '';

  // 服务列表概览
  html += '<div class="bg-white p-5 rounded-xl shadow-sm">';
  html += '<h3 class="font-semibold text-gray-700 mb-4 text-sm"><i class="fa fa-server mr-1 text-blue-500"></i>服务列表</h3>';
  html += '<div class="grid grid-cols-2 md:grid-cols-4 gap-4">';

  monitorData.services.forEach(service => {
    html += `
      <div class="border rounded-lg p-3 hover:shadow-md transition-shadow">
        <div class="text-xs text-gray-500 mb-1">服务名称</div>
        <div class="font-medium text-gray-800">${service.name}</div>
        <div class="text-xs text-gray-400 mt-2">${service.metric_count} 个指标</div>
      </div>
    `;
  });

  html += '</div></div>';

  // 为每个服务创建监控图表
  monitorData.services.forEach(service => {
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-line-chart mr-1 text-green-500"></i>${service.name} 监控指标
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
    `;

    // CPU使用率
    if (service.metrics.cpu_usage) {
      html += `<div><p class="text-xs text-gray-500 mb-2">CPU 使用率 (%)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_cpu"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.cpu_usage.avg}%</span><span>最大: ${service.metrics.cpu_usage.max}%</span></div></div>`;
    }

    // 内存使用
    if (service.metrics.memory_usage) {
      html += `<div><p class="text-xs text-gray-500 mb-2">内存使用 (MB)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_memory"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.memory_usage.avg} MB</span><span>最大: ${service.metrics.memory_usage.max} MB</span></div></div>`;
    }

    // 网络接收
    if (service.metrics.network_receive) {
      html += `<div><p class="text-xs text-gray-500 mb-2">网络接收 (KB/s)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_net_rx"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.network_receive.avg} KB/s</span><span>最大: ${service.metrics.network_receive.max} KB/s</span></div></div>`;
    }

    // 网络发送
    if (service.metrics.network_transmit) {
      html += `<div><p class="text-xs text-gray-500 mb-2">网络发送 (KB/s)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_net_tx"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.network_transmit.avg} KB/s</span><span>最大: ${service.metrics.network_transmit.max} KB/s</span></div></div>`;
    }

    // JVM 堆内存使用
    if (service.metrics.jvm_heap_used) {
      html += `<div><p class="text-xs text-gray-500 mb-2">JVM 堆内存使用 (MB)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_jvm_heap"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.jvm_heap_used.avg} MB</span><span>最大: ${service.metrics.jvm_heap_used.max} MB</span></div></div>`;
    }

    // JVM GC 次数
    if (service.metrics.jvm_gc_count) {
      html += `<div><p class="text-xs text-gray-500 mb-2">JVM GC 次数 (times/min)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_jvm_gc_count"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.jvm_gc_count.avg} times/min</span><span>最大: ${service.metrics.jvm_gc_count.max} times/min</span></div></div>`;
    }

    // JVM GC 耗时
    if (service.metrics.jvm_gc_duration) {
      html += `<div><p class="text-xs text-gray-500 mb-2">JVM GC 耗时 (ms/s)</p><div style="height: 200px; position: relative;"><canvas id="monitor_${service.name}_jvm_gc_duration"></canvas></div><div class="mt-2 text-xs text-gray-500 flex justify-between"><span>平均: ${service.metrics.jvm_gc_duration.avg} ms/s</span><span>最大: ${service.metrics.jvm_gc_duration.max} ms/s</span></div></div>`;
    }

    html += '</div></div>';
  });

  html += '</div>';
  grafanaHtml += html;
  grafanaHtml += '</div>'; // 关闭最外层的 space-y-6 div

  console.log('[Grafana 监控] HTML 已构建完成');
  console.log('[Grafana 监控] 服务数量:', monitorData.services.length);
}

// 定义 Grafana 图表渲染函数（稍后调用）
function renderGrafanaCharts() {
  if (!monitorData || !monitorData.services || monitorData.services.length === 0) {
    return;
  }

  console.log('[Grafana 图表] 开始渲染图表...');

  // 创建带有压测时间标注的图表配置
  function createMonitorChartOptions(timestamps) {
      const options = {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            enabled: true,
            mode: 'index',
            intersect: false,
            position: 'nearest',
            animation: { duration: 0 }
          }
        },
        scales: {
          x: {
            display: true,
            grid: { display: false },
            ticks: { maxTicksLimit: 8, font: { size: 10 } }
          },
          y: {
            display: true,
            grid: { color: '#f3f4f6' },
            ticks: { font: { size: 10 } }
          }
        }
      };

      // 如果有测试时间信息，添加垂直线标注
      if (testTiming && timestamps && timestamps.length > 0) {
        const startTime = new Date(testTiming.start_time).getTime();
        const endTime = new Date(testTiming.end_time).getTime();

        // 找到最接近开始和结束时间的索引
        let startIndex = -1;
        let endIndex = -1;

        timestamps.forEach((ts, idx) => {
          // 时间戳已经是毫秒级的整数
          const tsTime = typeof ts === 'number' ? ts : new Date(ts).getTime();

          // 找到第一个 >= startTime 的点作为开始
          if (startIndex === -1 && tsTime >= startTime) {
            startIndex = idx;
          }

          // 找到最后一个 <= endTime 的点作为结束
          if (tsTime <= endTime) {
            endIndex = idx;
          }
        });

        console.log('[监控图表] 压测时间标注:', {
          startTime: new Date(startTime).toLocaleString(),
          endTime: new Date(endTime).toLocaleString(),
          startIndex,
          endIndex,
          totalPoints: timestamps.length
        });

        if (startIndex >= 0 || endIndex >= 0) {
          options.plugins.annotation = {
            annotations: {}
          };

          if (startIndex >= 0) {
            options.plugins.annotation.annotations.startLine = {
              type: 'line',
              xMin: startIndex,
              xMax: startIndex,
              borderColor: '#22c55e',
              borderWidth: 2,
              borderDash: [5, 5],
              label: {
                display: true,
                content: '压测开始',
                position: 'start',
                backgroundColor: '#22c55e',
                color: '#fff',
                font: { size: 10 },
                padding: 4
              }
            };
          }

          if (endIndex >= 0 && endIndex !== startIndex) {
            options.plugins.annotation.annotations.endLine = {
              type: 'line',
              xMin: endIndex,
              xMax: endIndex,
              borderColor: '#ef4444',
              borderWidth: 2,
              borderDash: [5, 5],
              label: {
                display: true,
                content: '压测结束',
                position: 'end',
                backgroundColor: '#ef4444',
                color: '#fff',
                font: { size: 10 },
                padding: 4
              }
            };
          }
        }
      }

      return options;
    }

  monitorData.services.forEach(service => {
    console.log('[监控图表] 处理服务:', service.name);

    // CPU图表
    if (service.metrics.cpu_usage) {
      const cpuCanvasId = `monitor_${service.name}_cpu`;
      const cpuElement = document.getElementById(cpuCanvasId);
      console.log('[监控图表] CPU canvas ID:', cpuCanvasId, '元素:', cpuElement);

      if (!cpuElement) {
        console.error('[监控图表] 未找到 CPU canvas 元素:', cpuCanvasId);
        return;
      }

      new Chart(cpuElement, {
        type: 'line',
        data: {
          labels: service.metrics.cpu_usage.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.cpu_usage.values,
            borderColor: '#3b82f6',
            backgroundColor: '#3b82f622',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.cpu_usage.timestamps)
      });
    }

    // 内存图表
    if (service.metrics.memory_usage) {
      new Chart(document.getElementById(`monitor_${service.name}_memory`), {
        type: 'line',
        data: {
          labels: service.metrics.memory_usage.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.memory_usage.values,
            borderColor: '#10b981',
            backgroundColor: '#10b98122',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.memory_usage.timestamps)
      });
    }

    // 网络接收图表
    if (service.metrics.network_receive) {
      new Chart(document.getElementById(`monitor_${service.name}_net_rx`), {
        type: 'line',
        data: {
          labels: service.metrics.network_receive.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.network_receive.values,
            borderColor: '#8b5cf6',
            backgroundColor: '#8b5cf622',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.network_receive.timestamps)
      });
    }

    // 网络发送图表
    if (service.metrics.network_transmit) {
      new Chart(document.getElementById(`monitor_${service.name}_net_tx`), {
        type: 'line',
        data: {
          labels: service.metrics.network_transmit.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.network_transmit.values,
            borderColor: '#f59e0b',
            backgroundColor: '#f59e0b22',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.network_transmit.timestamps)
      });
    }

    // JVM 堆内存图表
    if (service.metrics.jvm_heap_used) {
      new Chart(document.getElementById(`monitor_${service.name}_jvm_heap`), {
        type: 'line',
        data: {
          labels: service.metrics.jvm_heap_used.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.jvm_heap_used.values,
            borderColor: '#ec4899',
            backgroundColor: '#ec489922',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.jvm_heap_used.timestamps)
      });
    }

    // JVM GC 次数图表
    if (service.metrics.jvm_gc_count) {
      new Chart(document.getElementById(`monitor_${service.name}_jvm_gc_count`), {
        type: 'line',
        data: {
          labels: service.metrics.jvm_gc_count.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.jvm_gc_count.values,
            borderColor: '#f97316',
            backgroundColor: '#f9731622',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.jvm_gc_count.timestamps)
      });
    }

    // JVM GC 耗时图表
    if (service.metrics.jvm_gc_duration) {
      new Chart(document.getElementById(`monitor_${service.name}_jvm_gc_duration`), {
        type: 'line',
        data: {
          labels: service.metrics.jvm_gc_duration.timestamps.map(ts => new Date(ts).toLocaleTimeString()),
          datasets: [{
            data: service.metrics.jvm_gc_duration.values,
            borderColor: '#ef4444',
            backgroundColor: '#ef444422',
            fill: true,
            tension: 0.3,
            pointRadius: 2,
            borderWidth: 2
          }]
        },
        options: createMonitorChartOptions(service.metrics.jvm_gc_duration.timestamps)
      });
    }
  });

  console.log('[Grafana 图表] 所有图表渲染完成');
}

// ════════════ SkyWalking APM 监控渲染 ════════════
if (skywalkingData) {
  // 显示服务监控 Tab
  document.getElementById('monitor-tab-btn').style.display = 'block';

  const monitorContent = document.getElementById('monitorContent');
  let html = '<div class="space-y-6">';

  // ── 概览卡片 ──
  const serviceCount = skywalkingData.services?.list?.length || 0;
  const alarmCount = skywalkingData.alarms?.msgs?.length || 0;
  const dbCount = skywalkingData.databases?.length || 0;
  const traceCount = skywalkingData.traces?.total || 0;

  html += `
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
      <div class="bg-gradient-to-br from-blue-50 to-blue-100 border border-blue-200 rounded-lg p-4">
        <div class="text-xs text-blue-600 mb-1">监控服务</div>
        <div class="text-2xl font-bold text-blue-700">${serviceCount}</div>
      </div>
      <div class="bg-gradient-to-br from-red-50 to-red-100 border border-red-200 rounded-lg p-4">
        <div class="text-xs text-red-600 mb-1">告警数量</div>
        <div class="text-2xl font-bold text-red-700">${alarmCount}</div>
      </div>
      <div class="bg-gradient-to-br from-green-50 to-green-100 border border-green-200 rounded-lg p-4">
        <div class="text-xs text-green-600 mb-1">数据库</div>
        <div class="text-2xl font-bold text-green-700">${dbCount}</div>
      </div>
      <div class="bg-gradient-to-br from-purple-50 to-purple-100 border border-purple-200 rounded-lg p-4">
        <div class="text-xs text-purple-600 mb-1">调用链</div>
        <div class="text-2xl font-bold text-purple-700">${traceCount}</div>
      </div>
    </div>
  `;

  // ── JVM 监控 ──
  if (skywalkingData.jvm_metrics) {
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-heartbeat mr-1 text-red-500"></i>JVM 监控指标
        </h3>
        <div class="space-y-6">
    `;

    Object.keys(skywalkingData.jvm_metrics).forEach(serviceName => {
      const jvmData = skywalkingData.jvm_metrics[serviceName];

      html += `
        <div class="border-l-4 border-blue-500 pl-4">
          <h4 class="font-medium text-gray-800 mb-3">${serviceName}</h4>
          <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
      `;

      // 堆内存
      if (jvmData.heap_memory) {
        const avgMB = (jvmData.heap_memory.avg / (1024 * 1024)).toFixed(1);
        const maxMB = (jvmData.heap_memory.max / (1024 * 1024)).toFixed(1);
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">堆内存</div>
            <div class="text-lg font-semibold text-gray-800">${avgMB} MB</div>
            <div class="text-xs text-gray-400">最大: ${maxMB} MB</div>
          </div>
        `;
      }

      // CPU 使用率
      if (jvmData.cpu_usage) {
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">CPU 使用率</div>
            <div class="text-lg font-semibold text-gray-800">${jvmData.cpu_usage.avg.toFixed(2)}%</div>
            <div class="text-xs text-gray-400">最大: ${jvmData.cpu_usage.max.toFixed(2)}%</div>
          </div>
        `;
      }

      // GC 耗时
      if (jvmData.gc_time) {
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">GC 耗时</div>
            <div class="text-lg font-semibold text-gray-800">${jvmData.gc_time.avg.toFixed(1)} ms</div>
            <div class="text-xs text-gray-400">最大: ${jvmData.gc_time.max.toFixed(1)} ms</div>
          </div>
        `;
      }

      // 线程数
      if (jvmData.thread_count) {
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">线程数</div>
            <div class="text-lg font-semibold text-gray-800">${Math.round(jvmData.thread_count.avg)}</div>
            <div class="text-xs text-gray-400">最大: ${Math.round(jvmData.thread_count.max)}</div>
          </div>
        `;
      }

      html += `
          </div>
        </div>
      `;
    });

    html += `
        </div>
      </div>
    `;
  }

  // ── 告警信息 ──
  if (skywalkingData.alarms && skywalkingData.alarms.msgs && skywalkingData.alarms.msgs.length > 0) {
    const alarms = skywalkingData.alarms.msgs.slice(0, 10); // 只显示前10条
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-exclamation-triangle mr-1 text-red-500"></i>告警信息 (最近 ${alarms.length} 条)
        </h3>
        <div class="space-y-2">
    `;

    alarms.forEach((alarm, idx) => {
      const time = new Date(alarm.startTime).toLocaleString();
      html += `
        <div class="border-l-4 border-red-500 bg-red-50 p-3 rounded">
          <div class="flex justify-between items-start mb-1">
            <span class="text-xs font-medium text-red-700">${alarm.scope}</span>
            <span class="text-xs text-gray-500">${time}</span>
          </div>
          <div class="text-sm text-gray-700">${alarm.message}</div>
        </div>
      `;
    });

    html += `
        </div>
      </div>
    `;
  }

  // ── 慢请求追踪 ──
  if (skywalkingData.traces && skywalkingData.traces.slow_traces && skywalkingData.traces.slow_traces.length > 0) {
    const slowTraces = skywalkingData.traces.slow_traces.slice(0, 10);
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-clock-o mr-1 text-orange-500"></i>慢请求追踪 (Top ${slowTraces.length})
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-600">
              <tr>
                <th class="px-3 py-2 text-left">#</th>
                <th class="px-3 py-2 text-left">端点</th>
                <th class="px-3 py-2 text-right">耗时 (ms)</th>
                <th class="px-3 py-2 text-center">状态</th>
                <th class="px-3 py-2 text-left">时间</th>
              </tr>
            </thead>
            <tbody class="text-gray-700">
    `;

    slowTraces.forEach((trace, idx) => {
      const duration = trace.duration || 0;
      const durationClass = duration > 10000 ? 'text-red-600 font-semibold' : duration > 5000 ? 'text-orange-600' : '';
      const statusBadge = trace.isError ? '<span class="badge-fail px-2 py-1 rounded text-xs">错误</span>' : '<span class="badge-ok px-2 py-1 rounded text-xs">正常</span>';
      const time = new Date(parseInt(trace.start)).toLocaleTimeString();

      html += `
        <tr class="border-t border-gray-100 hover:bg-gray-50">
          <td class="px-3 py-2">${idx + 1}</td>
          <td class="px-3 py-2 font-mono text-xs">${trace.endpointName || 'N/A'}</td>
          <td class="px-3 py-2 text-right ${durationClass}">${duration}</td>
          <td class="px-3 py-2 text-center">${statusBadge}</td>
          <td class="px-3 py-2">${time}</td>
        </tr>
      `;
    });

    html += `
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  // ── 错误请求追踪 ──
  if (skywalkingData.traces && skywalkingData.traces.error_traces && skywalkingData.traces.error_traces.length > 0) {
    const errorTraces = skywalkingData.traces.error_traces.slice(0, 10);
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-times-circle mr-1 text-red-500"></i>错误请求追踪 (最近 ${errorTraces.length} 条)
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-600">
              <tr>
                <th class="px-3 py-2 text-left">#</th>
                <th class="px-3 py-2 text-left">端点</th>
                <th class="px-3 py-2 text-right">耗时 (ms)</th>
                <th class="px-3 py-2 text-left">时间</th>
              </tr>
            </thead>
            <tbody class="text-gray-700">
    `;

    errorTraces.forEach((trace, idx) => {
      const time = new Date(parseInt(trace.start)).toLocaleTimeString();
      html += `
        <tr class="border-t border-gray-100 hover:bg-gray-50 bg-red-50">
          <td class="px-3 py-2">${idx + 1}</td>
          <td class="px-3 py-2 font-mono text-xs">${trace.endpointName || 'N/A'}</td>
          <td class="px-3 py-2 text-right">${trace.duration || 0}</td>
          <td class="px-3 py-2">${time}</td>
        </tr>
      `;
    });

    html += `
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  // ── 数据库连接 ──
  if (skywalkingData.databases && skywalkingData.databases.length > 0) {
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-database mr-1 text-green-500"></i>数据库连接 (${skywalkingData.databases.length} 个)
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
    `;

    skywalkingData.databases.forEach((db, idx) => {
      const dbType = db.name.includes(':3306') ? 'MySQL' : db.name.includes(':9200') ? 'ElasticSearch' : 'Database';
      const icon = dbType === 'MySQL' ? 'fa-database' : dbType === 'ElasticSearch' ? 'fa-search' : 'fa-server';

      html += `
        <div class="border rounded-lg p-3 hover:shadow-md transition-shadow">
          <div class="flex items-center mb-2">
            <i class="fa ${icon} text-green-600 mr-2"></i>
            <span class="font-medium text-gray-800">${dbType}</span>
          </div>
          <div class="text-xs text-gray-600 font-mono">${db.name}</div>
        </div>
      `;
    });

    html += `
        </div>
      </div>
    `;
  }

  // ── 服务拓扑 ──
  if (skywalkingData.topology) {
    const nodeCount = skywalkingData.topology.node_count || 0;
    const callCount = skywalkingData.topology.call_count || 0;

    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-sitemap mr-1 text-blue-500"></i>服务调用拓扑
        </h3>
        <div class="bg-gradient-to-r from-blue-50 to-purple-50 p-4 rounded-lg">
          <div class="grid grid-cols-2 gap-4 mb-3">
            <div>
              <div class="text-xs text-gray-600 mb-1">节点数</div>
              <div class="text-2xl font-bold text-blue-700">${nodeCount}</div>
            </div>
            <div>
              <div class="text-xs text-gray-600 mb-1">调用关系</div>
              <div class="text-2xl font-bold text-purple-700">${callCount}</div>
            </div>
          </div>
          <div class="text-xs text-gray-500 mt-3">
            <i class="fa fa-info-circle mr-1"></i>详细拓扑图请访问 SkyWalking UI
          </div>
        </div>
      </div>
    `;
  }

  html += '</div>';

  // 追加 Grafana 监控数据
  if (grafanaHtml) {
    html += grafanaHtml;
  }

  monitorContent.innerHTML = html;

  // 延迟渲染 Grafana 图表，确保 DOM 已更新
  if (grafanaHtml) {
    setTimeout(() => {
      renderGrafanaCharts();
    }, 100);
  }
} else if (monitorData && monitorData.services && monitorData.services.length > 0) {
  // 如果只有 Grafana 数据，没有 SkyWalking 数据
  document.getElementById('monitor-tab-btn').style.display = 'block';
  const monitorContent = document.getElementById('monitorContent');
  monitorContent.innerHTML = grafanaHtml;

  setTimeout(() => {
    renderGrafanaCharts();
  }, 100);
}

</script>
</body>
</html>"""

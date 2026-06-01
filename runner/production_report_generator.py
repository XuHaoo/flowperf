# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : production_report_generator.py
# @Software: PyCharm

"""
生产监控报告生成器
专门用于生成生产环境监控分析报告，与压测报告完全独立
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
from utils.logger import get_logger

logger = get_logger(__name__)


def generate_production_report(
    monitoring_data: Dict[str, Any],
    intelligent_analysis: Optional[Dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
    output_path: Optional[Path] = None,
) -> Optional[Path]:
    """
    生成生产监控分析报告

    Args:
        monitoring_data: SkyWalking 监控数据
        intelligent_analysis: 智能分析结果
        start_time: 监控开始时间
        end_time: 监控结束时间
        output_path: 输出路径（可选）

    Returns:
        生成的报告文件路径
    """
    try:
        # 确定输出路径
        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_dir = Path(__file__).parent.parent / "locust_output" / "reports"
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"production_report_{timestamp}.html"

        # 准备报告数据
        report_data = _prepare_report_data(
            monitoring_data, intelligent_analysis, start_time, end_time
        )

        # 生成 HTML
        html_content = _generate_html(report_data)

        # 写入文件
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        logger.info(f"✅ 生产监控报告已生成: {output_path}")
        return output_path

    except Exception as e:
        logger.error(f"生成生产监控报告失败: {e}", exc_info=True)
        return None


def _prepare_report_data(
    monitoring_data: Dict[str, Any],
    intelligent_analysis: Optional[Dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
) -> Dict[str, Any]:
    """准备报告数据"""
    services = monitoring_data.get("services", [])
    jvm_metrics = monitoring_data.get("jvm_metrics", {})
    traces = monitoring_data.get("traces", {})

    # 统计概览
    total_services = len(services)

    # 将 JVM 指标合并到服务列表中
    enriched_services = []
    for service in services:
        service_name = service.get("name", "")
        enriched_service = {
            "id": service.get("id", ""),
            "name": service_name,
            "cpu_usage": 0,
            "memory_usage": 0,
            "avg_response_time": 0,
            "throughput": 0,
            "error_rate": 0,
        }

        # 从 JVM 指标获取 CPU 和内存数据
        if service_name in jvm_metrics:
            metrics = jvm_metrics[service_name]

            # CPU 使用率
            cpu_usage = metrics.get("cpu_usage", {})
            if cpu_usage and "avg" in cpu_usage:
                enriched_service["cpu_usage"] = cpu_usage["avg"]

            # 内存使用率（计算百分比）
            heap_memory = metrics.get("heap_memory", {})
            if heap_memory and "avg" in heap_memory and "max" in heap_memory:
                avg_heap = heap_memory["avg"]
                max_heap = heap_memory["max"]
                if max_heap > 0:
                    enriched_service["memory_usage"] = (avg_heap / max_heap) * 100

        enriched_services.append(enriched_service)

    # 计算平均指标
    avg_cpu = _calculate_avg_metric(enriched_services, "cpu_usage")
    avg_memory = _calculate_avg_metric(enriched_services, "memory_usage")

    # 计算平均响应时间（从慢请求追踪）
    slow_traces = traces.get("slow", [])
    if slow_traces:
        durations = [t.get("duration", 0) for t in slow_traces]
        avg_response_time = sum(durations) / len(durations) if durations else 0
    else:
        avg_response_time = 0

    # 吞吐量暂时设为 0（SkyWalking 数据中没有直接的吞吐量指标）
    total_throughput = 0

    # 根据指标判断服务健康状态
    healthy_services = sum(1 for s in enriched_services if _is_service_healthy(s))
    warning_services = sum(1 for s in enriched_services if _is_service_warning(s))
    critical_services = sum(1 for s in enriched_services if _is_service_critical(s))

    return {
        "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S"),
        "end_time": end_time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_hours": (end_time - start_time).total_seconds() / 3600,
        "total_services": total_services,
        "healthy_services": healthy_services,
        "warning_services": warning_services,
        "critical_services": critical_services,
        "avg_cpu": avg_cpu,
        "avg_memory": avg_memory,
        "avg_response_time": avg_response_time,
        "total_throughput": total_throughput,
        "services": enriched_services,  # 使用包含指标的服务列表
        "monitoring_data": monitoring_data,
        "intelligent_analysis": intelligent_analysis,
    }


def _is_service_healthy(service: Dict[str, Any]) -> bool:
    """判断服务是否健康"""
    cpu = service.get("cpu_usage", 0)
    memory = service.get("memory_usage", 0)
    response_time = service.get("avg_response_time", 0)
    error_rate = service.get("error_rate", 0)

    return cpu < 70 and memory < 80 and response_time < 1000 and error_rate < 1


def _is_service_warning(service: Dict[str, Any]) -> bool:
    """判断服务是否处于警告状态"""
    if _is_service_healthy(service):
        return False
    if _is_service_critical(service):
        return False
    return True


def _is_service_critical(service: Dict[str, Any]) -> bool:
    """判断服务是否处于危险状态"""
    cpu = service.get("cpu_usage", 0)
    memory = service.get("memory_usage", 0)
    response_time = service.get("avg_response_time", 0)
    error_rate = service.get("error_rate", 0)

    return cpu >= 90 or memory >= 95 or response_time >= 3000 or error_rate >= 5


def _calculate_avg_metric(services: list, metric_key: str) -> float:
    """计算平均指标"""
    values = [s.get(metric_key, 0) for s in services if metric_key in s]
    return sum(values) / len(values) if values else 0


def _generate_html(data: Dict[str, Any]) -> str:
    """生成 HTML 报告"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 准备 JSON 数据
    # 将 monitoring_data 转换为与 beauty_report 兼容的格式
    monitoring_data = data.get("monitoring_data", {})
    skywalking_data = {
        "services": {
            "list": monitoring_data.get("services", [])
        },
        "alarms": {
            "msgs": monitoring_data.get("alarms", [])
        },
        "traces": monitoring_data.get("traces", []),
        "databases": monitoring_data.get("databases", []),
        "topology": monitoring_data.get("topology", {}),
        "jvm_metrics": monitoring_data.get("jvm_metrics", {}),
        "slow_sqls": monitoring_data.get("slow_sqls", [])
    }

    monitoring_json = json.dumps(skywalking_data, ensure_ascii=False)
    intelligent_json = json.dumps(data.get("intelligent_analysis", {}), ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>生产监控分析报告</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://cdn.jsdelivr.net/npm/font-awesome@4.7.0/css/font-awesome.min.css" rel="stylesheet">
<style>
  body{{font-family:'Segoe UI',system-ui,sans-serif}}
  .tab-btn{{transition:all .2s}}
  .tab-btn.active{{background:#1d4ed8;color:#fff;border-color:#1d4ed8}}
  .tab-pane{{display:none}}.tab-pane.active{{display:block}}
  .stat-card{{transition:transform .15s,box-shadow .15s}}
  .stat-card:hover{{transform:translateY(-2px);box-shadow:0 6px 20px rgba(0,0,0,.1)}}
  .status-healthy{{background:#dcfce7;color:#16a34a}}
  .status-warning{{background:#fef9c3;color:#b45309}}
  .status-critical{{background:#fee2e2;color:#dc2626}}
  tr:hover td{{background:#f8faff}}
  th{{position:sticky;top:0;background:#f9fafb;z-index:1}}
</style>
</head>
<body class="bg-gray-50 min-h-screen">
<div class="max-w-7xl mx-auto py-6 px-4">

  <!-- 标题 -->
  <div class="text-center mb-6">
    <h1 class="text-3xl font-bold text-green-700">
      <i class="fa fa-heartbeat mr-2"></i>生产监控分析报告
    </h1>
    <p class="text-gray-400 mt-1 text-sm">生成时间：{now}</p>
    <p class="text-gray-500 mt-2 text-sm">
      <i class="fa fa-clock-o mr-1"></i>
      监控时间范围：{data['start_time']} ~ {data['end_time']}
      (共 {data['duration_hours']:.1f} 小时)
    </p>
  </div>

  <!-- Tab 导航 -->
  <div class="flex gap-2 mb-6 border-b border-gray-200 pb-0">
    <button class="tab-btn active px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium" onclick="switchTab('overview')">
      <i class="fa fa-dashboard mr-1"></i>监控概览
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('intelligent')" id="intelligent-tab-btn">
      <i class="fa fa-magic mr-1"></i>智能分析
    </button>
    <button class="tab-btn px-5 py-2.5 rounded-t-lg border border-b-0 text-sm font-medium bg-white text-gray-600" onclick="switchTab('monitor')" id="monitor-tab-btn">
      <i class="fa fa-server mr-1"></i>服务监控
    </button>
  </div>

  <!-- Tab 1: 监控概览 -->
  <div id="tab-overview" class="tab-pane active">
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
      <div class="bg-white p-5 rounded-xl shadow-sm stat-card">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-gray-400 text-xs mb-1">服务总数</p>
            <p class="text-2xl font-bold text-blue-600">{data['total_services']}</p>
          </div>
          <i class="fa fa-server text-3xl text-blue-200"></i>
        </div>
      </div>
      <div class="bg-white p-5 rounded-xl shadow-sm stat-card">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-gray-400 text-xs mb-1">健康服务</p>
            <p class="text-2xl font-bold text-green-600">{data['healthy_services']}</p>
          </div>
          <i class="fa fa-check-circle text-3xl text-green-200"></i>
        </div>
      </div>
      <div class="bg-white p-5 rounded-xl shadow-sm stat-card">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-gray-400 text-xs mb-1">警告服务</p>
            <p class="text-2xl font-bold text-yellow-600">{data['warning_services']}</p>
          </div>
          <i class="fa fa-exclamation-triangle text-3xl text-yellow-200"></i>
        </div>
      </div>
      <div class="bg-white p-5 rounded-xl shadow-sm stat-card">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-gray-400 text-xs mb-1">危险服务</p>
            <p class="text-2xl font-bold text-red-600">{data['critical_services']}</p>
          </div>
          <i class="fa fa-times-circle text-3xl text-red-200"></i>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
      <div class="bg-gradient-to-br from-blue-50 to-blue-100 p-5 rounded-xl shadow-sm">
        <p class="text-gray-600 text-xs mb-2"><i class="fa fa-microchip mr-1"></i>平均 CPU 使用率</p>
        <p class="text-2xl font-bold text-blue-700">{data['avg_cpu']:.1f}%</p>
      </div>
      <div class="bg-gradient-to-br from-purple-50 to-purple-100 p-5 rounded-xl shadow-sm">
        <p class="text-gray-600 text-xs mb-2"><i class="fa fa-database mr-1"></i>平均内存使用率</p>
        <p class="text-2xl font-bold text-purple-700">{data['avg_memory']:.1f}%</p>
      </div>
      <div class="bg-gradient-to-br from-green-50 to-green-100 p-5 rounded-xl shadow-sm">
        <p class="text-gray-600 text-xs mb-2"><i class="fa fa-clock-o mr-1"></i>平均响应时间</p>
        <p class="text-2xl font-bold text-green-700">{data['avg_response_time']:.0f} ms</p>
      </div>
      <div class="bg-gradient-to-br from-orange-50 to-orange-100 p-5 rounded-xl shadow-sm">
        <p class="text-gray-600 text-xs mb-2"><i class="fa fa-tachometer mr-1"></i>总吞吐量</p>
        <p class="text-2xl font-bold text-orange-700">{data['total_throughput']:.0f} req/s</p>
      </div>
    </div>

    <div class="bg-white p-5 rounded-xl shadow-sm">
      <h3 class="font-semibold text-gray-700 mb-4"><i class="fa fa-list mr-1 text-blue-500"></i>服务详情</h3>
      {_generate_services_table(data["services"])}
    </div>
  </div>

  <!-- Tab 2: 智能分析 -->
  <div id="tab-intelligent" class="tab-pane"></div>

  <!-- Tab 3: 服务监控 -->
  <div id="tab-monitor" class="tab-pane"></div>

</div>

<script>
// 数据注入
const skywalkingData = {monitoring_json};
const intelligentData = {intelligent_json};

// Tab 切换
function switchTab(name) {{
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => {{
    b.classList.remove('active');
    b.classList.add('bg-white','text-gray-600');
  }});
  document.getElementById('tab-' + name).classList.add('active');
  const btns = document.querySelectorAll('.tab-btn');
  const idx = ['overview','intelligent','monitor'].indexOf(name);
  if (idx >= 0) {{
    btns[idx].classList.add('active');
    btns[idx].classList.remove('bg-white','text-gray-600');
  }}
}}

// 渲染智能分析（与 beauty_report 完全一致）
if (intelligentData && intelligentData.health_score !== undefined) {{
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
                stroke="${{id.health_score >= 80 ? '#10b981' : id.health_score >= 60 ? '#f59e0b' : '#ef4444'}}"
                stroke-width="8" fill="none"
                stroke-dasharray="${{2 * Math.PI * 40}}"
                stroke-dashoffset="${{2 * Math.PI * 40 * (1 - id.health_score / 100)}}"
                stroke-linecap="round" />
            </svg>
            <div class="absolute inset-0 flex items-center justify-center">
              <span class="text-3xl font-bold ${{id.health_score >= 80 ? 'text-green-600' : id.health_score >= 60 ? 'text-orange-600' : 'text-red-600'}}">
                ${{id.health_score}}
              </span>
            </div>
          </div>
          <p class="text-xs text-gray-500 mt-2">
            ${{id.health_score >= 80 ? '健康' : id.health_score >= 60 ? '一般' : '需要关注'}}
          </p>
        </div>
      </div>
    </div>

    <!-- 摘要信息 -->
    <div class="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-red-500">
        <p class="text-xs text-gray-400 mb-1">严重问题</p>
        <p class="text-2xl font-bold ${{id.summary.critical_issues > 0 ? 'text-red-600' : 'text-green-600'}}">
          ${{id.summary.critical_issues || 0}}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-orange-500">
        <p class="text-xs text-gray-400 mb-1">高风险问题</p>
        <p class="text-2xl font-bold ${{id.summary.high_issues > 0 ? 'text-orange-600' : 'text-green-600'}}">
          ${{id.summary.high_issues || 0}}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-yellow-500">
        <p class="text-xs text-gray-400 mb-1">中风险问题</p>
        <p class="text-2xl font-bold ${{id.summary.medium_issues > 0 ? 'text-yellow-600' : 'text-green-600'}}">
          ${{id.summary.medium_issues || 0}}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-blue-500">
        <p class="text-xs text-gray-400 mb-1">低风险问题</p>
        <p class="text-2xl font-bold text-blue-600">
          ${{id.summary.low_issues || 0}}
        </p>
      </div>
      <div class="bg-white p-4 rounded-xl shadow-sm border-l-4 border-purple-500">
        <p class="text-xs text-gray-400 mb-1">总瓶颈数</p>
        <p class="text-2xl font-bold text-purple-600">
          ${{id.summary.total_bottlenecks || 0}}
        </p>
      </div>
    </div>
  `;

  // 瓶颈列表
  if (id.bottlenecks && id.bottlenecks.length > 0) {{
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-exclamation-triangle mr-1 text-red-500"></i>
          检测到的性能瓶颈 (${{id.bottlenecks.length}})
        </h3>
        <div class="space-y-3">
    `;

    const severityConfig = {{
      'critical': {{ icon: '🔴', color: 'border-red-500 bg-red-50', textColor: 'text-red-700', label: '严重' }},
      'high': {{ icon: '🟠', color: 'border-orange-500 bg-orange-50', textColor: 'text-orange-700', label: '高' }},
      'medium': {{ icon: '🟡', color: 'border-yellow-500 bg-yellow-50', textColor: 'text-yellow-700', label: '中' }},
      'low': {{ icon: '🔵', color: 'border-blue-500 bg-blue-50', textColor: 'text-blue-700', label: '低' }}
    }};

    const typeLabels = {{
      'slow_api': '慢接口',
      'high_error_rate': '高错误率',
      'resource_bottleneck': '资源瓶颈',
      'database_slow': '数据库慢查询',
      'service_degradation': '服务降级',
      'memory_leak': '内存泄漏',
      'cpu_high': 'CPU过高',
      'connection_pool': '连接池问题'
    }};

    id.bottlenecks.forEach((bottleneck, idx) => {{
      const config = severityConfig[bottleneck.severity] || severityConfig['medium'];
      const typeLabel = typeLabels[bottleneck.type] || bottleneck.type;

      html += `
        <div class="border-l-4 ${{config.color}} p-4 rounded">
          <div class="flex items-start justify-between mb-2">
            <div class="flex items-center gap-2">
              <span class="text-xl">${{config.icon}}</span>
              <div>
                <span class="font-semibold ${{config.textColor}}">${{typeLabel}}</span>
                <span class="ml-2 px-2 py-0.5 bg-white rounded text-xs ${{config.textColor}}">
                  ${{config.label}}风险
                </span>
              </div>
            </div>
          </div>

          <div class="ml-7">
            <p class="text-sm text-gray-700 mb-2">
              <strong>目标：</strong>${{bottleneck.target}}
            </p>

            ${{bottleneck.evidence && bottleneck.evidence.length > 0 ? `
              <div class="text-xs text-gray-600 mb-2">
                <strong>证据：</strong>
                <ul class="list-disc list-inside mt-1 space-y-1">
                  ${{bottleneck.evidence.map(e => `<li>${{e}}</li>`).join('')}}
                </ul>
              </div>
            ` : ''}}

            ${{bottleneck.suggestion ? `
              <div class="mt-2 bg-blue-50 border-l-2 border-blue-400 px-3 py-2 rounded text-xs">
                <i class="fa fa-lightbulb-o mr-1 text-blue-600"></i>
                <strong class="text-blue-700">优化建议：</strong>
                <span class="text-gray-700">${{bottleneck.suggestion}}</span>
              </div>
            ` : ''}}

            ${{bottleneck.metrics && Object.keys(bottleneck.metrics).length > 0 ? `
              <details class="mt-2">
                <summary class="text-xs text-gray-500 cursor-pointer hover:text-gray-700">
                  查看详细指标
                </summary>
                <div class="mt-2 bg-gray-50 p-2 rounded text-xs font-mono">
                  ${{Object.entries(bottleneck.metrics).map(([k, v]) =>
                    `<div class="flex justify-between py-1 border-b border-gray-200">
                      <span class="text-gray-600">${{k}}:</span>
                      <span class="text-gray-800 font-semibold">${{typeof v === 'number' ? v.toFixed(2) : v}}</span>
                    </div>`
                  ).join('')}}
                </div>
              </details>
            ` : ''}}
          </div>
        </div>
      `;
    }});

    html += `</div></div>`;
  }} else {{
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <div class="text-center py-8">
          <i class="fa fa-check-circle text-6xl text-green-400 mb-3"></i>
          <p class="text-lg font-semibold text-gray-700">未检测到性能瓶颈</p>
          <p class="text-sm text-gray-500 mt-2">系统运行良好</p>
        </div>
      </div>
    `;
  }}

  // 优化建议
  if (id.suggestions && id.suggestions.length > 0) {{
    html += `
      <div class="bg-white p-6 rounded-xl shadow-sm mb-6">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-lightbulb-o mr-1 text-yellow-500"></i>
          智能优化建议 (${{id.suggestions.length}})
        </h3>
        <div class="space-y-3">
    `;

    id.suggestions.forEach((sugg, idx) => {{
      const severityConfig = {{
        'critical': {{ color: 'bg-red-50 border-red-200', icon: 'fa-exclamation-circle text-red-500' }},
        'high': {{ color: 'bg-orange-50 border-orange-200', icon: 'fa-warning text-orange-500' }},
        'medium': {{ color: 'bg-yellow-50 border-yellow-200', icon: 'fa-info-circle text-yellow-500' }},
        'low': {{ color: 'bg-blue-50 border-blue-200', icon: 'fa-info text-blue-500' }}
      }};
      const config = severityConfig[sugg.severity] || severityConfig['medium'];

      html += `
        <div class="border ${{config.color}} p-4 rounded-lg">
          <div class="flex items-start gap-3">
            <i class="fa ${{config.icon}} mt-1"></i>
            <div class="flex-1">
              <div class="flex items-center gap-2 mb-2">
                <span class="font-semibold text-gray-700">${{sugg.target}}</span>
                <span class="px-2 py-0.5 bg-white rounded text-xs text-gray-600">
                  ${{sugg.type}}
                </span>
              </div>
              <p class="text-sm text-gray-700">${{sugg.suggestion}}</p>
            </div>
          </div>
        </div>
      `;
    }});

    html += `</div></div>`;
  }}

  // 基线对比（如果有）
  if (id.baseline_comparison) {{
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
            <p class="font-semibold text-gray-700 text-sm">${{bc.baseline_name || bc.baseline_id}}</p>
          </div>
          <div class="text-center p-3 ${{bc.passed ? 'bg-green-50' : 'bg-red-50'}} rounded">
            <p class="text-xs text-gray-500 mb-1">验证结果</p>
            <p class="font-semibold ${{bc.passed ? 'text-green-600' : 'text-red-600'}}">
              ${{bc.passed ? '✓ 通过' : '✗ 未通过'}}
            </p>
          </div>
          <div class="text-center p-3 bg-gray-50 rounded">
            <p class="text-xs text-gray-500 mb-1">性能退化接口</p>
            <p class="font-semibold text-red-600">${{bc.degraded_apis ? bc.degraded_apis.length : 0}}</p>
          </div>
          <div class="text-center p-3 bg-gray-50 rounded">
            <p class="text-xs text-gray-500 mb-1">性能提升接口</p>
            <p class="font-semibold text-green-600">${{bc.improved_apis ? bc.improved_apis.length : 0}}</p>
          </div>
        </div>
        ${{bc.issues && bc.issues.length > 0 ? `
          <div class="mt-4">
            <p class="text-xs font-semibold text-gray-600 mb-2">对比问题 (${{bc.issues.length}})</p>
            <div class="space-y-2">
              ${{bc.issues.slice(0, 5).map(issue => `
                <div class="text-xs p-2 bg-gray-50 rounded border-l-2 ${{issue.level === 'error' ? 'border-red-500' : 'border-yellow-500'}}">
                  <span class="font-medium">${{issue.api_name || '整体'}}:</span>
                  <span class="text-gray-600">${{issue.message}}</span>
                </div>
              `).join('')}}
              ${{bc.issues.length > 5 ? `<p class="text-xs text-gray-400 text-center">... 还有 ${{bc.issues.length - 5}} 个问题</p>` : ''}}
            </div>
          </div>
        ` : ''}}
      </div>
    `;
  }}

  document.getElementById('tab-intelligent').innerHTML = html;
}}

// 渲染服务监控（与 beauty_report 完全一致）
if (skywalkingData) {{
  const monitorContent = document.getElementById('tab-monitor');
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
        <div class="text-2xl font-bold text-blue-700">${{serviceCount}}</div>
      </div>
      <div class="bg-gradient-to-br from-red-50 to-red-100 border border-red-200 rounded-lg p-4">
        <div class="text-xs text-red-600 mb-1">告警数量</div>
        <div class="text-2xl font-bold text-red-700">${{alarmCount}}</div>
      </div>
      <div class="bg-gradient-to-br from-green-50 to-green-100 border border-green-200 rounded-lg p-4">
        <div class="text-xs text-green-600 mb-1">数据库</div>
        <div class="text-2xl font-bold text-green-700">${{dbCount}}</div>
      </div>
      <div class="bg-gradient-to-br from-purple-50 to-purple-100 border border-purple-200 rounded-lg p-4">
        <div class="text-xs text-purple-600 mb-1">调用链</div>
        <div class="text-2xl font-bold text-purple-700">${{traceCount}}</div>
      </div>
    </div>
  `;

  // ── JVM 监控 ──
  if (skywalkingData.jvm_metrics) {{
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-heartbeat mr-1 text-red-500"></i>JVM 监控指标
        </h3>
        <div class="space-y-6">
    `;

    Object.keys(skywalkingData.jvm_metrics).forEach(serviceName => {{
      const jvmData = skywalkingData.jvm_metrics[serviceName];

      html += `
        <div class="border-l-4 border-blue-500 pl-4">
          <h4 class="font-medium text-gray-800 mb-3">${{serviceName}}</h4>
          <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
      `;

      // 堆内存
      if (jvmData.heap_memory) {{
        const avgMB = (jvmData.heap_memory.avg / (1024 * 1024)).toFixed(1);
        const maxMB = (jvmData.heap_memory.max / (1024 * 1024)).toFixed(1);
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">堆内存</div>
            <div class="text-lg font-semibold text-gray-800">${{avgMB}} MB</div>
            <div class="text-xs text-gray-400">最大: ${{maxMB}} MB</div>
          </div>
        `;
      }}

      // CPU 使用率
      if (jvmData.cpu_usage) {{
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">CPU 使用率</div>
            <div class="text-lg font-semibold text-gray-800">${{jvmData.cpu_usage.avg.toFixed(2)}}%</div>
            <div class="text-xs text-gray-400">最大: ${{jvmData.cpu_usage.max.toFixed(2)}}%</div>
          </div>
        `;
      }}

      // GC 耗时
      if (jvmData.gc_time) {{
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">GC 耗时</div>
            <div class="text-lg font-semibold text-gray-800">${{jvmData.gc_time.avg.toFixed(1)}} ms</div>
            <div class="text-xs text-gray-400">最大: ${{jvmData.gc_time.max.toFixed(1)}} ms</div>
          </div>
        `;
      }}

      // 线程数
      if (jvmData.thread_count) {{
        html += `
          <div class="bg-gray-50 rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-1">线程数</div>
            <div class="text-lg font-semibold text-gray-800">${{Math.round(jvmData.thread_count.avg)}}</div>
            <div class="text-xs text-gray-400">最大: ${{Math.round(jvmData.thread_count.max)}}</div>
          </div>
        `;
      }}

      html += `
          </div>
        </div>
      `;
    }});

    html += `
        </div>
      </div>
    `;
  }}

  // ── 告警信息 ──
  if (skywalkingData.alarms && skywalkingData.alarms.msgs && skywalkingData.alarms.msgs.length > 0) {{
    const alarms = skywalkingData.alarms.msgs.slice(0, 10); // 只显示前10条
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-exclamation-triangle mr-1 text-red-500"></i>告警信息 (最近 ${{alarms.length}} 条)
        </h3>
        <div class="space-y-2">
    `;

    alarms.forEach((alarm, idx) => {{
      const time = new Date(alarm.startTime).toLocaleString();
      html += `
        <div class="border-l-4 border-red-500 bg-red-50 p-3 rounded">
          <div class="flex justify-between items-start mb-1">
            <span class="text-xs font-medium text-red-700">${{alarm.scope}}</span>
            <span class="text-xs text-gray-500">${{time}}</span>
          </div>
          <div class="text-sm text-gray-700">${{alarm.message}}</div>
        </div>
      `;
    }});

    html += `
        </div>
      </div>
    `;
  }}

  // ── 慢请求追踪 ──
  if (skywalkingData.traces && skywalkingData.traces.slow_traces && skywalkingData.traces.slow_traces.length > 0) {{
    const slowTraces = skywalkingData.traces.slow_traces.slice(0, 10);
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-clock-o mr-1 text-orange-500"></i>慢请求追踪 (Top ${{slowTraces.length}})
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

    slowTraces.forEach((trace, idx) => {{
      const duration = trace.duration || 0;
      const durationClass = duration > 10000 ? 'text-red-600 font-semibold' : duration > 5000 ? 'text-orange-600' : '';
      const statusBadge = trace.isError ? '<span class="badge-fail px-2 py-1 rounded text-xs">错误</span>' : '<span class="badge-ok px-2 py-1 rounded text-xs">正常</span>';
      const time = new Date(parseInt(trace.start)).toLocaleTimeString();

      html += `
        <tr class="border-t border-gray-100 hover:bg-gray-50">
          <td class="px-3 py-2">${{idx + 1}}</td>
          <td class="px-3 py-2 font-mono text-xs">${{trace.endpointName || 'N/A'}}</td>
          <td class="px-3 py-2 text-right ${{durationClass}}">${{duration}}</td>
          <td class="px-3 py-2 text-center">${{statusBadge}}</td>
          <td class="px-3 py-2">${{time}}</td>
        </tr>
      `;
    }});

    html += `
            </tbody>
          </table>
        </div>
      </div>
    `;
  }}

  // ── 错误请求追踪 ──
  if (skywalkingData.traces && skywalkingData.traces.error_traces && skywalkingData.traces.error_traces.length > 0) {{
    const errorTraces = skywalkingData.traces.error_traces.slice(0, 10);
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-times-circle mr-1 text-red-500"></i>错误请求追踪 (最近 ${{errorTraces.length}} 条)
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

    errorTraces.forEach((trace, idx) => {{
      const time = new Date(parseInt(trace.start)).toLocaleTimeString();
      html += `
        <tr class="border-t border-gray-100 hover:bg-gray-50 bg-red-50">
          <td class="px-3 py-2">${{idx + 1}}</td>
          <td class="px-3 py-2 font-mono text-xs">${{trace.endpointName || 'N/A'}}</td>
          <td class="px-3 py-2 text-right">${{trace.duration || 0}}</td>
          <td class="px-3 py-2">${{time}}</td>
        </tr>
      `;
    }});

    html += `
            </tbody>
          </table>
        </div>
      </div>
    `;
  }}

  // ── 数据库连接 ──
  if (skywalkingData.databases && skywalkingData.databases.length > 0) {{
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-database mr-1 text-green-500"></i>数据库连接 (${{skywalkingData.databases.length}} 个)
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
    `;

    skywalkingData.databases.forEach((db, idx) => {{
      const dbType = db.name.includes(':3306') ? 'MySQL' : db.name.includes(':9200') ? 'ElasticSearch' : 'Database';
      const icon = dbType === 'MySQL' ? 'fa-database' : dbType === 'ElasticSearch' ? 'fa-search' : 'fa-server';

      html += `
        <div class="border rounded-lg p-3 hover:shadow-md transition-shadow">
          <div class="flex items-center mb-2">
            <i class="fa ${{icon}} text-green-600 mr-2"></i>
            <span class="font-medium text-gray-800">${{dbType}}</span>
          </div>
          <div class="text-xs text-gray-600 font-mono">${{db.name}}</div>
        </div>
      `;
    }});

    html += `
        </div>
      </div>
    `;
  }}

  // ── 慢SQL检测 ──
  if (skywalkingData.slow_sqls && skywalkingData.slow_sqls.length > 0) {{
    const slowSQLs = skywalkingData.slow_sqls.slice(0, 20); // Top 20
    html += `
      <div class="bg-white p-5 rounded-xl shadow-sm">
        <h3 class="font-semibold text-gray-700 mb-4 text-sm">
          <i class="fa fa-database mr-1 text-red-500"></i>慢SQL检测 (Top ${{slowSQLs.length}})
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-600">
              <tr>
                <th class="px-3 py-2 text-left">#</th>
                <th class="px-3 py-2 text-left">服务名称</th>
                <th class="px-3 py-2 text-left">SQL语句</th>
                <th class="px-3 py-2 text-right">延迟 (ms)</th>
                <th class="px-3 py-2 text-left">Trace ID</th>
              </tr>
            </thead>
            <tbody class="text-gray-700">
    `;

    slowSQLs.forEach((sql, idx) => {{
      const latency = sql.latency || 0;
      const latencyClass = latency > 5000 ? 'text-red-600 font-semibold' :
                          latency > 2000 ? 'text-orange-600 font-semibold' :
                          'text-yellow-600';
      const statement = sql.statement || 'N/A';
      const displayStatement = statement.length > 80 ? statement.substring(0, 80) + '...' : statement;
      const serviceName = sql.service_name || 'unknown';
      const traceId = sql.traceId || 'N/A';

      html += `
        <tr class="border-t border-gray-100 hover:bg-gray-50">
          <td class="px-3 py-2">${{idx + 1}}</td>
          <td class="px-3 py-2 font-medium">${{serviceName}}</td>
          <td class="px-3 py-2 font-mono text-xs" title="${{statement}}">${{displayStatement}}</td>
          <td class="px-3 py-2 text-right ${{latencyClass}}">${{latency}}</td>
          <td class="px-3 py-2 font-mono text-xs">${{traceId.substring(0, 16)}}...</td>
        </tr>
      `;
    }});

    html += `
            </tbody>
          </table>
        </div>
      </div>
    `;
  }}

  // ── 服务拓扑 ──
  if (skywalkingData.topology) {{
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
              <div class="text-2xl font-bold text-blue-700">${{nodeCount}}</div>
            </div>
            <div>
              <div class="text-xs text-gray-600 mb-1">调用关系</div>
              <div class="text-2xl font-bold text-purple-700">${{callCount}}</div>
            </div>
          </div>
          <div class="text-xs text-gray-500 mt-3">
            <i class="fa fa-info-circle mr-1"></i>详细拓扑图请访问 SkyWalking UI
          </div>
        </div>
      </div>
    `;
  }}

  html += '</div>';
  monitorContent.innerHTML = html;
}} else {{
  document.getElementById('tab-monitor').innerHTML = '<div class="text-center text-gray-400 py-20">暂无服务监控数据</div>';
}}
</script>

</body>
</html>"""

    return html


def _generate_services_table(services: list) -> str:
    """生成服务列表表格"""
    if not services:
        return '<p class="text-gray-400 text-sm">暂无服务数据</p>'

    rows = []
    for service in services:
        name = service.get("name", "Unknown")
        cpu = service.get("cpu_usage", 0)
        memory = service.get("memory_usage", 0)
        response_time = service.get("avg_response_time", 0)
        throughput = service.get("throughput", 0)
        error_rate = service.get("error_rate", 0)

        # 判断状态
        if _is_service_critical(service):
            status = (
                '<span class="status-critical px-2 py-1 rounded text-xs font-medium">危险</span>'
            )
        elif _is_service_warning(service):
            status = (
                '<span class="status-warning px-2 py-1 rounded text-xs font-medium">警告</span>'
            )
        else:
            status = (
                '<span class="status-healthy px-2 py-1 rounded text-xs font-medium">健康</span>'
            )

        # CPU 颜色
        cpu_color = (
            "text-red-600" if cpu >= 90 else "text-yellow-600" if cpu >= 70 else "text-green-600"
        )
        # 内存颜色
        mem_color = (
            "text-red-600"
            if memory >= 95
            else "text-yellow-600" if memory >= 80 else "text-green-600"
        )
        # 响应时间颜色
        rt_color = (
            "text-red-600"
            if response_time >= 3000
            else "text-yellow-600" if response_time >= 1000 else "text-green-600"
        )
        # 错误率颜色
        err_color = (
            "text-red-600"
            if error_rate >= 5
            else "text-yellow-600" if error_rate >= 1 else "text-green-600"
        )

        rows.append(f"""
        <tr>
          <td class="px-4 py-3 text-sm">{name}</td>
          <td class="px-4 py-3 text-sm text-center">{status}</td>
          <td class="px-4 py-3 text-sm text-center {cpu_color} font-medium">{cpu:.1f}%</td>
          <td class="px-4 py-3 text-sm text-center {mem_color} font-medium">{memory:.1f}%</td>
          <td class="px-4 py-3 text-sm text-center {rt_color} font-medium">{response_time:.0f} ms</td>
          <td class="px-4 py-3 text-sm text-center">{throughput:.1f}</td>
          <td class="px-4 py-3 text-sm text-center {err_color} font-medium">{error_rate:.2f}%</td>
        </tr>
        """)

    table_html = f"""
    <div class="overflow-x-auto">
      <table class="w-full text-left">
        <thead>
          <tr class="border-b border-gray-200">
            <th class="px-4 py-3 text-xs font-semibold text-gray-600">服务名称</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">状态</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">CPU</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">内存</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">响应时间</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">吞吐量</th>
            <th class="px-4 py-3 text-xs font-semibold text-gray-600 text-center">错误率</th>
          </tr>
        </thead>
        <tbody>
          {''.join(rows)}
        </tbody>
      </table>
    </div>
    """

    return table_html

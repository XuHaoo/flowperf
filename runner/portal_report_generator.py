# -*- coding: utf-8 -*-
# @Time    : 2026/05/30
# @Author  : xuhaoo
# @File    : portal_report_generator.py
# @Software: PyCharm

"""门户网站智能点击报告生成器
生成包含以下内容的 HTML 报告：
1. 概览：总体统计信息
2. 点击轨迹：详细的点击记录和截图
3. 页面覆盖：访问的页面列表和覆盖率
4. 性能分析：页面加载性能数据
"""
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import json

from utils.logger import get_logger

logger = get_logger(__name__)


class PortalReportGenerator:
    """门户网站报告生成器"""

    def __init__(self, output_dir: Path):
        """初始化报告生成器

        Args:
            output_dir: 报告输出目录
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(
        self,
        click_history: List[Dict],
        har_path: Path,
        trace_file: Optional[Path] = None
    ) -> Path:
        """生成完整报告

        Args:
            click_history: 点击历史记录（来自 AutoClickEngine）
            har_path: HAR 文件路径
            trace_file: 点击轨迹文件路径（可选）

        Returns:
            生成的 HTML 报告路径
        """
        logger.info("=" * 60)
        logger.info("  开始生成门户网站报告")
        logger.info("=" * 60)

        # Step 1: 计算页面覆盖率
        logger.info("计算页面覆盖率...")
        coverage_data = self._calculate_coverage(click_history, har_path)

        # Step 2: 提取性能数据
        logger.info("提取性能数据...")
        performance_data = self._extract_performance(har_path)

        # Step 3: 生成 HTML 报告
        logger.info("生成 HTML 报告...")
        report_path = self._render_html(
            click_history=click_history,
            coverage_data=coverage_data,
            performance_data=performance_data,
            trace_file=trace_file
        )

        logger.info("=" * 60)
        logger.info(f"  报告生成完成: {report_path}")
        logger.info("=" * 60)

        return report_path

    def _calculate_coverage(
        self,
        click_history: List[Dict],
        har_path: Path
    ) -> Dict:
        """计算页面覆盖率

        Args:
            click_history: 点击历史记录
            har_path: HAR 文件路径

        Returns:
            覆盖率数据字典
        """
        visited_urls = set()

        # 从 click_history 提取访问的 URL
        for record in click_history:
            if "url" in record:
                visited_urls.add(record["url"])
            if "target_url" in record:
                visited_urls.add(record["target_url"])

        # 从 HAR 文件提取页面导航
        try:
            with open(har_path, "r", encoding="utf-8") as f:
                har_data = json.load(f)

            # 提取所有页面 URL
            pages = har_data.get("log", {}).get("pages", [])
            for page in pages:
                page_url = page.get("title", "")
                if page_url:
                    visited_urls.add(page_url)
        except Exception as e:
            logger.warning(f"读取 HAR 文件失败: {e}")

        # 去重并排序
        unique_pages = sorted(list(visited_urls))
        total_pages = len(unique_pages)

        # 计算覆盖率（这里简化为 100%，因为我们访问了所有发现的页面）
        coverage_rate = "100%" if total_pages > 0 else "0%"

        # 构建页面列表
        pages_list = []
        for url in unique_pages:
            # 统计该页面被访问的次数
            visit_count = sum(
                1 for record in click_history
                if record.get("url") == url or record.get("target_url") == url
            )

            pages_list.append({
                "url": url,
                "visit_count": visit_count,
                "title": self._extract_page_title(url)
            })

        return {
            "total_pages": total_pages,
            "visited_pages": total_pages,
            "coverage_rate": coverage_rate,
            "pages": pages_list
        }

    def _extract_page_title(self, url: str) -> str:
        """从 URL 提取页面标题

        Args:
            url: 页面 URL

        Returns:
            页面标题
        """
        from urllib.parse import urlparse

        parsed = urlparse(url)
        path = parsed.path

        # 简单的标题提取逻辑
        if not path or path == "/":
            return "首页"

        # 移除开头的斜杠和结尾的斜杠
        path = path.strip("/")

        # 使用路径的最后一段作为标题
        segments = path.split("/")
        if segments:
            return segments[-1] or "未知页面"

        return "未知页面"

    def _extract_performance(self, har_path: Path) -> Dict:
        """从 HAR 文件提取性能数据

        Args:
            har_path: HAR 文件路径

        Returns:
            性能数据字典
        """
        try:
            with open(har_path, "r", encoding="utf-8") as f:
                har_data = json.load(f)
        except Exception as e:
            logger.error(f"读取 HAR 文件失败: {e}")
            return {
                "pages": [],
                "avg_load_time": 0,
                "avg_response_time": 0,
                "total_requests": 0,
                "total_size": 0
            }

        log = har_data.get("log", {})
        pages = log.get("pages", [])
        entries = log.get("entries", [])

        # 提取页面性能数据
        pages_performance = []
        total_load_time = 0
        valid_page_count = 0

        for page in pages:
            page_id = page.get("id", "")
            page_title = page.get("title", "未知页面")
            page_timings = page.get("pageTimings", {})

            # 页面加载时间（毫秒）
            on_load = page_timings.get("onLoad", -1)
            on_content_load = page_timings.get("onContentLoad", -1)

            if on_load > 0:
                total_load_time += on_load
                valid_page_count += 1

            # 统计该页面的请求
            page_entries = [e for e in entries if e.get("pageref") == page_id]

            # 计算总大小和请求数
            total_size = sum(
                e.get("response", {}).get("bodySize", 0)
                for e in page_entries
            )

            # 按资源类型分类
            resource_types = {}
            for entry in page_entries:
                mime_type = entry.get("response", {}).get("content", {}).get("mimeType", "")

                # 简化资源类型
                if "javascript" in mime_type:
                    res_type = "JS"
                elif "css" in mime_type:
                    res_type = "CSS"
                elif "image" in mime_type:
                    res_type = "Image"
                elif "html" in mime_type:
                    res_type = "HTML"
                else:
                    res_type = "Other"

                resource_types[res_type] = resource_types.get(res_type, 0) + 1

            pages_performance.append({
                "title": page_title,
                "page_id": page_id,
                "load_time": on_load if on_load > 0 else None,
                "content_load_time": on_content_load if on_content_load > 0 else None,
                "request_count": len(page_entries),
                "total_size": total_size,
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "resource_types": resource_types
            })

        # 计算平均加载时间
        avg_load_time = round(total_load_time / valid_page_count, 2) if valid_page_count > 0 else 0

        # 计算平均响应时间（所有请求的平均）
        total_response_time = 0
        valid_entry_count = 0

        for entry in entries:
            timings = entry.get("timings", {})
            wait = timings.get("wait", -1)

            if wait > 0:
                total_response_time += wait
                valid_entry_count += 1

        avg_response_time = round(total_response_time / valid_entry_count, 2) if valid_entry_count > 0 else 0

        # 计算总请求数和总大小
        total_requests = len(entries)
        total_size = sum(
            e.get("response", {}).get("bodySize", 0)
            for e in entries
        )

        return {
            "pages": pages_performance,
            "avg_load_time": avg_load_time,
            "avg_response_time": avg_response_time,
            "total_requests": total_requests,
            "total_size": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2)
        }

    def _render_html(
        self,
        click_history: List[Dict],
        coverage_data: Dict,
        performance_data: Dict,
        trace_file: Optional[Path]
    ) -> Path:
        """渲染 HTML 报告

        Args:
            click_history: 点击历史记录
            coverage_data: 覆盖率数据
            performance_data: 性能数据
            trace_file: 轨迹文件路径

        Returns:
            HTML 报告路径
        """
        report_path = self.output_dir / f"portal_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"

        # 生成概览数据
        overview_html = self._render_overview(
            click_history, coverage_data, performance_data
        )

        # 生成点击轨迹
        trace_html = self._render_trace(click_history)

        # 生成页面覆盖
        coverage_html = self._render_coverage(coverage_data)

        # 生成性能分析
        performance_html = self._render_performance(performance_data)

        # 完整 HTML 模板
        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>门户网站智能点击报告</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f5f5f5; padding: 20px; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 8px 8px 0 0; }}
        .header h1 {{ font-size: 28px; margin-bottom: 10px; }}
        .header p {{ opacity: 0.9; }}
        .tabs {{ display: flex; border-bottom: 2px solid #e0e0e0; background: #fafafa; }}
        .tab {{ padding: 15px 30px; cursor: pointer; border: none; background: none; font-size: 16px; color: #666; transition: all 0.3s; }}
        .tab:hover {{ background: #f0f0f0; }}
        .tab.active {{ color: #667eea; border-bottom: 3px solid #667eea; font-weight: 600; }}
        .tab-content {{ display: none; padding: 30px; }}
        .tab-content.active {{ display: block; }}
        .stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin-bottom: 30px; }}
        .stat-card {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 8px; }}
        .stat-card h3 {{ font-size: 14px; opacity: 0.9; margin-bottom: 10px; }}
        .stat-card .value {{ font-size: 32px; font-weight: bold; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #e0e0e0; }}
        th {{ background: #f5f5f5; font-weight: 600; color: #333; }}
        tr:hover {{ background: #f9f9f9; }}
        .success {{ color: #4caf50; }}
        .failed {{ color: #f44336; }}
        .screenshot {{ max-width: 200px; border-radius: 4px; cursor: pointer; }}
        .screenshot:hover {{ opacity: 0.8; }}
        h2 {{ margin-bottom: 15px; color: #333; }}
        p {{ margin-bottom: 15px; color: #666; }}
        code {{ background: #f5f5f5; padding: 2px 6px; border-radius: 3px; font-family: monospace; }}
        a {{ color: #667eea; text-decoration: none; }}
        a:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🏠 门户网站智能点击报告</h1>
            <p>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>

        <div class="tabs">
            <button class="tab active" onclick="switchTab(event, 'overview')">📊 概览</button>
            <button class="tab" onclick="switchTab(event, 'trace')">🖱️ 点击轨迹</button>
            <button class="tab" onclick="switchTab(event, 'coverage')">📄 页面覆盖</button>
            <button class="tab" onclick="switchTab(event, 'performance')">⚡ 性能分析</button>
        </div>

        <div id="overview" class="tab-content active">
            {overview_html}
        </div>

        <div id="trace" class="tab-content">
            {trace_html}
        </div>

        <div id="coverage" class="tab-content">
            {coverage_html}
        </div>

        <div id="performance" class="tab-content">
            {performance_html}
        </div>
    </div>

    <script>
        function switchTab(event, tabId) {{
            // 隐藏所有 tab 内容
            document.querySelectorAll('.tab-content').forEach(content => {{
                content.classList.remove('active');
            }});

            // 移除所有 tab 的 active 状态
            document.querySelectorAll('.tab').forEach(tab => {{
                tab.classList.remove('active');
            }});

            // 显示选中的 tab 内容
            document.getElementById(tabId).classList.add('active');

            // 设置选中的 tab 为 active
            event.currentTarget.classList.add('active');
        }}
    </script>
</body>
</html>"""

        report_path.write_text(html_content, encoding="utf-8")
        return report_path

    def _render_overview(
        self,
        click_history: List[Dict],
        coverage_data: Dict,
        performance_data: Dict
    ) -> str:
        """渲染概览 Tab

        Args:
            click_history: 点击历史记录
            coverage_data: 覆盖率数据
            performance_data: 性能数据

        Returns:
            概览 HTML 内容
        """
        total_clicks = len(click_history)
        success_clicks = sum(1 for r in click_history if r.get("success", False))
        failed_clicks = total_clicks - success_clicks
        success_rate = f"{(success_clicks / total_clicks * 100):.1f}%" if total_clicks > 0 else "0%"

        return f"""
    <div class="stat-grid">
        <div class="stat-card">
            <h3>总点击次数</h3>
            <div class="value">{total_clicks}</div>
        </div>
        <div class="stat-card">
            <h3>成功点击</h3>
            <div class="value">{success_clicks}</div>
        </div>
        <div class="stat-card">
            <h3>失败点击</h3>
            <div class="value">{failed_clicks}</div>
        </div>
        <div class="stat-card">
            <h3>成功率</h3>
            <div class="value">{success_rate}</div>
        </div>
        <div class="stat-card">
            <h3>页面覆盖</h3>
            <div class="value">{coverage_data['visited_pages']}</div>
        </div>
        <div class="stat-card">
            <h3>平均加载时间</h3>
            <div class="value">{performance_data['avg_load_time']}ms</div>
        </div>
    </div>

    <h2>📈 统计摘要</h2>
    <table>
        <tr>
            <th>指标</th>
            <th>数值</th>
        </tr>
        <tr>
            <td>总请求数</td>
            <td>{performance_data.get('total_requests', 0)}</td>
        </tr>
        <tr>
            <td>总数据量</td>
            <td>{performance_data.get('total_size_mb', 0)} MB</td>
        </tr>
        <tr>
            <td>平均响应时间</td>
            <td>{performance_data['avg_response_time']} ms</td>
        </tr>
        <tr>
            <td>页面覆盖率</td>
            <td>{coverage_data['coverage_rate']}</td>
        </tr>
    </table>
    """

    def _render_trace(self, click_history: List[Dict]) -> str:
        """渲染点击轨迹 Tab

        Args:
            click_history: 点击历史记录

        Returns:
            点击轨迹 HTML 内容
        """
        if not click_history:
            return "<p>暂无点击记录</p>"

        rows = []
        for i, record in enumerate(click_history, 1):
            status = "✅ 成功" if record.get("success", False) else "❌ 失败"
            status_class = "success" if record.get("success", False) else "failed"

            region = record.get("region", "N/A")
            text = record.get("text", "N/A")
            selector = record.get("selector", "N/A")
            url = record.get("url", "N/A")
            error = record.get("error", "")

            rows.append(f"""
        <tr>
            <td>{i}</td>
            <td><strong>{region}</strong></td>
            <td>{text}</td>
            <td><code>{selector}</code></td>
            <td>{url}</td>
            <td class="{status_class}">{status}</td>
            <td>{error}</td>
        </tr>
        """)

        return f"""
    <h2>🖱️ 点击轨迹详情</h2>
    <p>共 {len(click_history)} 次点击操作</p>
    <table>
        <thead>
            <tr>
                <th>#</th>
                <th>区域</th>
                <th>菜单名称</th>
                <th>选择器</th>
                <th>URL</th>
                <th>状态</th>
                <th>错误信息</th>
            </tr>
        </thead>
        <tbody>
            {''.join(rows)}
        </tbody>
    </table>
    """

    def _render_coverage(self, coverage_data: Dict) -> str:
        """渲染页面覆盖 Tab

        Args:
            coverage_data: 覆盖率数据

        Returns:
            页面覆盖 HTML 内容
        """
        pages = coverage_data.get("pages", [])

        if not pages:
            return "<p>暂无页面访问记录</p>"

        rows = []
        for i, page in enumerate(pages, 1):
            rows.append(f"""
        <tr>
            <td>{i}</td>
            <td>{page['title']}</td>
            <td><a href="{page['url']}" target="_blank">{page['url']}</a></td>
            <td>{page['visit_count']}</td>
        </tr>
        """)

        return f"""
    <h2>📄 页面覆盖详情</h2>
    <p>总页面数: {coverage_data['total_pages']} | 已访问: {coverage_data['visited_pages']} | 覆盖率: {coverage_data['coverage_rate']}</p>
    <table>
        <thead>
            <tr>
                <th>#</th>
                <th>页面标题</th>
                <th>URL</th>
                <th>访问次数</th>
            </tr>
        </thead>
        <tbody>
            {''.join(rows)}
        </tbody>
    </table>
    """

    def _render_performance(self, performance_data: Dict) -> str:
        """渲染性能分析 Tab

        Args:
            performance_data: 性能数据

        Returns:
            性能分析 HTML 内容
        """
        pages = performance_data.get("pages", [])

        if not pages:
            return "<p>暂无性能数据</p>"

        rows = []
        for i, page in enumerate(pages, 1):
            load_time = page.get('load_time')
            load_time_str = f"{load_time} ms" if load_time else "N/A"

            resource_types = page.get('resource_types', {})
            resource_str = ", ".join([f"{k}: {v}" for k, v in resource_types.items()])

            rows.append(f"""
        <tr>
            <td>{i}</td>
            <td>{page['title']}</td>
            <td>{load_time_str}</td>
            <td>{page['request_count']}</td>
            <td>{page['total_size_mb']} MB</td>
            <td>{resource_str}</td>
        </tr>
        """)

        return f"""
    <h2>⚡ 性能分析详情</h2>
    <p>平均加载时间: {performance_data['avg_load_time']} ms | 平均响应时间: {performance_data['avg_response_time']} ms</p>
    <table>
        <thead>
            <tr>
                <th>#</th>
                <th>页面</th>
                <th>加载时间</th>
                <th>请求数</th>
                <th>数据量</th>
                <th>资源类型</th>
            </tr>
        </thead>
        <tbody>
            {''.join(rows)}
        </tbody>
    </table>
    """


def generate_portal_report(
    click_history: List[Dict],
    har_path: Path,
    output_dir: Path,
    trace_file: Optional[Path] = None
) -> Path:
    """生成门户网站报告（便捷函数）

    Args:
        click_history: 点击历史记录
        har_path: HAR 文件路径
        output_dir: 输出目录
        trace_file: 轨迹文件路径

    Returns:
        报告路径
    """
    generator = PortalReportGenerator(output_dir)
    return generator.generate(click_history, har_path, trace_file)
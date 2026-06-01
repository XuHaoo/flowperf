# -*- coding: utf-8 -*-
# @Time    : 2026/05/20
# @Author  : xuhaoo
# @File    : suggestion_templates.py
# @Software: PyCharm

"""
优化建议模板库

提供不同场景、不同层级的优化建议模板
"""

# 建议模板库
SUGGESTION_TEMPLATES = {
    "database": {
        "code_level": [
            "添加数据库索引优化查询性能：CREATE INDEX idx_{target}_key ON {target}(key_column);",
            '实现 Redis 缓存减少数据库访问：redis.setex("cache_key", 3600, data)',
            "优化 SQL 查询，添加 LIMIT 限制：SELECT fields FROM table WHERE condition LIMIT 100;",
            "使用批量查询替代 N+1 查询：SELECT * FROM table WHERE id IN (ids)",
            "添加查询结果缓存装饰器：@cache_result(ttl=300)",
        ],
        "solution_level": [
            "检查慢查询日志，识别并优化慢SQL语句",
            "考虑添加缓存层（Redis/Memcached）减少数据库压力",
            "使用数据库连接池优化连接管理，避免频繁建立连接",
            "对热点数据实现读写分离，将读请求分散到从库",
            "考虑数据分片或分表策略，降低单表数据量",
        ],
        "diagnostic_level": [
            "监控数据库连接池使用情况，检查是否存在连接泄漏",
            "检查是否有锁等待或死锁问题，分析锁竞争情况",
            "关注数据库 CPU 和内存使用率，评估资源瓶颈",
            "分析慢查询日志，统计高频慢查询模式",
            "监控数据库 QPS 和响应时间分布，识别峰值时段",
        ],
    },
    "api": {
        "code_level": [
            "添加接口响应缓存：@cache_result(ttl=300)",
            "使用异步并发调用：asyncio.gather(*tasks)",
            "添加接口限流保护：@rate_limit(qps=100)",
            "实现接口响应数据压缩：response.compress()",
            "优化接口返回字段，减少不必要的数据传输",
        ],
        "solution_level": [
            "优化接口业务逻辑，减少不必要的计算和数据处理",
            "考虑使用 CDN 加速静态资源和接口响应",
            "实现接口降级和熔断机制，保护核心服务",
            "对高频接口实现请求合并，减少后端调用",
            "考虑接口异步化，使用消息队列处理耗时操作",
        ],
        "diagnostic_level": [
            "分析接口调用链路，使用 APM 工具定位慢节点",
            "检查是否存在 N+1 查询问题或重复调用",
            "监控接口 QPS、响应时间和错误率分布",
            "分析接口依赖关系，识别关键路径瓶颈",
            "关注接口超时和重试情况，优化超时配置",
        ],
    },
    "resource": {
        "code_level": [
            "使用异步处理减少线程阻塞：@async_task",
            "添加对象缓存避免重复计算：@cache(ttl=3600)",
            "优化循环和算法，使用列表推导式或生成器",
            "实现资源池化，复用昂贵对象：connection_pool",
            "使用懒加载延迟资源初始化：@lazy_property",
        ],
        "solution_level": [
            "优化计算密集型代码，考虑算法优化或并行计算",
            "考虑水平扩容增加服务实例，分散负载",
            "使用消息队列异步处理非实时任务",
            "实现服务降级，在高负载时关闭非核心功能",
            "优化内存使用，避免内存泄漏和大对象占用",
        ],
        "diagnostic_level": [
            "使用性能分析工具（profiler）定位 CPU 热点代码",
            "检查是否有死循环、递归或低效算法",
            "监控 GC（垃圾回收）频率和耗时，优化内存管理",
            "分析线程和协程使用情况，检查是否有资源竞争",
            "监控服务实例的 CPU、内存、网络 IO 使用情况",
        ],
    },
    "network": {
        "code_level": [
            "启用 HTTP/2 或 gRPC 提升传输效率",
            "实现请求批量处理：batch_requests(requests)",
            "添加连接复用和长连接：keep_alive=True",
            "启用响应压缩：gzip_compress=True",
            "优化序列化方式，使用 protobuf 或 msgpack",
        ],
        "solution_level": [
            "优化网络拓扑，减少跨区域或跨机房调用",
            "使用服务网格（Service Mesh）优化服务间通信",
            "实现智能路由，选择最优网络路径",
            "考虑使用边缘节点或 CDN 加速",
            "优化网络配置，调整 TCP 参数和缓冲区大小",
        ],
        "diagnostic_level": [
            "监控网络延迟和丢包率，识别网络质量问题",
            "分析服务间调用链路，定位网络瓶颈节点",
            "检查 DNS 解析时间，优化域名解析",
            "监控带宽使用情况，识别流量峰值",
            "使用网络追踪工具分析请求路径和耗时",
        ],
    },
    "cache": {
        "code_level": [
            "实现多级缓存策略：local_cache + redis_cache",
            "添加缓存预热机制：cache.warm_up(keys)",
            "优化缓存 key 设计，避免热 key 问题",
            "实现缓存更新策略：cache_aside / write_through",
            "添加缓存降级逻辑：fallback_to_db()",
        ],
        "solution_level": [
            "优化缓存过期策略，平衡命中率和数据新鲜度",
            "实现缓存分片，避免单点压力",
            "考虑使用本地缓存减少网络开销",
            "实现缓存穿透和雪崩保护机制",
            "优化缓存容量和淘汰策略（LRU/LFU）",
        ],
        "diagnostic_level": [
            "监控缓存命中率和穿透率，评估缓存效果",
            "分析缓存热 key 分布，识别访问热点",
            "检查缓存过期和淘汰情况，优化 TTL 配置",
            "监控缓存服务的 CPU、内存和网络使用",
            "分析缓存失效模式，识别缓存雪崩风险",
        ],
    },
    "default": {
        "code_level": [
            "添加性能监控埋点，收集详细性能数据",
            "实现异步处理，避免阻塞主流程",
            "优化数据结构和算法，提升执行效率",
            "添加缓存机制，减少重复计算",
            "实现资源池化，复用昂贵资源",
        ],
        "solution_level": [
            "分析性能瓶颈，针对性优化关键路径",
            "考虑架构优化，引入缓存、队列等中间件",
            "实现服务降级和限流，保护系统稳定性",
            "优化资源配置，合理分配 CPU、内存等资源",
            "考虑水平扩展，增加服务实例分散负载",
        ],
        "diagnostic_level": [
            "使用 APM 工具全面监控系统性能",
            "分析调用链路，识别性能瓶颈节点",
            "监控关键指标（响应时间、吞吐量、错误率）",
            "收集和分析性能日志，识别异常模式",
            "定期进行性能测试，建立性能基线",
        ],
    },
}


def get_template(bottleneck_type: str, level: str) -> list:
    """
    获取指定类型和层级的建议模板

    Args:
        bottleneck_type: 瓶颈类型（database/api/resource/network/cache）
        level: 建议层级（code_level/solution_level/diagnostic_level）

    Returns:
        建议模板列表
    """
    templates = SUGGESTION_TEMPLATES.get(bottleneck_type, SUGGESTION_TEMPLATES["default"])
    return templates.get(level, templates.get("diagnostic_level", []))

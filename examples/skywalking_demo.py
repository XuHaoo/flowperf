# -*- coding: utf-8 -*-
# @Time    : 2026/05/26
# @Author  : xuhaoo
# @File    : skywalking_demo.py
# @Software: PyCharm

"""
SkyWalking 监控使用示例
"""
from datetime import datetime, timedelta
from config import settings
from monitor.skywalking_client import SkyWalkingClient, collect_skywalking_metrics


def demo_get_services():
    """获取服务列表示例"""
    print("\n1. 获取服务列表")
    print("-" * 60)

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    # 查询最近 5 分钟的服务
    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=5)

    services = client.get_services(start_time, end_time)

    print(f"找到 {len(services)} 个服务:")
    for svc in services[:10]:  # 只显示前 10 个
        print(f"  - {svc['name']} (ID: {svc['id']})")


def demo_get_endpoints():
    """获取端点列表示例"""
    print("\n2. 获取端点列表")
    print("-" * 60)

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=5)

    # 先获取服务
    services = client.get_services(start_time, end_time)
    if not services:
        print("未找到服务")
        return

    # 获取第一个服务的端点
    service = services[0]
    print(f"服务: {service['name']}")

    endpoints = client.get_service_endpoints(service["id"], start_time, end_time)

    print(f"找到 {len(endpoints)} 个端点:")
    for ep in endpoints[:10]:  # 只显示前 10 个
        print(f"  - {ep['name']}")


def demo_get_slow_endpoints():
    """获取慢端点示例"""
    print("\n3. 获取慢端点 Top 10")
    print("-" * 60)

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=30)

    # 先获取服务
    services = client.get_services(start_time, end_time)
    if not services:
        print("未找到服务")
        return

    # 获取第一个服务的慢端点
    service = services[0]
    print(f"服务: {service['name']}")

    slow_endpoints = client.get_slow_endpoints(service["id"], start_time, end_time, top_n=10)

    print(f"\n慢端点 Top {len(slow_endpoints)}:")
    for i, ep in enumerate(slow_endpoints, 1):
        print(f"  {i}. {ep['name']}")
        print(f"     平均响应时间: {ep['value']:.2f} ms")


def demo_get_slow_statements():
    """获取数据库慢查询示例"""
    print("\n4. 获取数据库慢查询 Top 10")
    print("-" * 60)

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=30)

    # 先获取服务
    services = client.get_services(start_time, end_time)
    if not services:
        print("未找到服务")
        return

    # 获取第一个服务的慢查询
    service = services[0]
    print(f"服务: {service['name']}")

    slow_statements = client.get_database_slow_statements(
        service["id"], start_time, end_time, top_n=10
    )

    if slow_statements:
        print(f"\n慢查询 Top {len(slow_statements)}:")
        for i, stmt in enumerate(slow_statements, 1):
            print(f"  {i}. 延迟: {stmt.get('latency', 0):.2f} ms")
            print(f"     SQL: {stmt.get('statement', 'N/A')[:100]}...")
    else:
        print("未找到慢查询数据")


def demo_get_topology():
    """获取服务拓扑示例"""
    print("\n5. 获取服务拓扑")
    print("-" * 60)

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=30)

    # 先获取服务
    services = client.get_services(start_time, end_time)
    if not services:
        print("未找到服务")
        return

    # 获取前 5 个服务的拓扑
    service_ids = [svc["id"] for svc in services[:5]]
    topology = client.get_service_topology(service_ids, start_time, end_time)

    nodes = topology.get("nodes", [])
    calls = topology.get("calls", [])

    print(f"拓扑节点数: {len(nodes)}")
    print(f"调用关系数: {len(calls)}")

    if nodes:
        print("\n节点列表:")
        for node in nodes[:10]:
            print(f"  - {node['name']} (类型: {node.get('type', 'N/A')})")

    if calls:
        print("\n调用关系:")
        for call in calls[:10]:
            print(f"  - {call['source']} → {call['target']}")


def demo_collect_all_metrics():
    """采集完整监控数据示例"""
    print("\n6. 采集完整监控数据")
    print("-" * 60)

    # 模拟测试时间范围
    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=5)

    print(
        f"时间范围: {start_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}"
    )

    # 使用便捷函数采集数据
    metrics = collect_skywalking_metrics(
        oap_url=settings.SKYWALKING_OAP_URL,
        service_names=settings.SKYWALKING_MONITOR_SERVICES,
        start_time=start_time,
        end_time=end_time,
        top_n=10,
    )

    # 显示采集结果
    print(f"\n采集结果:")
    print(f"  - 服务数: {len(metrics['services'])}")
    print(f"  - 端点数: {sum(len(eps) for eps in metrics['endpoints'].values())}")
    print(f"  - 慢端点数: {sum(len(eps) for eps in metrics['slow_endpoints'].values())}")
    print(f"  - 慢查询数: {sum(len(stmts) for stmts in metrics['slow_statements'].values())}")
    print(f"  - 拓扑节点数: {len(metrics['topology'].get('nodes', []))}")

    # 显示每个服务的详情
    for service_name, endpoints in metrics["endpoints"].items():
        print(f"\n服务: {service_name}")
        print(f"  端点数: {len(endpoints)}")

        slow_eps = metrics["slow_endpoints"].get(service_name, [])
        if slow_eps:
            print(f"  慢端点 Top 3:")
            for i, ep in enumerate(slow_eps[:3], 1):
                print(f"    {i}. {ep['name']} - {ep['value']:.2f} ms")

        slow_stmts = metrics["slow_statements"].get(service_name, [])
        if slow_stmts:
            print(f"  慢查询 Top 3:")
            for i, stmt in enumerate(slow_stmts[:3], 1):
                print(
                    f"    {i}. {stmt.get('latency', 0):.2f} ms - {stmt.get('statement', 'N/A')[:50]}..."
                )


def demo_with_config():
    """使用配置文件的示例"""
    print("\n7. 使用配置文件")
    print("-" * 60)

    if not settings.ENABLE_SKYWALKING_MONITORING:
        print("SkyWalking 监控未启用，请在配置文件中设置 PF_ENABLE_SKYWALKING_MONITORING=true")
        return

    if not settings.SKYWALKING_OAP_URL:
        print("SkyWalking OAP URL 未配置，请在配置文件中设置 PF_SKYWALKING_OAP_URL")
        return

    print(f"SkyWalking OAP: {settings.SKYWALKING_OAP_URL}")
    print(f"监控服务: {', '.join(settings.SKYWALKING_MONITOR_SERVICES)}")

    client = SkyWalkingClient(oap_url=settings.SKYWALKING_OAP_URL)

    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=5)

    # 获取配置的服务
    all_services = client.get_services(start_time, end_time)

    target_services = [
        svc
        for svc in all_services
        if any(name.lower() in svc["name"].lower() for name in settings.SKYWALKING_MONITOR_SERVICES)
    ]

    print(f"\n找到 {len(target_services)} 个目标服务:")
    for svc in target_services:
        print(f"  - {svc['name']}")


def main():
    print("=" * 60)
    print("SkyWalking 监控示例")
    print("=" * 60)

    print(f"\nSkyWalking OAP: {settings.SKYWALKING_OAP_URL}")
    print(f"监控状态: {'启用' if settings.ENABLE_SKYWALKING_MONITORING else '禁用'}")

    try:
        # 演示各种功能
        demo_get_services()
        demo_get_endpoints()
        demo_get_slow_endpoints()
        demo_get_slow_statements()
        demo_get_topology()
        demo_collect_all_metrics()
        demo_with_config()

    except Exception as e:
        print(f"\n错误: {e}")
        print("\n请检查:")
        print("1. SkyWalking OAP 地址是否正确")
        print("2. SkyWalking OAP 是否可访问")
        print("3. 是否有监控数据")

    print("\n" + "=" * 60)
    print("示例完成")
    print("=" * 60)


if __name__ == "__main__":
    main()

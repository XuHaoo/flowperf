<div align="center">

# 🚀 FlowPerf

**性能测试自动化工具 - 从录制到报告的一站式解决方案**

[![Python Version](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](https://opensource.org/licenses/MIT)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/yourusername/flowperf/pulls)

[English](README_EN.md) | 简体中文

</div>

---

## ✨ 为什么选择 FlowPerf？

传统性能测试流程繁琐：手写脚本 → 配置环境 → 执行压测 → 分析结果，每个环节都耗时费力。

**FlowPerf 让性能测试变得简单**：
- 🎯 **零代码录制**：点击操作自动生成压测脚本
- 🤖 **智能分析**：自动识别瓶颈，无需人工排查
- 📊 **一键报告**：美观的可视化报告，直接分享给团队
- 🔗 **生产监控**：集成 Grafana/SkyWalking，压测与监控联动

**5 分钟完成首次压测** | **支持 Swagger 一键导入** | **慢 SQL 自动检测**

## 🎯 功能特性

### 核心功能
- **自动化录制**: 基于 Playwright 的浏览器操作录制，自动生成 HAR 文件
- **智能脚本生成**: 从 HAR 文件或 Swagger 文档自动生成 Locust 压测脚本
- **压力测试**: 基于 Locust 的分布式压力测试
- **智能分析**: 自动检测性能瓶颈、异常、慢接口
- **生产监控**: 集成 Grafana 和 SkyWalking，实时监控生产环境
- **历史对比**: 多次测试结果对比，性能趋势分析
- **可视化报告**: 生成美观的 HTML 报告，包含图表和详细分析

### 高级特性
- **慢SQL检测**: 自动采集和分析数据库慢查询
- **瓶颈诊断**: 智能识别数据库、API、资源、网络瓶颈
- **基线管理**: 建立性能基线，自动对比偏差
- **录制方式分组**: 自动/手动录制分组对比，避免混淆
- **多环境支持**: dev/uat/prod 环境配置切换
- **监控预检查**: 测试前验证监控系统健康状态

## ⚠️ 安全配置说明

本项目使用模板化配置管理敏感信息。首次使用前，请按以下步骤配置：

### 配置文件设置

1. **复制配置模板**
   ```bash
   cp config.yaml.example config.yaml
   ```

2. **编辑配置文件**
   打开 `config.yaml`，将所有 `XXX` 占位符替换为真实值：
   - `auth.username` - 登录账号
   - `auth.password` - 登录密码
   - `grafana.username/password` - Grafana 监控凭证
   - `wecom.webhook_url` - 企业微信通知 webhook（替换 key 参数）

3. **环境变量方式（推荐）**
   ```bash
   export PF_USERNAME="your_username"
   export PF_PASSWORD="your_password"
   export PF_GRAFANA_USERNAME="admin"
   export PF_GRAFANA_PASSWORD="your_grafana_password"
   ```

### 数据库配置

数据库连接默认使用占位符密码，请通过以下方式配置：

**方式1: 代码中传参（推荐）**
```python
from db.db_manager import DBManager

db = DBManager(
    host="localhost",
    user="root",
    password="your_db_password",  # 从环境变量或配置文件读取
    database="perf_flow"
)
```

**方式2: 环境变量**
```bash
export DB_HOST="localhost"
export DB_USER="root"
export DB_PASSWORD="your_db_password"
export DB_NAME="perf_flow"
```

### 安全最佳实践

- ✅ 使用环境变量存储敏感信息
- ✅ 不要将 `config.yaml` 提交到版本控制
- ✅ 定期轮换密码和 API 密钥
- ✅ 生产环境使用独立的配置文件
- ❌ 不要在代码中硬编码密码
- ❌ 不要将配置文件截图分享

## 快速开始

### 1. 环境要求

- Python 3.10+
- MySQL 5.7+ (可选，用于历史数据存储)
- Grafana (可选，用于生产监控)
- SkyWalking (可选，用于APM监控)

### 2. 安装

```bash
# 克隆项目
git clone https://github.com/yourusername/flowperf.git
cd flowperf

# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium
```

### 3. 配置

⚠️ **首次使用必读**: 请先阅读上方"安全配置说明"章节

#### 方式1: YAML配置（推荐）

复制配置模板：
```bash
cp config.yaml.example config.yaml
```

编辑 `config.yaml`，将 `XXX` 替换为真实值：
```yaml
env: uat  # 当前环境: dev/uat/prod

environments:
  uat:
    auth:
      username: "your_username"      # 替换为真实账号
      password: "your_password"      # 替换为真实密码
    
    target:
      login_url: "https://your-domain.com/login"
      gateway_host: "http://your-gateway.com"
    
    grafana:
      url: "http://your-grafana.com"
      username: "admin"
      password: "your_grafana_password"
    
    skywalking:
      oap_url: "http://skywalking.example.com"
```

#### 方式2: 环境变量

```bash
export PF_USERNAME="your_username"
export PF_PASSWORD="your_password"
export PF_LOGIN_URL="https://your-domain.com/login"
```

### 4. 初始化数据库（可选）

```bash
# 创建数据库和表
python db/init_db.py

# 或手动导入
mysql -u root -p < db/schema.sql
```

### 5. 运行

#### 交互式菜单（推荐）
```bash
python run.py
```

#### 命令行模式

**录制接口**:
```bash
python run.py --record
```

**从HAR生成脚本**:
```bash
python run.py --har har_files/recording.har
```

**从Swagger生成脚本**:
```bash
python run.py --swagger http://api.example.com/v2/api-docs
```

**执行压测**:
```bash
python run.py --locust locust_output/locustfile.py --users 10 --spawn-rate 2 --time 60
```

**生产监控分析**:
```bash
python run.py --production-analysis --start "2026-05-26 09:00:00" --end "2026-05-26 12:00:00"
```

## 门户网站智能点击分析

### 功能介绍

门户网站智能点击分析模式专为公开访问的门户网站设计，无需登录即可自动遍历网站并生成分析报告。

**特性：**
- 🚫 无需登录认证
- 🤖 智能点击引擎自动遍历
- 📊 生成可视化 HTML 报告
- ⚡ 性能数据分析
- 📄 页面覆盖率统计

### 使用步骤

1. **启动程序**
   ```bash
   python run.py
   ```

2. **选择模式**
   - 选择 `4. 门户网站智能点击分析`

3. **选择环境**
   - `1. UAT 环境`
   - `2. PROD 环境`

4. **选择智能点击模式**
   - `1. 纯智能点击`（推荐，全自动）
   - `2. 智能点击 + 手动补充`（自动点击后可继续手动操作）

5. **等待执行**
   - 程序会自动打开浏览器
   - 智能点击引擎自动遍历网站
   - 生成 HAR 文件和分析报告

6. **查看报告**
   - 报告路径会在控制台输出
   - 在浏览器中打开 HTML 报告

### 报告内容

生成的 HTML 报告包含 4 个 Tab：

1. **📊 概览**
   - 总点击次数、成功率
   - 页面覆盖统计
   - 平均加载时间
   - 总请求数和数据量

2. **🖱️ 点击轨迹**
   - 详细的点击记录
   - 每次点击的选择器、URL、状态
   - 错误信息（如果有）

3. **📄 页面覆盖**
   - 访问的页面列表
   - 每个页面的访问次数
   - 页面覆盖率

4. **⚡ 性能分析**
   - 每个页面的加载时间
   - 请求数和数据量
   - 资源类型分布（JS/CSS/Image 等）

### 与后台模式的区别

| 特性 | 门户模式 | 后台模式 |
|------|---------|---------|
| 登录 | ❌ 不需要 | ✅ 需要 |
| 智能点击 | ✅ 支持 | ✅ 支持 |
| 脚本生成 | ❌ 不生成 | ✅ 生成 Locust 脚本 |
| 压测执行 | ❌ 不执行 | ✅ 执行压测 |
| 报告类型 | 📊 分析报告 | 📈 压测报告 |

### 配置文件

门户模式使用以下配置文件：

- `config/targets/portal.yaml` - 门户网站配置
- `config/portal_selectors.yaml` - 门户选择器配置

### 常见问题

**Q: 门户模式可以用于需要登录的网站吗？**  
A: 不可以。门户模式专为公开访问的网站设计。如需登录，请使用后台模式。

**Q: 智能点击会点击所有元素吗？**  
A: 不会。智能点击引擎会根据配置文件中的选择器和黑名单规则，只点击安全的导航元素。

**Q: 报告保存在哪里？**  
A: 报告保存在 `output/portal/` 目录下，文件名包含时间戳。

**Q: 可以自定义点击区域吗？**  
A: 可以。编辑 `config/portal_selectors.yaml` 文件，添加或修改区域和选择器。

## 项目结构

```
flowperf/
├── analyzer/              # 分析器模块
│   ├── intelligent_analyzer.py    # 智能分析
│   ├── bottleneck_detector.py     # 瓶颈检测
│   ├── production_analyzer.py     # 生产分析
│   └── history_comparator.py      # 历史对比
├── cli/                   # 命令行接口
├── config/                # 配置管理
│   ├── settings.py        # 配置加载
│   └── env_loader.py      # 环境管理
├── core/                  # 核心工作流
│   ├── workflow.py        # 主工作流
│   ├── load_test.py       # 压测执行
│   └── production_analysis.py  # 生产分析
├── db/                    # 数据库
│   ├── schema.sql         # 表结构
│   ├── models.py          # 数据模型
│   └── db_manager.py      # 数据库管理
├── generator/             # 脚本生成器
├── monitor/               # 监控集成
│   ├── grafana_client.py  # Grafana客户端
│   └── skywalking_client.py  # SkyWalking客户端
├── parser/                # 解析器
├── recorder/              # 录制器
├── runner/                # 执行器
│   ├── locust_runner.py   # Locust执行
│   └── report_generator.py  # 报告生成
├── services/              # 服务层
├── utils/                 # 工具函数
├── config.yaml            # 配置文件
├── run.py                 # 主入口
└── requirements.txt       # 依赖列表
```

## 使用场景

### 场景1: 接口压测

1. 录制用户操作生成HAR
2. 自动生成Locust脚本
3. 执行压力测试
4. 查看性能报告

### 场景2: 生产监控

1. 配置Grafana和SkyWalking
2. 运行生产监控分析
3. 自动采集指标和慢SQL
4. 生成监控报告

### 场景3: 性能对比

1. 多次执行压测
2. 自动对比历史数据
3. 识别性能退化
4. 生成对比报告

## 报告示例

生成的HTML报告包含：
- 监控概览（服务健康度、资源使用率）
- 智能分析（瓶颈检测、异常识别）
- 服务监控（CPU、内存、网络）
- 慢SQL检测（延迟、严重程度）
- 历史对比（性能趋势）
- 优化建议

报告位置: `locust_output/reports/`

## 高级配置

### 慢SQL配置

```yaml
slow_sql:
  enabled: true
  top_n: 10
  latency_threshold: 1000  # 毫秒
  severity_thresholds:
    critical: 5000
    high: 2000
    medium: 1000
```

### 录制方式

保存测试时指定录制方式，历史对比时自动分组：

```python
test_run = TestRun(
    run_id="...",
    recording_method="auto",  # 或 "manual"
    ...
)
```

### 权重策略

```bash
# 统一权重
python run.py --weight-strategy uniform

# 混合权重（默认）
python run.py --weight-strategy mixed
```

## 开发

### 运行测试

```bash
pytest tests/
```

### 代码格式化

```bash
black .
isort .
flake8 .
```

### 数据库迁移

```bash
# 添加新字段
python db/migrate_add_recording_method.py

# 导出当前schema
python db/export_schema.py
```

## 故障排查

### 问题1: Playwright安装失败

```bash
# 手动安装浏览器
playwright install chromium --with-deps
```

### 问题2: 数据库连接失败

检查 `config.yaml` 或 `db/db_manager.py` 中的数据库配置

### 问题3: Grafana/SkyWalking连接失败

1. 检查URL配置
2. 验证网络连通性
3. 确认认证信息

### 问题4: 慢SQL查询为空

1. 确认SkyWalking已配置数据库监控
2. 检查时间范围是否有数据
3. 验证数据库名称是否正确

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

### 贡献指南
1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

### 开发者
感谢所有贡献者的付出！

<a href="https://github.com/yourusername/flowperf/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=yourusername/flowperf" />
</a>

## ⭐ Star History

[![Star History Chart](https://api.star-history.com/svg?repos=yourusername/flowperf&type=Date)](https://star-history.com/#yourusername/flowperf&Date)

## 📄 许可证

本项目采用 [MIT License](https://opensource.org/licenses/MIT) 开源协议。

## 📧 联系方式

- 作者: xuhaoo
- 项目: [FlowPerf](https://github.com/yourusername/flowperf)
- 邮箱: haoxu1016@gmail.com
- 问题反馈: [GitHub Issues](https://github.com/yourusername/flowperf/issues)

---

<div align="center">

**如果这个项目对你有帮助，请给个 ⭐ Star 支持一下！**

Made with ❤️ by xuhaoo

</div>

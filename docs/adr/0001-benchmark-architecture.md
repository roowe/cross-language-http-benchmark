# ADR 0001：代表栈与基准架构

> 状态：已接受
> 日期：2026-08-12

## 背景

项目需要比较语言生态，而不是穷举每种语言中的框架。首版必须让三套服务具备相近的抽象层级，并让其他人能够复现每次运行。

## 备选方案

### A. 容器化服务 + 单一编排器 + 单一压测器

每套服务使用独立镜像。编排器按固定顺序启动服务、预热、测量、采集 Docker stats 并汇总结果。

优点是版本、生命周期和资源口径容易统一。代价是网络和容器层会引入固定开销，因此结果代表“容器化 HTTP 服务”，不是裸进程极限。

### B. 宿主机直接启动三种运行时

该方案减少容器网络开销，但要求宿主机同时维护 Go、Rust、Elixir/Erlang、压测器和进程资源采集。运行时版本、动态库和进程树更难固定。

### C. 每种语言使用生态内的压测和监控工具

该方案开发简单，却会让客户端行为和指标口径发生变化。结果不能支撑横向比较。

## 决策

采用方案 A。

### 代表栈

| 生态 | 首版代表栈 | 选择理由 |
|------|------------|----------|
| Go | Go 1.26.5 + `net/http` | 标准库同时提供 HTTP server、ServeMux 和 Handler 模型，避免引入额外框架偏好 |
| Rust | Rust 1.97.1 + Axum 0.8.9 + Tokio 1.53.1 | Axum 是 Tokio/Hyper/Tower 生态中的路由与 Handler 层，抽象层级接近 ServeMux 和 Plug Router |
| Elixir | Elixir 1.20.1 / OTP 29 + Plug 1.20.3 + Bandit 1.12.4 | Plug 定义应用请求处理，Bandit 提供当前 Phoenix 默认的纯 Elixir HTTP server |

这些版本是 2026-08-12 调研时的稳定版本。服务镜像使用明确版本标签；每次运行还记录镜像 ID 或仓库摘要。

### 统一 HTTP 契约

| 请求 | 成功响应 |
|------|----------|
| `GET /health` | `200`、`text/plain; charset=utf-8`、`ok\n` |
| `GET /bench` | `200`、`text/plain; charset=utf-8`、`hello world\n` |
| 其他路径或方法 | `404` |

`/bench` 的路由不随负载变化。容器启动配置决定本次使用空、等待或 Hash 负载。

### 负载定义

- `empty`：不执行额外业务工作。
- `wait`：使用所属运行时的非阻塞等待原语暂停指定毫秒数。
- `hash`：从 UTF-8 字节串 `hello world` 开始，重复执行指定次数的 `state = SHA256(state)`。

所有模式都返回相同响应，避免响应体大小影响横向结果。

### 编排与测量

- Python 标准库实现 Runner，避免再引入宿主依赖。
- 服务和压测器运行在同一个临时 Docker bridge 网络。
- 服务 CPU 与压测器 CPU 使用互不重叠的 cpuset。
- `oha` 作为统一压测器，以 JSON 输出吞吐量、延迟分位数、状态码和错误分布。
- Docker stats 在正式测量窗口采集服务 CPU 和内存；原始样本与聚合值同时保存。
- 同一服务、场景重复三轮，公开汇总默认取中位数。

### 默认场景

| 场景 | 配置 |
|------|------|
| `empty` | 无额外工作 |
| `wait-10ms` | 非阻塞等待 10ms |
| `hash-1000` | SHA-256 链式计算 1000 次 |

默认配置用于开箱验证。公开报告必须附带实际配置，允许维护者为特定硬件调整连接数、持续时间或 Hash 次数。

## 影响与限制

- 结果包含 Docker bridge 网络成本，但三套服务承担相同路径。
- 饱和模式采用闭环并发请求。它适合比较最大吞吐量，但尾延迟可能受 coordinated omission 影响。后续固定到达率测试必须单独报告。
- Docker CPU 百分比以单个逻辑 CPU 为 100%；结果同时保存 CPU 百分比和折算核心数。
- Elixir、Rust、Go 的调度模型不同。项目比较各生态的惯用运行方式，不强行让线程或调度器实现相同。
- CPU Hash 结果也包含各运行时加密实现和硬件加速策略的差异，这正是该场景的一部分。

## 证据

- Go `net/http` 提供 ServeMux、Handler 和 ListenAndServe：[官方文档](https://pkg.go.dev/net/http)。
- Axum 0.8.9 定位为基于 Tokio/Hyper、使用 Tower Service 的 HTTP 路由与请求处理库：[官方文档](https://docs.rs/axum/latest/axum/)。
- Tokio 1.53.1 是事件驱动的异步运行时，并默认按 CPU 核数创建核心线程：[官方文档](https://docs.rs/tokio/latest/tokio/)。
- Bandit 1.12.4 是 Plug/WebSock HTTP server；Bandit 也是 Phoenix 1.7.11 起的默认 HTTP server：[官方文档](https://bandit.hexdocs.pm/readme.html)。
- `oha` 支持 JSON 输出、固定 QPS 和延迟校正，并提供官方容器镜像：[项目文档](https://github.com/hatoo/oha)。
- Docker stats 提供容器 CPU、内存和 JSON 格式输出：[Docker 文档](https://docs.docker.com/reference/cli/docker/container/stats/)。

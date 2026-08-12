# Elixir、Rust、Go HTTP 代表栈调研

> **调研日期**：2026-08-12
>
> **调研深度**：标准调研
> **适用范围**：首版最小 HTTP/1.1 端到端 benchmark

## 一句话结论

首版采用 Go `net/http`、Rust Axum/Tokio、Elixir Plug/Bandit，并用统一容器编排和 `oha` 测量；这个选择适合比较三个生态的惯用最小 HTTP 栈，但不能代表每个生态中的全部框架。

## 决策背景

- **目标**：为三个语言生态各选一个可解释、可维护、抽象层级接近的代表栈。
- **约束**：三套服务必须执行相同请求契约和负载，正式结果必须可以公开复现。
- **不在范围内**：不根据第三方历史跑分选择“最快框架”，不做生态内部排名。

## 核心问题

1. 哪些 HTTP 栈能代表三个生态的惯用最小生产路径？
2. 哪个压测器能统一输出所需指标并保留机器可读原始结果？
3. 如何统一服务资源指标，同时保留结果的局限说明？
4. 当前可核验的稳定版本是什么？

## 关键发现

### 三个代表栈处于相近抽象层级

- **事实**：Go `net/http` 同时定义 Handler、ServeMux 和 server 启动入口。[Go 官方文档](https://pkg.go.dev/net/http)
- **事实**：Axum 0.8.9 是专注路由和请求处理的库，设计目标是配合 Tokio、Hyper 与 Tower。[Axum 官方文档](https://docs.rs/axum/latest/axum/)
- **事实**：Bandit 1.12.4 为 Plug 应用提供 HTTP server；Bandit 从 Phoenix 1.7.11 起成为默认 HTTP server。[Bandit 官方文档](https://bandit.hexdocs.pm/readme.html)、[Hex 版本页](https://hex.pm/packages/bandit/1.12.4)
- **推论**：ServeMux、Axum Router 和 Plug Router 都覆盖“路由到 Handler”这一最小应用层，因此比 Phoenix、Actix Web、Gin 等混合选择更容易解释。
- **影响**：结果仍代表具体技术栈，但额外框架功能造成的偏差较小。
- **置信度**：高——定位来自各项目一手文档。

### `oha` 满足首版机器可读指标需求

- **事实**：`oha` 支持持续时间、并发连接、总体 QPS、JSON 输出、p50/p95/p99 和错误分布，并提供官方容器镜像。[项目文档](https://github.com/hatoo/oha)
- **事实**：其 JSON schema 明确定义 `requests_per_sec`、`success_rate` 和 `latency_ms`。[输出 Schema](https://raw.githubusercontent.com/hatoo/oha/master/schema.json)
- **推论**：一个压测器可以同时提供吞吐量、延迟和错误率，Runner 不必解析面向人的文本输出。
- **影响**：首版结果格式更稳定，也能保留完整原始 JSON。
- **置信度**：高——功能和 schema 均来自项目仓库。

### Docker stats 提供统一但有边界的资源口径

- **事实**：Docker stats 提供容器 CPU、内存和 JSON 格式输出；Linux CLI 的内存使用量会扣除缓存。[Docker 官方文档](https://docs.docker.com/reference/cli/docker/container/stats/)
- **推论**：相同容器环境下可以用同一采样器记录三套服务，但该值不能与宿主机裸进程 RSS 混用。
- **影响**：公开报告必须把指标描述为“服务容器 CPU/内存”，并保留原始样本。
- **置信度**：高——指标语义来自 Docker 官方文档。

### 版本基线可由一手来源核验

- **事实**：Go 1.26.5 于 2026-07-07 发布。[Go 发布历史](https://go.dev/doc/devel/release)
- **事实**：Rust 1.97.1 于 2026-07-16 发布。[Rust 发布历史](https://blog.rust-lang.org/releases/)
- **事实**：Elixir 1.20 于 2026-06-03 发布，官方镜像提供 1.20.1/OTP 29 标签。[Elixir 发布说明](https://elixir-lang.org/blog/2026/06/03/elixir-v1-20-0-released/)、[官方镜像](https://hub.docker.com/_/elixir)
- **事实**：调研时的文档版本为 Axum 0.8.9、Tokio 1.53.1、Bandit 1.12.4、Plug 1.20.3 和 SHA2 0.11.0。[Axum](https://docs.rs/axum/latest/axum/)、[Tokio](https://docs.rs/tokio/latest/tokio/)、[Bandit](https://hex.pm/packages/bandit/1.12.4)、[Plug](https://hex.pm/packages/plug)、[SHA2](https://docs.rs/sha2/latest/sha2/)
- **推论**：明确版本标签并在运行时记录镜像摘要，可以兼顾可读版本和精确复现。
- **置信度**：高——版本来自官方发布页和包注册表。

## 建议

1. 首版保持每个生态一个代表栈，先建立可信的测试方法和数据链路。
2. 公开结果同时发布配置、环境清单、原始 JSON、资源样本和中位数汇总。
3. 把饱和吞吐与固定到达率延迟视为不同实验；首版先完成前者并明确 coordinated omission 限制。

## 未知项与分歧

| 问题 | 当前证据 | 影响 | 验证方式 |
|------|----------|------|----------|
| 官方 `oha` 镜像内容变化 | 镜像仍可能被重发 | 单凭标签不能绝对精确复现 | 固定 1.15.0 标签，并在每次运行中记录 RepoDigest |
| Docker bridge 对不同运行时的相对影响 | 尚无本项目数据 | 可能影响极低延迟场景 | 后续增加裸机对照，但不与正式数据混报 |
| 默认 Hash 次数是否适合所有硬件 | 尚无本项目校准数据 | 过短会被 HTTP 开销淹没，过长会降低样本量 | 首次正式发布前记录单请求时长并调整配置 |

## 问题回答

| 核心问题 | 回答 | 证据或限制 |
|----------|------|------------|
| 代表栈 | `net/http`、Axum/Tokio、Plug/Bandit | 代表惯用最小栈，不代表全部框架 |
| 压测器 | `oha` | JSON schema 完整；饱和模式仍是闭环负载 |
| 资源指标 | Docker stats | 仅解释为服务容器 CPU/内存 |
| 版本基线 | 固定 2026-08-12 核验版本 | 每次运行仍需记录镜像摘要 |

## 参考来源

| 来源 | 类型 | 访问日期 | 支持内容 |
|------|------|----------|----------|
| [Go net/http](https://pkg.go.dev/net/http) | 一手 | 2026-08-12 | Handler、ServeMux、server 语义 |
| [Axum](https://docs.rs/axum/latest/axum/) | 一手 | 2026-08-12 | 版本、定位、Tokio/Hyper/Tower 关系 |
| [Tokio](https://docs.rs/tokio/latest/tokio/) | 一手 | 2026-08-12 | 版本、运行时和调度模型 |
| [Bandit](https://bandit.hexdocs.pm/readme.html) | 一手 | 2026-08-12 | Plug server 定位、Phoenix 默认关系 |
| [oha](https://github.com/hatoo/oha) | 一手 | 2026-08-12 | 选项、JSON、容器镜像和延迟校正 |
| [Docker stats](https://docs.docker.com/reference/cli/docker/container/stats/) | 一手 | 2026-08-12 | CPU、内存和输出口径 |

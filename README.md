# Elixir × Rust × Go × Kotlin × Java × Bun HTTP Benchmark

这个项目用相同的 HTTP 契约、业务负载和测量程序，对比 Elixir、Rust、Go、Kotlin/JVM、Java/Spring Boot、TypeScript/Bun 的代表性 HTTP 技术栈，测量完整请求处理。

| 生态 | 技术栈 | 基线版本 |
|------|--------|----------|
| Go | `net/http` | Go 1.26.5 |
| Rust | Axum + Tokio | Rust 1.97.1、Axum 0.8.9、Tokio 1.53.1 |
| Elixir | Plug + Bandit | Elixir 1.20.1、OTP 29、Plug 1.20.3、Bandit 1.12.4 |
| Kotlin | Javalin + Jetty | Kotlin 2.5.0、Temurin 25.0.4.1、Javalin 7.3.0 |
| Java | Spring Boot MVC + Tomcat | Temurin 25.0.4.1、Spring Boot 4.2.0 |
| TypeScript | `Bun.serve` | Bun 1.4.0 |

这里的“代表”是项目为了建立可解释基线而做出的选择，不表示这些栈是各自生态中最快或唯一正确的方案。

## 测试内容

每个服务都暴露相同的接口：

```text
GET /health  -> 200, "ok\n"
GET /bench   -> 200, "hello world\n"
```

`/bench` 根据容器启动配置执行一种负载：

| 场景 | 默认配置 | 目的 |
|------|----------|------|
| `empty` | 不执行额外工作 | 观察 HTTP 栈和运行时基础开销 |
| `wait-10ms` | 非阻塞等待 10ms | 模拟数据库、缓存或下游服务等待 |
| `hash-1000` | 链式执行 1000 次 SHA-256 | 模拟 CPU 密集型计算 |

Hash 场景从 UTF-8 字节串 `hello world` 开始，每轮执行 `state = SHA256(state)`。六套服务都用 SHA-256 测试向量验证实现。

## 正式环境

正式横向数据只支持 Linux 容器环境，包括运行 Linux 容器的 WSL2。宿主机需要：

- Docker Engine 或 Docker Desktop 的 Linux daemon
- Python 3.10 或更新版本
- 至少 4 个可供 Docker 使用的逻辑 CPU
- 足够空间构建六套服务镜像

默认配置把服务固定到 CPU `0-1`，把压测器固定到 CPU `2-3`，避免两者直接争抢同一组 CPU。每个服务容器限制为 2 GiB 内存且禁用额外 swap。

Windows 原生可以用于编辑代码或启动单个语言服务，但正式结果必须来自上述 Linux 容器环境。

## 快速开始

进入本目录后执行：

```bash
python3 -m bench.runner build
python3 -m bench.runner smoke --skip-build
python3 -m bench.runner run --skip-build
```

也可以使用 Make：

```bash
make build
make smoke
make benchmark
```

`build` 会构建六个服务镜像并拉取固定为 1.15.0 的官方 `oha` 镜像。每个服务镜像在构建过程中运行自己的测试。

`smoke` 会依次启动六套服务的全部场景，验证状态码、Content-Type、响应体和 404 行为。

`run` 默认执行 6 个服务 × 3 个场景 × 3 轮。每轮包含 5 秒预热和 30 秒测量，预热与测量合计约 32 分钟。

只有 2 个逻辑 CPU 时，可以先用快速配置验证完整链路：

```bash
python3 -m bench.runner --config bench/quick-config.json run
```

快速配置将服务固定到 CPU `0`、压测器固定到 CPU `1`，每个组合只测 3 秒且只重复一次。它还让压测器共享服务容器的网络命名空间，以兼容无法转发 Docker bridge 流量的嵌套容器环境。该配置适合验证构建、契约、采样和结果生成，但不包含 bridge 网络开销，不能作为正式性能排名。

## 正式压测结果（2026-12-09）

两批测试在同一台 Apple Silicon 机器的 OrbStack Linux ARM64 环境中使用相同参数。服务和压测器各用 2 个逻辑 CPU，服务容器内存上限为 2 GiB。256 个并发连接，每轮预热 5 秒、测量 30 秒。Go、Rust、Elixir、Kotlin/JVM 同批完成 36 轮，Bun 随后单独完成 9 轮。45 轮的请求错误率均为 0。

表中各指标取三轮中位数。CPU 为每轮平均占用的逻辑核数，平均内存和峰值内存分别取每轮 Docker stats 内存样本的均值和最大值。

| 场景 | 技术栈 | 吞吐（req/s） | p99（ms） | CPU（核） | 平均内存（MiB） | 峰值内存（MiB） |
|---|---|---:|---:|---:|---:|---:|
| `empty` | Go | 183,283 | 6.942 | 1.30 | 12.1 | 12.6 |
| `empty` | Rust | 406,083 | 1.634 | 1.63 | 9.0 | 9.9 |
| `empty` | Elixir | 74,546 | 5.212 | 1.87 | 136.3 | 139.2 |
| `empty` | Kotlin/JVM | 126,397 | 7.390 | 1.43 | 308.1 | 310.8 |
| `empty` | Bun | 232,020 | 3.335 | 0.87 | 15.3 | 16.4 |
| `wait-10ms` | Go | 19,744 | 20.397 | 0.46 | 14.7 | 15.1 |
| `wait-10ms` | Rust | 18,854 | 19.496 | 0.37 | 10.6 | 11.4 |
| `wait-10ms` | Elixir | 17,643 | 21.522 | 0.56 | 149.4 | 152.1 |
| `wait-10ms` | Kotlin/JVM | 20,613 | 18.284 | 0.58 | 224.5 | 227.1 |
| `wait-10ms` | Bun | 18,724 | 19.093 | 0.29 | 15.2 | 19.6 |
| `hash-1000` | Go | 34,143 | 20.019 | 1.78 | 11.8 | 12.1 |
| `hash-1000` | Rust | 48,862 | 8.326 | 1.86 | 8.1 | 8.3 |
| `hash-1000` | Elixir | 9,326 | 36.524 | 1.86 | 134.2 | 135.3 |
| `hash-1000` | Kotlin/JVM | 36,239 | 51.951 | 1.71 | 224.6 | 224.9 |
| `hash-1000` | Bun | 7,752 | 41.828 | 0.94 | 10.5 | 12.9 |

Kotlin/JVM 在 `wait-10ms` 的吞吐和 p99 领先。在 `hash-1000`，Kotlin/JVM 的吞吐比 Go 高 6.1%，p99 是 Go 的 2.60 倍。

Bun 在 `empty` 的吞吐比 Go 高 26.6%，在 `wait-10ms` 接近 Rust，在 `hash-1000` 约为 Go 的 23%。Bun 在三个场景的平均容器内存为 10.5–15.3 MiB。

## 快速验证样本

下图记录 2026-12-09 同批完成的五栈链路验证。服务与压测器各用 1 个逻辑 CPU，32 个并发连接，每组测量 3 秒。15 个组合的请求错误率均为 0。

![快速验证吞吐量对比](docs/assets/quick-benchmark-throughput.svg)

图表对应的吞吐、延迟、CPU 和内存数据见 [五栈快测 CSV](docs/results/quick-results-20261209-bun.csv)。

## 配置

默认配置位于 [`bench/config.json`](bench/config.json)。可以复制并修改，然后通过 `--config` 指定：

```bash
python3 -m bench.runner --config bench/my-config.json run
```

只跑某套服务时，在配置的 `service_images` 里保留对应条目。做横向对比时，在同一台机器使用同一配置跑所有待测服务。若要观察 JVM 稳态吞吐，可统一调长 `warmup_duration`，再比较各场景的中位数。

公开结果至少要保留以下配置：

- 并发连接数与测量时间
- 预热时间与重复次数
- 服务和压测器 cpuset
- 内存限制
- 等待毫秒数和 Hash 迭代次数
- 服务镜像与压测器镜像

## 输出

每次正式运行都会创建唯一目录：

```text
results/<UTC timestamp>/
├── environment.json
├── results.csv
├── summary.csv
└── raw/
    └── <service>/<scenario>/
        ├── repeat-1.oha.json
        └── repeat-1.stats.json
```

- `environment.json`：宿主环境、Docker 信息、实际镜像 ID/RepoDigest 和完整配置。
- `*.oha.json`：压测器的原始机器可读结果。
- `*.stats.json`：测量窗口内的服务容器 CPU、内存和 PIDs 样本。
- `results.csv`：每一轮的统一指标。
- `summary.csv`：按服务和场景计算的跨轮中位数。

如果只需要根据现有逐轮数据重新生成汇总：

```bash
python3 -m bench.runner summarize results/<UTC timestamp>
```

## 指标口径

| 指标 | 口径 |
|------|------|
| `requests_per_sec` | `oha` 在测量窗口内观测到的请求吞吐量 |
| `latency_p50/p95/p99_ms` | 客户端观测到的响应时间分位数 |
| `cpu_*_percent` | Docker 报告的服务容器 CPU；100% 约等于一个逻辑 CPU |
| `cpu_mean_cores` | CPU 均值除以 100，便于理解实际占用核心数 |
| `memory_mean_mib` | 测量期间 Docker stats 报告的容器内存样本均值，单位 MiB |
| `memory_peak_mib` | 测量期间 Docker stats 报告的容器内存样本最大值，单位 MiB |
| `error_rate` | `1 - oha success_rate` |

默认测试是闭环饱和负载，适合比较同一条件下的最大处理能力。闭环负载可能低估系统停顿期间的尾延迟，这属于 coordinated omission。需要评估服务等级目标时，应另做固定到达率测试，并与本项目的饱和结果分开报告。

## 公平性规则

1. 每轮只启动一个被测服务。
2. 所有服务使用同一路径、响应状态、Content-Type 和响应体。
3. 每轮先验证契约，再预热，最后开始资源采样和正式压测。
4. 所有服务使用相同容器网络、CPU 数量、内存限制、并发数和持续时间。
5. 单轮失败或缺少资源样本时，Runner 终止正式运行，不用零值补齐。
6. 汇总默认使用三轮中位数，原始 JSON 和资源样本必须一起发布。

## 本地开发检查

Runner 测试不需要 Docker：

```bash
python3 -m unittest discover -s bench -p 'test_*.py'
```

各服务也可以使用本地工具链测试：

```bash
cd services/go && go test ./...
cd services/rust && cargo test --locked
cd services/elixir && mix test
cd services/kotlin && ./gradlew test
cd services/java && mvn test
cd services/bun && bun test
```

容器构建仍是正式验收入口，因为它使用项目固定的编译器和运行时版本。

## 已知限制

- 容器 bridge 网络引入固定开销；结果不代表裸进程极限。
- 第一版只测 HTTP/1.1 Keep-Alive，不测 TLS、HTTP/2 或 HTTP/3。
- Docker stats 是约一秒粒度的采样，不是逐请求性能计数器。
- Hash 场景同时比较运行时调度、加密实现和硬件加速策略。
- Kotlin 场景使用 HotSpot 默认 JVM 参数，结果反映 Kotlin/JVM + Javalin + Jetty 整栈。
- Java 使用同版本的 Temurin 和默认 JVM 参数。测试覆盖 Spring MVC + Tomcat 整栈，`wait` 使用 Spring MVC 异步响应释放请求线程。
- Bun 以单个 `Bun.serve` 实例运行 TypeScript 服务。
- Runner 固定使用 `oha:1.15.0`，并在每次运行中额外记录实际镜像摘要。
- 不同宿主硬件上的绝对数字不能直接排名；应比较同一台机器、同一次运行中的结果。

## 设计文档

- [完整技术规格](docs/spec.md)
- [ADR 0001：代表栈与基准架构](docs/adr/0001-benchmark-architecture.md)
- [代表栈调研](research/stack-selection.md)
- [最初想法与范围](ideas/elixir-rust-go-http-benchmark-idea.md)

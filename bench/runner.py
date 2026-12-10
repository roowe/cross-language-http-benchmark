from __future__ import annotations

import argparse
import csv
import json
import platform
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "bench" / "config.json"
SERVICES = ("go", "rust", "elixir", "kotlin", "java", "bun")
RESULT_COLUMNS = (
    "service",
    "scenario",
    "repeat",
    "requests_per_sec",
    "latency_p50_ms",
    "latency_p95_ms",
    "latency_p99_ms",
    "cpu_mean_percent",
    "cpu_peak_percent",
    "cpu_mean_cores",
    "memory_mean_mib",
    "memory_peak_mib",
    "error_rate",
)
NUMERIC_COLUMNS = RESULT_COLUMNS[3:]


def command(
    args: list[str],
    *,
    check: bool = True,
    capture: bool = True,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        args,
        cwd=cwd,
        text=True,
        capture_output=capture,
        check=False,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(args)}\n{detail}")
    return result


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    validate_config(config)
    return config


def validate_config(config: dict[str, Any]) -> None:
    if config.get("connections", 0) < 1:
        raise ValueError("connections must be greater than zero")
    if config.get("repetitions", 0) < 1:
        raise ValueError("repetitions must be greater than zero")
    images = config.get("service_images")
    if not isinstance(images, dict) or not images or images.keys() - SERVICES:
        raise ValueError(f"service_images must select at least one of: {', '.join(SERVICES)}")
    for key in ("duration", "warmup_duration", "request_timeout"):
        if not re.fullmatch(r"[1-9][0-9]*(?:ms|s|m|h)", str(config.get(key, ""))):
            raise ValueError(f"{key} must be a positive duration such as 500ms, 30s, or 2m")
    if config.get("health_timeout_seconds", 0) < 1:
        raise ValueError("health_timeout_seconds must be greater than zero")
    if not config.get("memory_limit"):
        raise ValueError("memory_limit is required")
    if not config.get("loadgen_image"):
        raise ValueError("loadgen_image is required")
    if config.get("loadgen_network_mode", "bridge") not in {"bridge", "container"}:
        raise ValueError("loadgen_network_mode must be bridge or container")

    scenario_names: set[str] = set()
    for scenario in config.get("scenarios", []):
        name = scenario.get("name")
        if not name or name in scenario_names:
            raise ValueError("scenario names must be non-empty and unique")
        scenario_names.add(name)
        if scenario.get("workload") not in {"empty", "wait", "hash"}:
            raise ValueError(f"invalid workload in scenario {name!r}")
        if scenario.get("wait_ms", -1) < 0:
            raise ValueError(f"wait_ms must be non-negative in scenario {name!r}")
        if scenario.get("hash_iterations", 0) < 1:
            raise ValueError(f"hash_iterations must be positive in scenario {name!r}")

    if not scenario_names:
        raise ValueError("at least one scenario is required")
    if cpu_set(config["server_cpus"]) & cpu_set(config["loadgen_cpus"]):
        raise ValueError("server_cpus and loadgen_cpus must not overlap")


def cpu_set(value: str) -> set[int]:
    cpus: set[int] = set()
    for part in value.split(","):
        bounds = part.strip().split("-", 1)
        start = int(bounds[0])
        end = int(bounds[-1])
        if start < 0 or end < start:
            raise ValueError(f"invalid CPU set: {value!r}")
        cpus.update(range(start, end + 1))
    return cpus


def require_docker(config: dict[str, Any], *, formal: bool) -> dict[str, Any]:
    if shutil.which("docker") is None:
        raise RuntimeError("docker was not found on PATH")

    info = command(
        ["docker", "info", "--format", "{{json .}}"],
    )
    docker_info = json.loads(info.stdout)
    if docker_info.get("OSType") != "linux":
        raise RuntimeError("the benchmark requires a Linux Docker daemon")

    available = int(docker_info.get("NCPU", 0))
    required = max(cpu_set(config["server_cpus"]) | cpu_set(config["loadgen_cpus"])) + 1
    if formal and available < required:
        raise RuntimeError(
            f"the configured CPU sets require {required} logical CPUs; Docker reports {available}"
        )
    return docker_info


def build_images(config: dict[str, Any], *, pull_loadgen: bool = True) -> None:
    for service, image in config["service_images"].items():
        print(f"building {service} image", flush=True)
        command(
            [
                "docker",
                "build",
                "--pull",
                "--tag",
                image,
                str(ROOT / "services" / service),
            ],
            capture=False,
        )
    if pull_loadgen:
        print("pulling load generator image", flush=True)
        command(["docker", "pull", config["loadgen_image"]], capture=False)


def container_name() -> str:
    return f"ecosystem-http-target-{time.time_ns()}"


def start_service(
    service: str,
    scenario: dict[str, Any],
    config: dict[str, Any],
    network: str,
) -> tuple[str, str]:
    name = container_name()
    args = [
        "docker",
        "run",
        "--detach",
        "--name",
        name,
        "--network",
        network,
        "--network-alias",
        "target",
        "--cpuset-cpus",
        config["server_cpus"],
        "--memory",
        config["memory_limit"],
        "--memory-swap",
        config["memory_limit"],
        "--publish",
        "127.0.0.1::8080",
        "--env",
        f"BENCH_WORKLOAD={scenario['workload']}",
        "--env",
        f"BENCH_WAIT_MS={scenario['wait_ms']}",
        "--env",
        f"BENCH_HASH_ITERATIONS={scenario['hash_iterations']}",
        config["service_images"][service],
    ]
    command(args)
    port_output = command(["docker", "port", name, "8080/tcp"]).stdout.strip()
    host_port = port_output.rsplit(":", 1)[-1]
    return name, f"http://127.0.0.1:{host_port}"


def remove_container(name: str) -> None:
    command(["docker", "rm", "--force", name], check=False)


def wait_for_health(name: str, base_url: str, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    last_error = "service did not answer"
    while time.monotonic() < deadline:
        status = command(
            ["docker", "inspect", "--format", "{{.State.Running}}", name],
            check=False,
        )
        if status.returncode != 0 or status.stdout.strip() != "true":
            logs_result = command(["docker", "logs", name], check=False)
            logs = "\n".join(part.strip() for part in (logs_result.stdout, logs_result.stderr) if part)
            raise RuntimeError(f"service exited before becoming healthy\n{logs}")
        try:
            assert_response(f"{base_url}/health", "ok\n")
            return
        except (AssertionError, OSError, urllib.error.URLError) as error:
            last_error = str(error)
            time.sleep(0.25)

    logs_result = command(["docker", "logs", name], check=False)
    logs = "\n".join(part.strip() for part in (logs_result.stdout, logs_result.stderr) if part)
    raise RuntimeError(f"health check timed out: {last_error}\n{logs}")


def assert_response(url: str, expected_body: str) -> None:
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        body = response.read().decode("utf-8")
        if response.status != 200:
            raise AssertionError(f"{url} returned HTTP {response.status}")
        if response.headers.get_content_type() != "text/plain" or response.headers.get_content_charset() != "utf-8":
            content_type = response.headers.get("Content-Type")
            raise AssertionError(f"{url} returned Content-Type {content_type!r}")
        if body != expected_body:
            raise AssertionError(f"{url} returned body {body!r}")


def verify_contract(name: str, base_url: str, timeout: int) -> None:
    wait_for_health(name, base_url, timeout)
    assert_response(f"{base_url}/bench", "hello world\n")
    try:
        urllib.request.urlopen(f"{base_url}/missing", timeout=5)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise AssertionError(f"missing route returned HTTP {error.code}") from error
    else:
        raise AssertionError("missing route did not return HTTP 404")


class StatsSampler:
    def __init__(self, container: str) -> None:
        self.container = container
        self.samples: list[dict[str, Any]] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._collect, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> list[dict[str, Any]]:
        self._stop.set()
        self._thread.join(timeout=5)
        return self.samples

    def _collect(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            result = command(
                [
                    "docker",
                    "stats",
                    self.container,
                    "--no-stream",
                    "--format",
                    "{{json .}}",
                ],
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                parsed = json.loads(result.stdout)
                self.samples.append(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "cpu_percent": float(parsed["CPUPerc"].rstrip("%")),
                        "memory_bytes": parse_bytes(parsed["MemUsage"].split("/", 1)[0].strip()),
                        "pids": int(parsed.get("PIDs") or 0),
                    }
                )
            elapsed = time.monotonic() - started
            self._stop.wait(max(0.0, 1.0 - elapsed))


def parse_bytes(value: str) -> float:
    match = re.fullmatch(r"([0-9.]+)\s*([KMGTPE]?i?B)", value)
    if not match:
        raise ValueError(f"unsupported Docker memory value: {value!r}")
    number = float(match.group(1))
    unit = match.group(2)
    powers = {
        "B": 0,
        "KB": 1,
        "MB": 2,
        "GB": 3,
        "TB": 4,
        "PB": 5,
        "KiB": 1,
        "MiB": 2,
        "GiB": 3,
        "TiB": 4,
        "PiB": 5,
    }
    base = 1024 if "i" in unit else 1000
    return number * base ** powers[unit]


def run_oha(
    config: dict[str, Any],
    network: str,
    target_container: str,
    duration: str,
    *,
    quiet: bool,
) -> dict[str, Any] | None:
    output_format = "quiet" if quiet else "json"
    network_mode = config.get("loadgen_network_mode", "bridge")
    loadgen_network = network if network_mode == "bridge" else f"container:{target_container}"
    target_url = (
        "http://target:8080/bench"
        if network_mode == "bridge"
        else "http://127.0.0.1:8080/bench"
    )
    args = [
        "docker",
        "run",
        "--rm",
        "--network",
        loadgen_network,
        "--cpuset-cpus",
        config["loadgen_cpus"],
        config["loadgen_image"],
        "-z",
        duration,
        "-c",
        str(config["connections"]),
        "--wait-ongoing-requests-after-deadline",
        "-t",
        config["request_timeout"],
        "--no-tui",
        "--output-format",
        output_format,
        target_url,
    ]
    result = command(args)
    return None if quiet else json.loads(result.stdout)


def result_row(
    service: str,
    scenario: str,
    repeat: int,
    oha: dict[str, Any],
    samples: list[dict[str, Any]],
) -> dict[str, Any]:
    if not samples:
        raise RuntimeError("no Docker resource samples were collected")

    metrics = oha.get("metrics", {})
    latency = metrics.get("latency_ms")
    if latency:
        requests_per_sec = float(metrics["requests_per_sec"])
        success_rate = float(metrics["success_rate"])
        p50 = float(latency["p50"])
        p95 = float(latency["p95"])
        p99 = float(latency["p99"])
    else:
        requests_per_sec = float(oha["summary"]["requestsPerSec"])
        success_rate = float(oha["summary"]["successRate"])
        p50 = float(oha["latencyPercentiles"]["p50"]) * 1000
        p95 = float(oha["latencyPercentiles"]["p95"]) * 1000
        p99 = float(oha["latencyPercentiles"]["p99"]) * 1000

    cpu_values = [float(sample["cpu_percent"]) for sample in samples]
    memory_values = [float(sample["memory_bytes"]) for sample in samples]
    cpu_mean = statistics.fmean(cpu_values)

    return {
        "service": service,
        "scenario": scenario,
        "repeat": repeat,
        "requests_per_sec": requests_per_sec,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "latency_p99_ms": p99,
        "cpu_mean_percent": cpu_mean,
        "cpu_peak_percent": max(cpu_values),
        "cpu_mean_cores": cpu_mean / 100,
        "memory_mean_mib": statistics.fmean(memory_values) / 1024**2,
        "memory_peak_mib": max(memory_values) / 1024**2,
        "error_rate": max(0.0, 1.0 - success_rate),
    }


def aggregate_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["service"]), str(row["scenario"]))].append(row)

    aggregated = []
    for (service, scenario), group in sorted(grouped.items()):
        summary: dict[str, Any] = {
            "service": service,
            "scenario": scenario,
            "repetitions": len(group),
        }
        for column in NUMERIC_COLUMNS:
            summary[f"{column}_median"] = statistics.median(float(row[column]) for row in group)
        aggregated.append(summary)
    return aggregated


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("cannot write an empty CSV")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def image_identity(image: str) -> dict[str, Any]:
    result = command(
        ["docker", "image", "inspect", image, "--format", "{{json .RepoDigests}}|{{.Id}}"],
    ).stdout.strip()
    digests_json, image_id = result.rsplit("|", 1)
    return {"tag": image, "id": image_id, "repo_digests": json.loads(digests_json)}


def environment_manifest(config: dict[str, Any], docker_info: dict[str, Any]) -> dict[str, Any]:
    images = {
        service: image_identity(image) for service, image in config["service_images"].items()
    }
    images["loadgen"] = image_identity(config["loadgen_image"])

    git = (
        command(["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=False)
        if shutil.which("git")
        else None
    )
    return {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform.uname()._asdict(),
        "python": sys.version,
        "docker": {
            "server_version": docker_info.get("ServerVersion"),
            "operating_system": docker_info.get("OperatingSystem"),
            "kernel_version": docker_info.get("KernelVersion"),
            "architecture": docker_info.get("Architecture"),
            "logical_cpus": docker_info.get("NCPU"),
            "memory_bytes": docker_info.get("MemTotal"),
        },
        "git_commit": git.stdout.strip() if git and git.returncode == 0 else None,
        "images": images,
        "config": config,
    }


def smoke(config: dict[str, Any]) -> None:
    docker_info = require_docker(config, formal=False)
    del docker_info
    network = f"ecosystem-http-smoke-{time.time_ns()}"
    command(["docker", "network", "create", network])
    try:
        for service in config["service_images"]:
            for scenario in config["scenarios"]:
                name, base_url = start_service(service, scenario, config, network)
                try:
                    verify_contract(name, base_url, config["health_timeout_seconds"])
                    print(f"contract ok: {service}/{scenario['name']}")
                finally:
                    remove_container(name)
    finally:
        command(["docker", "network", "rm", network], check=False)


def benchmark(config: dict[str, Any]) -> Path:
    docker_info = require_docker(config, formal=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    result_dir = ROOT / "results" / run_id
    raw_dir = result_dir / "raw"
    raw_dir.mkdir(parents=True)
    network = f"ecosystem-http-{run_id.lower()}"
    rows: list[dict[str, Any]] = []

    manifest = environment_manifest(config, docker_info)
    (result_dir / "environment.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    command(["docker", "network", "create", network])
    try:
        for scenario in config["scenarios"]:
            for service in config["service_images"]:
                for repeat in range(1, config["repetitions"] + 1):
                    label = f"{service}/{scenario['name']}/{repeat}"
                    print(f"running {label}", flush=True)
                    name, base_url = start_service(service, scenario, config, network)
                    try:
                        verify_contract(name, base_url, config["health_timeout_seconds"])
                        run_oha(
                            config,
                            network,
                            name,
                            config["warmup_duration"],
                            quiet=True,
                        )

                        sampler = StatsSampler(name)
                        sampler.start()
                        try:
                            oha = run_oha(
                                config,
                                network,
                                name,
                                config["duration"],
                                quiet=False,
                            )
                        finally:
                            samples = sampler.stop()

                        assert oha is not None
                        destination = raw_dir / service / scenario["name"]
                        destination.mkdir(parents=True, exist_ok=True)
                        (destination / f"repeat-{repeat}.oha.json").write_text(
                            json.dumps(oha, indent=2) + "\n", encoding="utf-8"
                        )
                        (destination / f"repeat-{repeat}.stats.json").write_text(
                            json.dumps(samples, indent=2) + "\n", encoding="utf-8"
                        )
                        rows.append(result_row(service, scenario["name"], repeat, oha, samples))
                    finally:
                        remove_container(name)

        write_csv(result_dir / "results.csv", rows)
        write_csv(result_dir / "summary.csv", aggregate_rows(rows))
        manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
        manifest["status"] = "complete"
        (result_dir / "environment.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return result_dir
    except Exception as error:
        (result_dir / "failure.json").write_text(
            json.dumps(
                {"failed_at": datetime.now(timezone.utc).isoformat(), "error": str(error)},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        raise
    finally:
        command(["docker", "network", "rm", network], check=False)


def summarize(result_dir: Path) -> None:
    rows = []
    with (result_dir / "results.csv").open(newline="", encoding="utf-8") as handle:
        rows.extend(csv.DictReader(handle))
    write_csv(result_dir / "summary.csv", aggregate_rows(rows))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Cross-language HTTP benchmark runner")
    root.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    subcommands = root.add_subparsers(dest="command", required=True)

    subcommands.add_parser("build", help="build service images and pull the load generator")

    smoke_parser = subcommands.add_parser("smoke", help="verify every service and workload contract")
    smoke_parser.add_argument("--skip-build", action="store_true")

    run_parser = subcommands.add_parser("run", help="run the complete benchmark")
    run_parser.add_argument("--skip-build", action="store_true")

    summarize_parser = subcommands.add_parser("summarize", help="regenerate summary.csv")
    summarize_parser.add_argument("result_dir", type=Path)
    return root


def main() -> None:
    args = parser().parse_args()
    try:
        config = load_config(args.config.resolve())
        if args.command == "build":
            require_docker(config, formal=False)
            build_images(config)
        elif args.command == "smoke":
            require_docker(config, formal=False)
            if not args.skip_build:
                build_images(config, pull_loadgen=False)
            smoke(config)
        elif args.command == "run":
            require_docker(config, formal=True)
            if not args.skip_build:
                build_images(config)
            result_dir = benchmark(config)
            print(f"results written to {result_dir}")
        elif args.command == "summarize":
            summarize(args.result_dir.resolve())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()

import sys
import unittest
from email.message import Message
from subprocess import CompletedProcess
from unittest.mock import patch

from bench.runner import aggregate_rows, assert_response, command, parse_bytes, result_row, run_oha


class RunnerTest(unittest.TestCase):
    def test_assert_response_accepts_optional_content_type_whitespace(self) -> None:
        for value in ("text/plain; charset=utf-8", "text/plain;charset=utf-8"):
            with self.subTest(value=value), patch("bench.runner.urllib.request.urlopen") as urlopen:
                response = urlopen.return_value.__enter__.return_value
                response.status = 200
                response.headers = Message()
                response.headers["Content-Type"] = value
                response.read.return_value = b"ok\n"
                assert_response("http://localhost/health", "ok\n")

    def test_command_reports_failure_without_captured_output(self) -> None:
        with self.assertRaisesRegex(RuntimeError, r"command failed \(7\)"):
            command([sys.executable, "-c", "raise SystemExit(7)"], capture=False)

    def test_oha_uses_the_supported_timeout_flag(self) -> None:
        config = {
            "connections": 32,
            "loadgen_cpus": "1",
            "loadgen_image": "ghcr.io/hatoo/oha:1.15.0",
            "loadgen_network_mode": "bridge",
            "request_timeout": "10s",
        }
        completed = CompletedProcess([], 0, stdout="{}", stderr="")

        with patch("bench.runner.command", return_value=completed) as execute:
            run_oha(config, "benchmark-network", "target-container", "1s", quiet=True)

        arguments = execute.call_args.args[0]
        self.assertIn("-t", arguments)
        self.assertNotIn("--timeout", arguments)
        self.assertIn("benchmark-network", arguments)

    def test_oha_can_share_the_target_network_namespace(self) -> None:
        config = {
            "connections": 32,
            "loadgen_cpus": "1",
            "loadgen_image": "ghcr.io/hatoo/oha:1.15.0",
            "loadgen_network_mode": "container",
            "request_timeout": "10s",
        }
        completed = CompletedProcess([], 0, stdout="{}", stderr="")

        with patch("bench.runner.command", return_value=completed) as execute:
            run_oha(config, "unused-network", "target-container", "1s", quiet=True)

        arguments = execute.call_args.args[0]
        self.assertIn("container:target-container", arguments)
        self.assertIn("http://127.0.0.1:8080/bench", arguments)

    def test_parse_bytes_supports_binary_and_decimal_units(self) -> None:
        self.assertEqual(parse_bytes("1KiB"), 1024)
        self.assertEqual(parse_bytes("1.5MB"), 1_500_000)

    def test_result_row_uses_oha_metrics(self) -> None:
        oha = {
            "metrics": {
                "requests_per_sec": 1000,
                "success_rate": 0.99,
                "latency_ms": {"p50": 1, "p95": 2, "p99": 3},
            }
        }
        samples = [
            {"cpu_percent": 100, "memory_bytes": 10 * 1024**2},
            {"cpu_percent": 200, "memory_bytes": 12 * 1024**2},
        ]
        row = result_row("go", "empty", 1, oha, samples)

        self.assertEqual(row["cpu_mean_cores"], 1.5)
        self.assertEqual(row["memory_peak_mib"], 12)
        self.assertAlmostEqual(row["error_rate"], 0.01)

    def test_aggregate_rows_uses_median(self) -> None:
        rows = []
        for repeat, rps in enumerate((100, 1000, 200), start=1):
            row = {"service": "go", "scenario": "empty", "repeat": repeat}
            row.update({column: rps for column in (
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
            )})
            rows.append(row)

        summary = aggregate_rows(rows)
        self.assertEqual(summary[0]["requests_per_sec_median"], 200)
        self.assertEqual(summary[0]["repetitions"], 3)


if __name__ == "__main__":
    unittest.main()

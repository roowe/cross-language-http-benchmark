import { Buffer } from "node:buffer";
import { expect, test } from "bun:test";
import { benchHandler, hashChain } from "./main";

test("matches the SHA-256 chain test vectors", () => {
  const seed = Buffer.from("hello world", "utf-8");
  expect(hashChain(seed, 1).toString("hex")).toBe(
    "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9",
  );
  expect(hashChain(seed, 2).toString("hex")).toBe(
    "bc62d4b80d9e36da29c16c5d4d9f11731f36052c72401a76c23c0fb5a9b74423",
  );
});

test("rejects invalid workloads at startup", () => {
  expect(() => benchHandler({ BENCH_WORKLOAD: "unknown" })).toThrow("BENCH_WORKLOAD");
  expect(() => benchHandler({ BENCH_WORKLOAD: "wait", BENCH_WAIT_MS: "-1" })).toThrow("BENCH_WAIT_MS");
  expect(() => benchHandler({ BENCH_WORKLOAD: "hash", BENCH_HASH_ITERATIONS: "0" })).toThrow(
    "BENCH_HASH_ITERATIONS",
  );
});

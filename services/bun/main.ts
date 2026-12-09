import { Buffer } from "node:buffer";

const contentType = { "Content-Type": "text/plain; charset=utf-8" };
const benchBody = "hello world\n";
const hashSeed = Buffer.from("hello world", "utf-8");

type Environment = Record<string, string | undefined>;

function text(body: string, status = 200): Response {
  return new Response(body, { status, headers: contentType });
}

function nonNegativeEnv(env: Environment, name: string, fallback: number): number {
  const raw = env[name];
  if (raw === undefined) return fallback;

  const value = Number(raw);
  if (!/^[0-9]+$/.test(raw) || !Number.isSafeInteger(value)) {
    throw new Error(`${name} must be a non-negative integer; got ${JSON.stringify(raw)}`);
  }
  return value;
}

export function hashChain(seed: Uint8Array, iterations: number): Buffer {
  const hasher = new Bun.CryptoHasher("sha256");
  // Bun requires a 64-byte destination even when the digest is shorter.
  const output = Buffer.alloc(64);
  const state = output.subarray(0, hasher.byteLength);
  hasher.update(seed).digest(output);
  for (let iteration = 1; iteration < iterations; iteration++) {
    hasher.update(state).digest(output);
  }
  return state;
}

export function benchHandler(env: Environment): () => Response | Promise<Response> {
  const mode = env.BENCH_WORKLOAD ?? "empty";
  switch (mode) {
    case "empty":
      return () => text(benchBody);
    case "wait": {
      const milliseconds = nonNegativeEnv(env, "BENCH_WAIT_MS", 10);
      return async () => {
        await Bun.sleep(milliseconds);
        return text(benchBody);
      };
    }
    case "hash": {
      const iterations = nonNegativeEnv(env, "BENCH_HASH_ITERATIONS", 1000);
      if (iterations === 0) {
        throw new Error("BENCH_HASH_ITERATIONS must be greater than zero for hash workload");
      }
      const expected = hashChain(hashSeed, iterations);
      return () => {
        if (hashChain(hashSeed, iterations).equals(expected)) {
          return text(benchBody);
        }
        return text("workload verification failed\n", 500);
      };
    }
    default:
      throw new Error(`BENCH_WORKLOAD must be empty, wait, or hash; got ${JSON.stringify(mode)}`);
  }
}

if (import.meta.main) {
  const port = nonNegativeEnv(Bun.env, "PORT", 8080);
  if (port < 1 || port > 65535) throw new Error("PORT must be between 1 and 65535");

  Bun.serve({
    hostname: "0.0.0.0",
    port,
    routes: {
      "/health": { GET: () => text("ok\n") },
      "/bench": { GET: benchHandler(Bun.env) },
    },
    fetch: () => new Response(null, { status: 404 }),
  });
}

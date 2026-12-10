package benchmark;

import java.nio.charset.StandardCharsets;
import java.security.DigestException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Map;

sealed interface Workload {
    record Empty() implements Workload {}

    record Wait(int milliseconds) implements Workload {}

    final class Hash implements Workload {
        private static final byte[] SEED = "hello world".getBytes(StandardCharsets.UTF_8);

        private final int iterations;
        private final byte[] expected;

        Hash(int iterations) {
            this.iterations = iterations;
            expected = hashChain(SEED, iterations);
        }

        boolean verify() {
            return MessageDigest.isEqual(hashChain(SEED, iterations), expected);
        }
    }

    static Workload load(Map<String, String> env) {
        String mode = env.getOrDefault("BENCH_WORKLOAD", "empty");
        return switch (mode) {
            case "empty" -> new Empty();
            case "wait" -> new Wait(nonNegativeEnv(env, "BENCH_WAIT_MS", 10));
            case "hash" -> {
                int iterations = nonNegativeEnv(env, "BENCH_HASH_ITERATIONS", 1000);
                if (iterations == 0) {
                    throw new IllegalArgumentException("BENCH_HASH_ITERATIONS must be greater than zero for hash workload");
                }
                yield new Hash(iterations);
            }
            default -> throw new IllegalArgumentException("BENCH_WORKLOAD must be empty, wait, or hash; got '" + mode + "'");
        };
    }

    static byte[] hashChain(byte[] seed, int iterations) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] state = digest.digest(seed);
            for (int round = 1; round < iterations; round++) {
                digest.update(state);
                digest.digest(state, 0, state.length);
            }
            return state;
        } catch (NoSuchAlgorithmException | DigestException error) {
            throw new IllegalStateException("SHA-256 computation failed", error);
        }
    }

    static int nonNegativeEnv(Map<String, String> env, String name, int fallback) {
        String raw = env.get(name);
        if (raw == null) {
            return fallback;
        }

        String message = name + " must be a non-negative integer; got '" + raw + "'";
        int value;
        try {
            value = Integer.parseInt(raw);
        } catch (NumberFormatException error) {
            throw new IllegalArgumentException(message, error);
        }
        if (value < 0) {
            throw new IllegalArgumentException(message);
        }
        return value;
    }
}

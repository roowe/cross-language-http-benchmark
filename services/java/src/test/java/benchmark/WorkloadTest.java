package benchmark;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.HexFormat;
import java.util.Map;
import org.junit.jupiter.api.Test;

class WorkloadTest {
    @Test
    void matchesSha256VectorsForOneAndTwoRounds() {
        byte[] seed = "hello world".getBytes(StandardCharsets.UTF_8);
        var hex = HexFormat.of();
        assertEquals("b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9",
                hex.formatHex(Workload.hashChain(seed, 1)));
        assertEquals("bc62d4b80d9e36da29c16c5d4d9f11731f36052c72401a76c23c0fb5a9b74423",
                hex.formatHex(Workload.hashChain(seed, 2)));
    }

    @Test
    void loadsDefaultAndExplicitWorkloads() {
        assertEquals(new Workload.Empty(), Workload.load(Map.of()));
        assertEquals(new Workload.Wait(10), Workload.load(Map.of("BENCH_WORKLOAD", "wait")));
        assertEquals(new Workload.Wait(0), Workload.load(Map.of("BENCH_WORKLOAD", "wait", "BENCH_WAIT_MS", "0")));
        var hash = assertInstanceOf(Workload.Hash.class, Workload.load(Map.of("BENCH_WORKLOAD", "hash")));
        assertTrue(hash.verify());
    }

    @Test
    void rejectsInvalidWorkloadConfiguration() {
        assertThrows(IllegalArgumentException.class, () -> Workload.load(Map.of("BENCH_WORKLOAD", "unknown")));
        assertThrows(IllegalArgumentException.class, () -> Workload.load(Map.of("BENCH_WORKLOAD", "wait", "BENCH_WAIT_MS", "-1")));
        assertThrows(IllegalArgumentException.class, () -> Workload.load(Map.of("BENCH_WORKLOAD", "wait", "BENCH_WAIT_MS", "invalid")));
        assertThrows(IllegalArgumentException.class, () -> Workload.load(Map.of("BENCH_WORKLOAD", "hash", "BENCH_HASH_ITERATIONS", "0")));
    }
}

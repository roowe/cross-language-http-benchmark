package benchmark

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Test

class WorkloadTest {
    @Test
    fun `matches SHA-256 vectors for one and two rounds`() {
        val seed = "hello world".toByteArray(Charsets.UTF_8)
        assertEquals("b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9", hashChain(seed, 1).toHexString())
        assertEquals("bc62d4b80d9e36da29c16c5d4d9f11731f36052c72401a76c23c0fb5a9b74423", hashChain(seed, 2).toHexString())
    }

    @Test
    fun `loads default and explicit workloads`() {
        assertEquals(Workload.Empty, loadWorkload(emptyMap()))
        assertEquals(Workload.Wait(10), loadWorkload(mapOf("BENCH_WORKLOAD" to "wait")))
        assertEquals(Workload.Wait(0), loadWorkload(mapOf("BENCH_WORKLOAD" to "wait", "BENCH_WAIT_MS" to "0")))
    }

    @Test
    fun `rejects invalid workloads`() {
        for (env in listOf(
            mapOf("BENCH_WORKLOAD" to "unknown"),
            mapOf("BENCH_WORKLOAD" to "wait", "BENCH_WAIT_MS" to "-1"),
            mapOf("BENCH_WORKLOAD" to "hash", "BENCH_HASH_ITERATIONS" to "0"),
        )) {
            assertThrows(IllegalArgumentException::class.java) { loadWorkload(env) }
        }
    }
}

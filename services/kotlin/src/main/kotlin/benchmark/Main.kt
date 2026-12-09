package benchmark

import io.javalin.Javalin
import io.javalin.http.Context
import io.javalin.http.Handler
import java.security.MessageDigest
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit

private const val CONTENT_TYPE = "text/plain; charset=utf-8"
private const val BENCH_BODY = "hello world\n"
private val hashSeed = "hello world".toByteArray(Charsets.UTF_8)

fun main() {
    val env = System.getenv()
    val port = nonNegativeEnv(env, "PORT", 8080)
    require(port in 1..65535) { "PORT must be between 1 and 65535" }
    val bench = benchHandler(loadWorkload(env))

    Javalin.create { config ->
        config.startup.showJavalinBanner = false
        config.routes.get("/health") { ctx -> ctx.text(200, "ok\n") }
        config.routes.get("/bench", bench)
    }.start("0.0.0.0", port)
}

internal sealed interface Workload {
    data object Empty : Workload
    data class Wait(val milliseconds: Int) : Workload
    class Hash(val iterations: Int) : Workload {
        private val expected = hashChain(hashSeed, iterations)

        fun verify(): Boolean = MessageDigest.isEqual(hashChain(hashSeed, iterations), expected)
    }
}

internal fun loadWorkload(env: Map<String, String>): Workload = when (val mode = env["BENCH_WORKLOAD"] ?: "empty") {
    "empty" -> Workload.Empty
    "wait" -> Workload.Wait(nonNegativeEnv(env, "BENCH_WAIT_MS", 10))
    "hash" -> {
        val iterations = nonNegativeEnv(env, "BENCH_HASH_ITERATIONS", 1000)
        require(iterations > 0) { "BENCH_HASH_ITERATIONS must be greater than zero for hash workload" }
        Workload.Hash(iterations)
    }
    else -> throw IllegalArgumentException("BENCH_WORKLOAD must be empty, wait, or hash; got '$mode'")
}

private fun benchHandler(workload: Workload): Handler = when (workload) {
    Workload.Empty -> Handler { ctx -> ctx.text(200, BENCH_BODY) }
    is Workload.Wait -> {
        val timer = CompletableFuture.delayedExecutor(workload.milliseconds.toLong(), TimeUnit.MILLISECONDS)
        Handler { ctx -> ctx.future { CompletableFuture.runAsync({ ctx.text(200, BENCH_BODY) }, timer) } }
    }
    is Workload.Hash -> Handler { ctx ->
        if (workload.verify()) {
            ctx.text(200, BENCH_BODY)
        } else {
            ctx.text(500, "workload verification failed\n")
        }
    }
}

internal fun hashChain(seed: ByteArray, iterations: Int): ByteArray {
    val digest = MessageDigest.getInstance("SHA-256")
    val state = digest.digest(seed)
    repeat(iterations - 1) {
        digest.update(state)
        digest.digest(state, 0, state.size)
    }
    return state
}

private fun Context.text(status: Int, body: String) {
    status(status).contentType(CONTENT_TYPE).result(body)
}

private fun nonNegativeEnv(env: Map<String, String>, name: String, fallback: Int): Int {
    val raw = env[name] ?: return fallback
    val value = raw.toIntOrNull()
    require(value != null && value >= 0) { "$name must be a non-negative integer; got '$raw'" }
    return value
}

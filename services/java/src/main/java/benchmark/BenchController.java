package benchmark;

import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class BenchController {
    private static final MediaType TEXT = MediaType.parseMediaType("text/plain; charset=utf-8");
    private static final ResponseEntity<String> HEALTH = ResponseEntity.ok().contentType(TEXT).body("ok\n");
    private static final ResponseEntity<String> BENCH_OK = ResponseEntity.ok().contentType(TEXT).body("hello world\n");
    private static final ResponseEntity<String> BENCH_FAILED = ResponseEntity.internalServerError()
            .contentType(TEXT)
            .body("workload verification failed\n");

    private final Supplier<Object> benchResponse;

    BenchController(Workload workload) {
        benchResponse = switch (workload) {
            case Workload.Empty ignored -> () -> BENCH_OK;
            case Workload.Wait wait -> {
                var timer = CompletableFuture.delayedExecutor(wait.milliseconds(), TimeUnit.MILLISECONDS);
                yield () -> CompletableFuture.supplyAsync(() -> BENCH_OK, timer);
            }
            case Workload.Hash hash -> () -> hash.verify() ? BENCH_OK : BENCH_FAILED;
        };
    }

    @GetMapping("/health")
    public ResponseEntity<String> health() {
        return HEALTH;
    }

    @GetMapping("/bench")
    public Object bench() {
        // Only the wait workload returns a future for asynchronous MVC dispatch.
        return benchResponse.get();
    }
}

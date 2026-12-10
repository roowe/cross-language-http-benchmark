package benchmark;

import java.util.Map;
import org.springframework.boot.Banner;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;

@SpringBootApplication(proxyBeanMethods = false)
public class Main {
    public static void main(String[] args) {
        int port = Workload.nonNegativeEnv(System.getenv(), "PORT", 8080);
        if (port < 1 || port > 65535) {
            throw new IllegalArgumentException("PORT must be between 1 and 65535");
        }

        var application = new SpringApplication(Main.class);
        application.setBannerMode(Banner.Mode.OFF);
        application.setDefaultProperties(Map.of("server.address", "0.0.0.0", "server.port", port));
        application.run(args);
    }

    @Bean
    Workload workload() {
        return Workload.load(System.getenv());
    }
}

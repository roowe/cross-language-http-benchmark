FROM eclipse-temurin:25.0.4.1_1-jdk-noble AS build

WORKDIR /src
COPY --chmod=755 gradlew ./
COPY gradle ./gradle
COPY settings.gradle.kts build.gradle.kts ./
COPY src ./src
RUN ./gradlew --no-daemon test installDist

FROM eclipse-temurin:25.0.4.1_1-jre-noble
COPY --from=build /src/build/install/bench-server/lib /app/lib
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java", "-cp", "/app/lib/*", "benchmark.MainKt"]

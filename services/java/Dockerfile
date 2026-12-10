FROM maven:3.10.2-eclipse-temurin-25 AS build

WORKDIR /src
COPY pom.xml ./
COPY src ./src
RUN mvn --batch-mode --no-transfer-progress verify

FROM eclipse-temurin:25.0.4.1_1-jre-noble
COPY --from=build /src/target/bench-server.jar /app/bench-server.jar
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/bench-server.jar"]

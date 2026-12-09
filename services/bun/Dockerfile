FROM oven/bun:1.4.0-slim

WORKDIR /app
COPY main.ts main.test.ts ./
RUN bun test

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["bun", "run", "main.ts"]

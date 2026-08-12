FROM rust:1.97.1-bookworm AS build

WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo test --locked --release && cargo build --locked --release

FROM debian:bookworm-slim
RUN useradd --system --uid 10001 --no-create-home bench
COPY --from=build /src/target/release/bench-server /usr/local/bin/bench-server
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/bench-server"]

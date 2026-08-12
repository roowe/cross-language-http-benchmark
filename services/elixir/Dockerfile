FROM elixir:1.20.1-otp-29-slim AS build

ENV MIX_ENV=prod
WORKDIR /src
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*
ENV HEX_CACERTS_PATH=/etc/ssl/certs/ca-certificates.crt
RUN mix local.hex --force && mix local.rebar --force
COPY mix.exs mix.lock ./
RUN mix deps.get --only prod && mix deps.compile
COPY lib ./lib
COPY test ./test
RUN MIX_ENV=test mix test && MIX_ENV=prod mix compile && MIX_ENV=prod mix release

FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates libncurses6 libstdc++6 openssl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home bench
WORKDIR /app
COPY --from=build /src/_build/prod/rel/bench_server ./
USER 10001:10001
ENV HOME=/app
EXPOSE 8080
ENTRYPOINT ["/app/bin/bench_server", "start"]

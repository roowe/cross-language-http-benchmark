FROM golang:1.26.5-bookworm AS build

WORKDIR /src
COPY go.mod ./
COPY main.go main_test.go ./
RUN go test ./... && CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/bench-server .

FROM scratch
COPY --from=build /out/bench-server /bench-server
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/bench-server"]

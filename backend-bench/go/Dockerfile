ARG BUILD_IMAGE=golang:1.27
FROM ${BUILD_IMAGE} AS build
WORKDIR /src
COPY go.mod go.su[m] ./
COPY main.go ./
RUN test -f go.sum || go mod tidy
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /app .

FROM debian:bookworm-slim
COPY --from=build /app /app
CMD ["/app"]

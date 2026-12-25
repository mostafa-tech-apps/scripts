ARG BUILD_IMAGE=rust:1-slim-bookworm
FROM ${BUILD_IMAGE} AS build
WORKDIR /src
COPY Cargo.toml Cargo.loc[k] ./
COPY src ./src
RUN cargo build --release

FROM debian:bookworm-slim
COPY --from=build /src/target/release/bench /app
CMD ["/app"]

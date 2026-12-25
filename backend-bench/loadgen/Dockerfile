ARG GO_IMAGE=golang:1.27
ARG BASE_IMAGE=ubuntu:24.04
FROM ${GO_IMAGE} AS build
WORKDIR /src
COPY sessions/ ./
RUN CGO_ENABLED=0 go build -o /sessions .

FROM ${BASE_IMAGE}
RUN apt-get update -qq && apt-get install -y -qq wrk >/dev/null
COPY --from=build /sessions /usr/local/bin/sessions
COPY wrk.lua /wrk.lua
CMD ["sleep", "infinity"]

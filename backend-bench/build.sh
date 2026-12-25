#!/bin/sh
set -e
cd "$(dirname "$0")"
for n in go rust java dotnet dotnet-mvc nest loadgen; do
  docker build -t "bench-$n" "$n"
done

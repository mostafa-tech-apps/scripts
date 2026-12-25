# Backend benchmark

The same small API in Rust (Axum), Go (Gin), Java (Spring Boot and Quarkus), .NET (minimal APIs and
controllers) and NestJS (Express), tested under identical Docker limits, with and without a
Redis cache.

**Results:** [tables](results/RESULTS.md) · raw data in `results/data/`

![Charts](results/charts.png)

## What is tested

| Endpoint | Work |
|---|---|
| `GET /json` | Small fixed JSON response |
| `GET /items/:id` | Postgres read by primary key; the only endpoint that uses Redis (60 s expiry) |
| `POST /items` | Postgres insert |
| `GET /cpu` | Count the primes up to 100,000 |

- **Throughput:** `wrk`, 100 connections, 30 s warmup, median of three 15 s runs.
- **Sessions:** each session keeps one connection open and reads an item every 5 s. A level fails
  on more than 1% errors, p99 above 1 s, or the server dying.
- **Limits:** server on 2 CPUs with 1 GB (and 256 MB for a second session test). Postgres, Redis
  and the load generator share 2 other CPUs.
- **Same for all:** 20 database connections in total, prepared statements, no request logging.

## Limits of these results

- Quarkus was added in a later session. Spring Boot was measured again beside it, and its throughput
  came out up to about 25% higher than the first time, so compare Quarkus with that rerun.
- Quarkus's Redis client needed a larger pool (20, and a longer wait queue): its defaults rejected
  requests under this load.
- Everything ran on one 4-CPU cloud machine, so absolute numbers will differ elsewhere.
  Differences under about 15% are noise.
- The machine allowed 20,000 open files per process, so 19,000 sessions was the ceiling at 1 GB.
  `run.py` goes up to 100,000 where the host allows it.
- Postgres ran with `synchronous_commit=off`, which makes writes faster than with its default.
- There is no authentication, validation, logging, tracing or ORM.
- Settings that matter: Java uses virtual threads, G1 and a heap of up to 70% of memory; NestJS
  runs two processes; Rust is built with link-time optimisation. Database and Redis libraries
  otherwise use mostly default settings.

## Run it

Needs Docker, Python 3 and at least 4 CPUs.

```sh
./build.sh
bench/run.py                    # everything, or e.g. bench/run.py go rust
CACHE=1 TAG=-cache bench/run.py # with Redis
MEMORY=256m TAG=-256m TESTS=sessions LEVELS=1000,2500,5000,7500,10000,12500,15000,17500,19000 bench/run.py
CACHE=1 MEMORY=256m TAG=-cache-256m TESTS=sessions LEVELS=1000,2500,5000,7500,10000,12500,15000,17500,19000 bench/run.py
cp results/raw/*.json results/data/ && bench/report.py   # needs all four runs
```

`report.py` writes `results/RESULTS.md` and `results/charts.html`; `charts.png` is a screenshot of
that page.

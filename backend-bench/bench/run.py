#!/usr/bin/env python3
"""Benchmark every backend under identical Docker limits.

Usage: bench/run.py [go rust java dotnet nest]
Needs: Docker, cgroup v1 or v2, at least 4 CPUs, and images built by build.sh.
"""
import json
import math
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
ALL = ["go", "rust", "java", "java-quarkus", "dotnet", "dotnet-mvc", "nest"]

SERVER_CPUS = os.getenv("SERVER_CPUS", "0,1")
OTHER_CPUS = os.getenv("OTHER_CPUS", "2,3")  # Postgres and load generator
MEMORY = os.getenv("MEMORY", "1g")

WARMUP = int(os.getenv("WARMUP", "30"))
DURATION = int(os.getenv("DURATION", "15"))
REPEATS = int(os.getenv("REPEATS", "3"))
CONNECTIONS = int(os.getenv("CONNECTIONS", "100"))
LEVELS = [int(x) for x in os.getenv(
    "LEVELS", "1000,5000,10000,20000,30000,40000,60000,80000,100000").split(",")]
# Containers cannot exceed the host's hard open-file limit, so neither can the tests.
NOFILE = min(int(os.getenv("NOFILE", "1000000")),
             resource.getrlimit(resource.RLIMIT_NOFILE)[1] % (1 << 31))
PER_LOADGEN = min(50000, NOFILE - 500)  # sessions per load generator process
TAG = os.getenv("TAG", "")  # suffix for the raw result files
CACHE = os.getenv("CACHE") == "1"  # put Redis in front of item reads

SCENARIOS = [("json", "get", "/json"), ("db_read", "item", "/items/1"),
             ("db_write", "post", "/items"), ("cpu", "get", "/cpu")]


def sh(*args, check=True):
    p = subprocess.run(args, capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError(f"{' '.join(args)}\n{p.stderr}")
    return p.stdout.strip()


def cleanup():
    sh("docker", "rm", "-f", "server", "db", "redis", "load1", "load2", check=False)


class Cgroup:
    def __init__(self, name):
        cid = sh("docker", "inspect", "-f", "{{.Id}}", name)
        pid = sh("docker", "inspect", "-f", "{{.State.Pid}}", name)
        paths = {}
        for line in Path(f"/proc/{pid}/cgroup").read_text().splitlines():
            _, controllers, path = line.split(":", 2)
            paths[controllers] = path
        base = Path("/sys/fs/cgroup")
        self.v1 = (base / "memory").is_dir()
        if self.v1:
            self.mem = base / "memory" / f"docker/{cid}"
            cpu_dir = "cpuacct" if (base / "cpuacct").is_dir() else "cpu,cpuacct"
            self.cpu = base / cpu_dir / f"docker/{cid}"
        else:
            self.mem = self.cpu = base / paths[""].lstrip("/")

    def memory_mb(self):
        stat = dict(l.split() for l in (self.mem / "memory.stat").read_text().splitlines())
        if self.v1:
            used = int((self.mem / "memory.usage_in_bytes").read_text())
            used -= int(stat.get("total_inactive_file", 0))
        else:
            used = int((self.mem / "memory.current").read_text())
            used -= int(stat.get("inactive_file", 0))
        return used / 1048576

    def cpu_seconds(self):
        if self.v1:
            return int((self.cpu / "cpuacct.usage").read_text()) / 1e9
        stat = dict(l.split() for l in (self.cpu / "cpu.stat").read_text().splitlines())
        return int(stat["usage_usec"]) / 1e6


class Monitor:
    """Samples peak memory and average CPU cores for several containers."""

    def __init__(self, **groups):
        self.groups = groups

    def __enter__(self):
        self.peak = {k: 0.0 for k in self.groups}
        self.stop = threading.Event()
        self.t0 = time.time()
        self.cpu0 = {k: g.cpu_seconds() for k, g in self.groups.items()}
        self.thread = threading.Thread(target=self.sample)
        self.thread.start()
        return self

    def sample(self):
        while not self.stop.wait(0.25):
            for k, g in self.groups.items():
                try:
                    self.peak[k] = max(self.peak[k], g.memory_mb())
                except (OSError, ValueError):
                    pass

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        elapsed = time.time() - self.t0
        self.cores, self.cpu_s = {}, {}
        for k, g in self.groups.items():
            try:
                self.cpu_s[k] = g.cpu_seconds() - self.cpu0[k]
            except OSError:
                self.cpu_s[k] = 0.0
            self.cores[k] = self.cpu_s[k] / elapsed


def http_ok(path):
    return subprocess.run(
        ["docker", "exec", "load1", "bash", "-c",
         f"exec 3<>/dev/tcp/server/8080 && printf 'GET {path} HTTP/1.1\\r\\nHost: s\\r\\n"
         "Connection: close\\r\\n\\r\\n' >&3 && head -n1 <&3 | grep -q 200"],
        capture_output=True).returncode == 0


def start(name):
    cleanup()
    url = "postgres://bench:bench@db:5432/bench?sslmode=disable"
    env = {
        "go": url,
        "rust": url,
        "nest": url.replace("?sslmode=disable", ""),
        "java": None,
        "dotnet": "Host=db;Database=bench;Username=bench;Password=bench;"
                  "Maximum Pool Size=20;Max Auto Prepare=10",
    }[name.removesuffix("-mvc").removesuffix("-quarkus")]
    sh("docker", "run", "-d", "--name", "db", "--network", "bench",
       "--cpuset-cpus", OTHER_CPUS, "--shm-size", "256m",
       "-e", "POSTGRES_USER=bench", "-e", "POSTGRES_PASSWORD=bench", "-e", "POSTGRES_DB=bench",
       "-v", f"{ROOT}/db/init.sql:/docker-entrypoint-initdb.d/init.sql:ro",
       "postgres:17", "-c", "synchronous_commit=off")
    for _ in range(120):
        if sh("docker", "exec", "db", "psql", "-h", "127.0.0.1", "-U", "bench", "-tAc",
              "select count(*) from items", check=False) == "10000":
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("database did not start")
    if CACHE:
        sh("docker", "run", "-d", "--name", "redis", "--network", "bench",
           "--cpuset-cpus", OTHER_CPUS, "redis:8", "redis-server", "--save", "", "--appendonly", "no")
        for _ in range(120):
            if sh("docker", "exec", "redis", "redis-cli", "ping", check=False) == "PONG":
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("redis did not start")
    for lg in ("load1", "load2"):
        sh("docker", "run", "-d", "--name", lg, "--network", "bench",
           "--cpuset-cpus", OTHER_CPUS, "--ulimit", f"nofile={NOFILE}:{NOFILE}",
           "--sysctl", "net.ipv4.ip_local_port_range=1024 65535", "bench-loadgen")
    envs = ["-e", f"DATABASE_URL={env}"] if env else [
        "-e", "SPRING_DATASOURCE_URL=jdbc:postgresql://db:5432/bench",
        "-e", "SPRING_DATASOURCE_USERNAME=bench", "-e", "SPRING_DATASOURCE_PASSWORD=bench"]
    if CACHE:
        envs += ["-e", "REDIS_HOST=redis"]
    t0 = time.time()
    sh("docker", "run", "-d", "--name", "server", "--network", "bench",
       "--cpuset-cpus", SERVER_CPUS, "--memory", MEMORY, "--memory-swap", MEMORY,
       "--ulimit", f"nofile={NOFILE}:{NOFILE}",
       "--sysctl", "net.core.somaxconn=4096", "--sysctl", "net.ipv4.tcp_max_syn_backlog=8192",
       *envs, f"bench-{name}")
    while not http_ok("/json"):
        if time.time() - t0 > 60:
            raise RuntimeError(sh("docker", "logs", "server"))
        time.sleep(0.05)
    startup = time.time() - t0
    for path in ("/items/1", "/cpu"):
        if not http_ok(path):
            raise RuntimeError(f"{name} {path} failed\n" + sh("docker", "logs", "server"))
    return startup


def wrk(mode, path, seconds):
    out = sh("docker", "exec", "-e", f"MODE={mode}", "load1", "wrk", "-t2",
             f"-c{CONNECTIONS}", f"-d{seconds}s", "--timeout", "5s", "-s", "/wrk.lua",
             f"http://server:8080{path}")
    return json.loads(next(l for l in out.splitlines() if l.startswith("RESULT "))[7:])


def throughput(groups):
    result = {}
    for scenario, mode, path in SCENARIOS:
        wrk(mode, path, WARMUP)
        runs = []
        for _ in range(REPEATS):
            with Monitor(**groups) as m:
                r = wrk(mode, path, DURATION)
            r["rps"] = r["requests"] / r["seconds"]
            r["peak_mb"] = m.peak["server"]
            r["cores"] = m.cores["server"]
            r["db_cores"] = m.cores["db"]
            r["load_cores"] = m.cores["load1"]
            r["redis_cores"] = m.cores.get("redis", 0.0)
            r["cpu_ms_per_1k"] = m.cpu_s["server"] * 1e6 / max(r["requests"], 1)
            runs.append(r)
        result[scenario] = {"median": sorted(runs, key=lambda x: x["rps"])[len(runs) // 2],
                            "runs": runs}
        med = result[scenario]["median"]
        print(f"  {scenario:9} {med['rps']:>9.0f} rps  p99 {med['p99_ms']:.1f}ms  "
              f"{med['peak_mb']:.0f}MB  {med['cores']:.2f} cores", flush=True)
    return result


def session_level(n, groups):
    parts = math.ceil(n / PER_LOADGEN)
    ramp = max(20, n // 2000)
    with Monitor(**groups) as m:
        procs = [subprocess.Popen(
            ["docker", "exec", f"load{i % 2 + 1}", "sessions", f"-n={n // parts}",
             f"-ramp={ramp}s", "-think=5s", "-hold=30s"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(parts)]
        outs = [p.communicate(timeout=ramp + 150) for p in procs]
    rs = []
    for p, (out, err) in zip(procs, outs):
        if p.returncode:
            raise RuntimeError(f"load generator failed: {err[-500:]}")
        rs.append(json.loads(out))
    r = {k: sum(x[k] for x in rs) for k in
         ("sessions", "open", "ok", "connect_errors", "request_errors", "bad_status", "rps")}
    r["p50_ms"] = max(x["p50_ms"] for x in rs)
    r["p99_ms"] = max(x["p99_ms"] for x in rs)
    errors = r["connect_errors"] + r["request_errors"] + r["bad_status"]
    r["error_rate"] = errors / max(errors + r["ok"], 1)
    r["peak_mb"] = m.peak["server"]
    r["cores"] = m.cores["server"]
    r["db_cores"] = m.cores["db"]
    state = json.loads(sh("docker", "inspect", "-f", "{{json .State}}", "server"))
    r["oom"], r["alive"] = state["OOMKilled"], state["Running"]
    r["passed"] = (r["alive"] and not r["oom"] and r["error_rate"] <= 0.01
                   and r["p99_ms"] <= 1000 and r["open"] >= 0.99 * n)
    return r


def main():
    names = sys.argv[1:] or ALL
    RAW.mkdir(parents=True, exist_ok=True)
    sh("docker", "network", "create", "bench", check=False)
    mode = os.getenv("TESTS", "throughput,sessions").split(",")
    try:
        for name in names:
            out = RAW / f"{name}{TAG}.json"
            data = json.loads(out.read_text()) if out.exists() else {}
            if "throughput" in mode:
                print(f"== {name}: throughput", flush=True)
                data["startup_s"] = start(name)
                time.sleep(5)
                data["idle_mb"] = Cgroup("server").memory_mb()
                groups = {k: Cgroup(k) for k in ("server", "db", "load1")}
                if CACHE:
                    groups["redis"] = Cgroup("redis")
                data["throughput"] = throughput(groups)
                if CACHE:  # proof that the cache was actually used
                    info = sh("docker", "exec", "redis", "redis-cli", "info", "stats")
                    stats = dict(l.split(":", 1) for l in info.splitlines() if ":" in l)
                    data["cache_hits"] = int(stats["keyspace_hits"])
                    data["cache_misses"] = int(stats["keyspace_misses"])
                out.write_text(json.dumps(data, indent=2))
            if "sessions" in mode:
                print(f"== {name}: sessions", flush=True)
                data["sessions"] = []
                for n in [x for x in LEVELS if x < NOFILE - 500]:
                    # Fresh containers per level, so one level cannot affect the next.
                    start(name)
                    try:
                        wrk("item", "/items/1", 15)
                    except RuntimeError:
                        pass  # a dead server is detected below
                    state = json.loads(sh("docker", "inspect", "-f", "{{json .State}}", "server"))
                    if state["Running"]:
                        groups = {k: Cgroup(k) for k in ("server", "db")}
                        r = session_level(n, groups)
                    else:  # died during warm-up, before any session connected
                        r = {"sessions": n, "rps": 0, "p99_ms": 0, "error_rate": 1.0,
                             "peak_mb": 0, "cores": 0, "oom": state["OOMKilled"],
                             "alive": False, "passed": False, "died_in_warmup": True}
                    data["sessions"].append(r)
                    out.write_text(json.dumps(data, indent=2))
                    print(f"  {n:>6}: {'ok  ' if r['passed'] else 'FAIL'} {r['rps']:.0f} rps "
                          f"p99 {r['p99_ms']:.0f}ms err {r['error_rate']:.2%} "
                          f"{r['peak_mb']:.0f}MB {r['cores']:.2f} cores oom={r['oom']}", flush=True)
                    if not r["passed"]:
                        break
    finally:
        cleanup()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Compare the Next.js and TanStack Start builds of the same app.

Needs: Docker, Node, Playwright, `npm install` done in both apps, images fe-next and
fe-tanstack, and the bench-loadgen image from ../backend-bench.
"""
import json
import os
import shutil
import signal
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "backend-bench" / "bench"))
from run import Cgroup, Monitor, sh  # noqa: E402

APPS = {"next": 3101, "tanstack": 3102, "next-cached": 3103, "tanstack-cached": 3104}
NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ENV = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}


def get(url):
    try:
        with NOPROXY.open(url, timeout=30) as r:
            return r.status == 200 and len(r.read()) > 0
    except OSError:
        return False


def wait(url, t0):
    while not get(url):
        if time.time() - t0 > 90:
            raise RuntimeError(f"no answer from {url}")
        time.sleep(0.02)
    return time.time() - t0


def du_mb(path):
    return int(subprocess.check_output(["du", "-sk", str(path)]).split()[0]) / 1024


def developer(app):
    d = ROOT / app
    result = {"node_modules_mb": du_mb(d / "node_modules")}
    lock = json.loads((d / "package-lock.json").read_text())
    result["installed_packages"] = sum((d / p).is_dir() for p in lock["packages"] if p)
    builds, devs = [], []
    for _ in range(3):
        for junk in (".next", ".output", "dist", "node_modules/.vite", "node_modules/.nitro"):
            shutil.rmtree(d / junk, ignore_errors=True)
        t0 = time.time()
        subprocess.run(["npm", "run", "build"], cwd=d, env=ENV, check=True, capture_output=True)
        builds.append(time.time() - t0)
    for _ in range(3):
        for junk in (".next/dev", "node_modules/.vite"):
            shutil.rmtree(d / junk, ignore_errors=True)
        t0 = time.time()
        p = subprocess.Popen(["npm", "run", "dev"], cwd=d, env=ENV, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            devs.append(wait("http://127.0.0.1:3000/", t0))
        finally:
            os.killpg(p.pid, signal.SIGTERM)
            p.wait()
            time.sleep(1)
    result["build_s"] = statistics.median(builds)
    result["dev_first_page_s"] = statistics.median(devs)
    return result


def image(app):
    size = int(subprocess.check_output(f"docker save fe-{app} | wc -c", shell=True))
    files = sh("docker", "run", "--rm", f"fe-{app}", "du", "-sk", "/app").split()[0]
    return {"image_compressed_mb": size / 1e6, "app_files_mb": int(files) / 1024}


def start(app):
    sh("docker", "rm", "-f", "server", check=False)
    t0 = time.time()
    sh("docker", "run", "-d", "--name", "server", "--network", "bench", "-p", f"{APPS[app]}:3000",
       "--cpuset-cpus", "0,1", "--memory", "1g", "--memory-swap", "1g", f"fe-{app}")
    return wait(f"http://127.0.0.1:{APPS[app]}/api/products", t0)


def wrk(path, seconds):
    out = sh("docker", "exec", "load1", "wrk", "-t2", "-c50", f"-d{seconds}s", "--timeout", "10s",
             "-s", "/wrk.lua", f"http://server:3000{path}")
    return json.loads(next(l for l in out.splitlines() if l.startswith("RESULT "))[7:])


def server(app):
    startups = [start(app) for _ in range(5)]
    result = {"startup_s": statistics.median(startups)}
    start(app)
    time.sleep(8)
    group = Cgroup("server")
    result["idle_mb"] = group.memory_mb()
    result["load"] = {}
    for path in ("/", "/products/7", "/api/products"):
        wrk(path, 20)
        runs = []
        for _ in range(3):
            with Monitor(server=group) as m:
                r = wrk(path, 15)
            r["rps"] = r["requests"] / r["seconds"]
            r["peak_mb"] = m.peak["server"]
            r["cores"] = m.cores["server"]
            r["cpu_ms_per_1k"] = m.cpu_s["server"] * 1e6 / max(r["requests"], 1)
            runs.append(r)
        result["load"][path] = sorted(runs, key=lambda x: x["rps"])[1]
    out = subprocess.check_output(
        ["node", str(ROOT / "bench" / "browser.js"), f"http://127.0.0.1:{APPS[app]}"], text=True)
    result["browser"] = json.loads(out)
    return result


def rerun(apps):
    sh("docker", "network", "create", "bench", check=False)
    sh("docker", "rm", "-f", "server", "load1", check=False)
    out = ROOT / "results" / "cached.json"
    results = {}
    try:
        sh("docker", "run", "-d", "--name", "load1", "--network", "bench",
           "--cpuset-cpus", "2,3", "bench-loadgen")
        for app in apps:
            results[app] = server(app)
            out.write_text(json.dumps(results, indent=2))
            print(app, {p: (round(v["rps"]), v["p99_ms"], v["socket_errors"] + v["bad_status"])
                        for p, v in results[app]["load"].items()},
                  round(results[app]["idle_mb"]), flush=True)
    finally:
        sh("docker", "rm", "-f", "server", "load1", check=False)


def main():
    if sys.argv[1:]:  # server and browser tests only, for the named apps
        return rerun(sys.argv[1:])
    results = {}
    sh("docker", "network", "create", "bench", check=False)
    sh("docker", "rm", "-f", "server", "load1", "fe-next", "fe-tanstack", check=False)
    try:
        for app in ("next", "tanstack"):
            results[app] = {**developer(app), **image(app)}
            print(app, "developer and image done", flush=True)
        sh("docker", "run", "-d", "--name", "load1", "--network", "bench",
           "--cpuset-cpus", "2,3", "bench-loadgen")
        for app in ("next", "tanstack"):  # one server at a time
            results[app].update(server(app))
            print(app, "server and browser done", flush=True)
    finally:
        sh("docker", "rm", "-f", "server", "load1", check=False)
    (ROOT / "results" / "results.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

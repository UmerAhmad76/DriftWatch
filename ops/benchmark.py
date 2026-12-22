"""Read-only concurrent HTTP benchmark for disposable local deployments."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np


def run(port, workers, requests):
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30
    ) as client:

        def sample(i):
            start = time.perf_counter()
            client.get("/api/bootstrap").raise_for_status()
            return (time.perf_counter() - start) * 1000

        start = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            times = list(pool.map(sample, range(requests)))
        print(
            f"{requests} requests, {workers} clients, {requests / (time.perf_counter() - start):.1f} req/s, p50/p95/p99 ms",
            np.round(np.percentile(times, [50, 95, 99]), 1),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--requests", type=int, default=300)
    run(**vars(parser.parse_args()))

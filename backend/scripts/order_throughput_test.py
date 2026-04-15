import argparse
import time
import statistics
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed


def login(base_url: str, username: str, password: str) -> str:
    r = requests.post(f"{base_url}/api/auth/login", json={"username": username, "password": password}, timeout=10)
    r.raise_for_status()
    data = r.json()
    if data.get("code") != 0:
        raise RuntimeError(f"login failed: {data}")
    return data["data"]["token"]


def submit_order(base_url: str, token: str, payload: dict) -> float:
    headers = {"Authorization": f"Bearer {token}"}
    start = time.time()
    r = requests.post(f"{base_url}/api/orders_v2", json=payload, headers=headers, timeout=10)
    elapsed_ms = (time.time() - start) * 1000
    if r.status_code != 200:
        return -elapsed_ms
    data = r.json()
    if data.get("code") != 0:
        return -elapsed_ms
    return elapsed_ms


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://localhost:8000")
    p.add_argument("--username", default="admin")
    p.add_argument("--password", default="Admin123456!")
    p.add_argument("--symbol", required=True)
    p.add_argument("--direction", choices=["BUY", "SELL"], required=True)
    p.add_argument("--offset", default="OPEN")
    p.add_argument("--volume", type=int, default=1)
    p.add_argument("--limit-price", type=float, default=0.0)
    p.add_argument("--rate", type=float, default=1.0)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--concurrency", type=int, default=1)
    args = p.parse_args()

    token = login(args.base_url, args.username, args.password)
    payload = {
        "symbol": args.symbol,
        "direction": args.direction,
        "offset": args.offset,
        "volume": args.volume,
        "limit_price": args.limit_price if args.limit_price > 0 else None,
    }

    interval = 1.0 / max(args.rate, 0.001)
    ok = []
    fail = []
    start = time.time()

    with ThreadPoolExecutor(max_workers=max(args.concurrency, 1)) as pool:
        futures = []
        i = 0
        while time.time() - start < args.seconds:
            while len(futures) >= args.concurrency:
                done = [f for f in futures if f.done()]
                if not done:
                    time.sleep(0.001)
                    continue
                for f in done:
                    futures.remove(f)
                    v = f.result()
                    if v >= 0:
                        ok.append(v)
                    else:
                        fail.append(-v)

            futures.append(pool.submit(submit_order, args.base_url, token, payload))
            i += 1
            time.sleep(interval)

        for f in as_completed(futures):
            v = f.result()
            if v >= 0:
                ok.append(v)
            else:
                fail.append(-v)

    def q95(xs):
        if not xs:
            return 0.0
        return statistics.quantiles(xs, n=20)[18]

    total = len(ok) + len(fail)
    print("order_throughput_test")
    print(f"total={total} ok={len(ok)} fail={len(fail)}")
    if ok:
        print(f"p50_ms={statistics.median(ok):.2f} p95_ms={q95(ok):.2f} max_ms={max(ok):.2f}")
    if fail:
        print(f"fail_p50_ms={statistics.median(fail):.2f} fail_max_ms={max(fail):.2f}")


if __name__ == "__main__":
    main()


#!/usr/bin/env python3
"""并行 HTTP Range 下载器（只依赖标准库），供 setup_runtime.ps1 下载大模型。

用法：
  python scripts/download_parallel.py <url> <out> [--threads 8] [--chunk-mb 16] [--retries 8]
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--chunk-mb", type=int, default=16)
    ap.add_argument("--retries", type=int, default=8)
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".part")

    req = urllib.request.Request(args.url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        cr = r.headers.get("Content-Range") or ""
        total = int(cr.split("/")[-1]) if "/" in cr else int(r.headers.get("Content-Length", 0))
    if total <= 0:
        raise SystemExit("cannot determine content length")
    print(f"total={total / 1e6:.1f}MB threads={args.threads}", flush=True)
    if tmp.exists() and tmp.stat().st_size != total:
        tmp.unlink()
    if not tmp.exists():
        with open(tmp, "wb") as f:
            f.truncate(total)

    chunk = args.chunk_mb * 1024 * 1024
    ranges = [(i, min(total - 1, i + chunk - 1)) for i in range(0, total, chunk)]
    lock = threading.Lock()
    state = {"next": 0, "done": 0, "bytes": 0, "failed": False}
    t0 = time.time()

    def worker() -> None:
        while True:
            with lock:
                if state["failed"] or state["next"] >= len(ranges):
                    return
                idx = state["next"]
                state["next"] += 1
            start, end = ranges[idx]
            length = end - start + 1
            ok = False
            for attempt in range(args.retries):
                try:
                    rq = urllib.request.Request(
                        args.url,
                        headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"},
                    )
                    with urllib.request.urlopen(rq, timeout=90) as resp:
                        data = bytearray()
                        while len(data) < length:
                            part = resp.read(min(1024 * 1024, length - len(data)))
                            if not part:
                                break
                            data.extend(part)
                    if len(data) != length:
                        raise IOError(f"short read {len(data)}/{length}")
                    with open(tmp, "r+b") as f:
                        f.seek(start)
                        f.write(data)
                    with lock:
                        state["done"] += 1
                        state["bytes"] += length
                        if state["done"] % 8 == 0 or state["done"] == len(ranges):
                            el = max(0.1, time.time() - t0)
                            print(
                                f"{state['done']}/{len(ranges)} chunks, "
                                f"{state['bytes'] / 1e6:.0f}/{total / 1e6:.0f}MB, "
                                f"{state['bytes'] / 1e6 / el:.1f}MB/s",
                                flush=True,
                            )
                    ok = True
                    break
                except Exception as exc:
                    print(f"retry {idx} attempt {attempt + 1}: {type(exc).__name__}: {exc}", flush=True)
                    time.sleep(1.5 + attempt)
            if not ok:
                with lock:
                    state["failed"] = True
                return

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(args.threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if state["failed"]:
        # 失败时清掉未完成的 .part，避免在 runtime/models 留下数 GB 的残片。
        try:
            tmp.unlink()
        except OSError:
            pass
        print("FAILED", flush=True)
        return 1
    os.replace(tmp, out)
    print(f"done: {out} ({out.stat().st_size} bytes) in {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

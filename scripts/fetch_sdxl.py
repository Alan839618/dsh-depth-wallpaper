#!/usr/bin/env python3
"""从 ModelScope 下载 SDXL Inpainting（diffusers fp16）。

仅在迁移/重装运行时使用；已在 runtime/models 中的文件会按大小跳过。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
INPAINT_REPO = "AI-ModelScope/stable-diffusion-xl-1.0-inpainting-0.1"
# 2.5.0：这些是模型卡示例 / Hub 元数据，推理、量化都不需要；首次安装也跳过。
SKIP_FILES = {
    "inpaint-examples-min.png",
    "README.md",
    ".gitattributes",
    "_manifest.json",
    "configuration.json",
}


def list_files(repo: str, roots: tuple[str, ...]) -> list[dict]:
    files = []
    for root in roots:
        url = f"https://www.modelscope.cn/api/v1/models/{repo}/repo/files?Revision=master&Root={root}"
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            data = json.load(r)
        files.extend(f for f in data["Data"]["Files"] if f.get("Type") == "blob")
    return files


def download_small(url: str, out: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)


def fetch_repo(repo: str, roots: tuple[str, ...], outdir: Path, threads: int, only_fp16: bool = True, skip_existing: bool = True) -> bool:
    files = list_files(repo, roots)
    outdir.mkdir(parents=True, exist_ok=True)
    wanted = []
    for f in files:
        p = f["Path"]
        if p in SKIP_FILES:
            continue
        if only_fp16 and p.endswith(".safetensors") and not p.endswith(".fp16.safetensors"):
            continue
        wanted.append(f)
    for f in wanted:
        p = f["Path"]
        dest = outdir / p
        if skip_existing and dest.exists() and dest.stat().st_size == f["Size"]:
            continue
        if f["Size"] > 5_000_000:
            continue
        url = f"https://www.modelscope.cn/models/{repo}/resolve/master/{p}"
        print(f"  small {p}", flush=True)
        download_small(url, dest)
    for f in wanted:
        if f["Size"] <= 5_000_000:
            continue
        p = f["Path"]
        dest = outdir / p
        if skip_existing and dest.exists() and dest.stat().st_size == f["Size"]:
            print(f"  skip existing {p} ({f['Size']/1e6:.1f}MB)", flush=True)
            continue
        url = f"https://www.modelscope.cn/models/{repo}/resolve/master/{p}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"  download {p} ({f['Size']/1e6:.1f}MB)", flush=True)
        t0 = time.time()
        proc = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("download_parallel.py")),
                url,
                str(dest),
                "--threads",
                str(threads),
            ],
            cwd=str(Path(__file__).resolve().parent),
        )
        if proc.returncode != 0:
            print(f"  FAILED {p}", flush=True)
            return False
        if dest.stat().st_size != f["Size"]:
            print(f"  SIZE MISMATCH {p}: {dest.stat().st_size} != {f['Size']}", flush=True)
            return False
        print(f"  got {p} in {time.time() - t0:.0f}s", flush=True)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="SDXL Inpainting diffusers folder")
    ap.add_argument("--threads", type=int, default=8)
    args = ap.parse_args()

    print("SDXL Inpainting diffusers fp16 ...", flush=True)
    ok = fetch_repo(INPAINT_REPO, ("unet", "text_encoder", "text_encoder_2", "vae", "tokenizer", "tokenizer_2", "scheduler", ""), Path(args.out).resolve(), args.threads)
    if not ok:
        return 1
    print("SDXL MODELS READY", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""把 SDXL Inpainting 的 UNet 量化为 int8（weight-only），用于 2.1 的体积瘦身。

读取 runtime/models/sdxl-inpaint/unet（fp16，约 4.9 GB），用 optimum-quanto
对所有 Linear + Conv2d 权重做 per-channel int8 对称量化，保存到
unet-int8/（约 2.45 GB）。验证可重新加载后，默认删除原 fp16 UNet 目录。

实测（RTX 5060 8GB / fixed seed / 2.5MP）：
  - 输出与 fp16 平均像素差 0.75/255，PSNR 47.9 dB；
  - 生成耗时 +3%，UNet 显存峰值约 5.9 GB -> 3.5 GB；
  - 磁盘 4.9 GB -> 2.45 GB。
"""
from __future__ import annotations

import argparse
import gc
import json
import shutil
import sys
import time
from pathlib import Path


def verify_state(qdir: Path, weight: Path) -> None:
    """与 pipeline._load_quantized_unet 相同的加载方式，确保权重键完全匹配。"""
    from accelerate import init_empty_weights
    from diffusers import UNet2DConditionModel
    from optimum.quanto import qint8, quantize
    from safetensors.torch import load_file

    cfg = UNet2DConditionModel.load_config(str(qdir))
    with init_empty_weights():
        unet = UNet2DConditionModel.from_config(cfg)
    quantize(unet, weights=qint8, activations=None)
    state = load_file(str(weight))
    missing, unexpected = unet.load_state_dict(state, strict=False, assign=True)
    if missing or unexpected:
        raise RuntimeError(f"int8 UNet 验证失败：缺少 {len(missing)} 项，多余 {len(unexpected)} 项")
    if any(p.is_meta for p in unet.parameters()):
        raise RuntimeError("int8 UNet 验证失败：仍有 meta 参数")
    del unet, state
    gc.collect()


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdxl-dir", type=Path, default=root / "runtime" / "models" / "sdxl-inpaint")
    ap.add_argument("--out", type=Path, default=None, help="默认 <sdxl-dir>/unet-int8")
    ap.add_argument("--keep-fp16", action="store_true", help="量化成功后保留原 fp16 UNet（多占 4.9 GB）")
    ap.add_argument("--force", action="store_true", help="即使 int8 已存在也重新量化")
    args = ap.parse_args()

    sdxl_dir = args.sdxl_dir.expanduser().resolve()
    src_unet = sdxl_dir / "unet"
    src_weight = src_unet / "diffusion_pytorch_model.fp16.safetensors"
    out_dir = (args.out or (sdxl_dir / "unet-int8")).expanduser().resolve()
    out_weight = out_dir / "diffusion_pytorch_model.safetensors"

    if out_weight.is_file() and out_weight.stat().st_size > 1_000_000_000 and not args.force:
        print(f"int8 UNet 已存在，跳过量化：{out_dir}（{out_weight.stat().st_size / 1048576:.0f} MiB）")
        if not args.keep_fp16 and src_weight.is_file():
            # 已有量化结果时，升级脚本也可以清理残留的 fp16 副本。
            try:
                shutil.rmtree(src_unet)
                print("已删除旧 fp16 UNet 副本")
            except OSError as exc:
                print(f"清理旧 fp16 UNet 失败（忽略）：{exc}")
        return 0

    if not src_weight.is_file() or src_weight.stat().st_size < 4_000_000_000:
        print(f"找不到完整的 fp16 UNet：{src_weight}", file=sys.stderr)
        return 2
    source_bytes = src_weight.stat().st_size

    import torch
    from diffusers import UNet2DConditionModel
    from optimum.quanto import freeze, qint8, quantize

    t0 = time.perf_counter()
    unet = UNet2DConditionModel.from_pretrained(
        str(src_unet), torch_dtype=torch.float16, variant="fp16", use_safetensors=True
    )
    load_s = time.perf_counter() - t0
    params = sum(p.numel() for p in unet.parameters())
    print(f"已加载 fp16 UNet：{params / 1e9:.3f}B 参数，{load_s:.1f}s", flush=True)
    t1 = time.perf_counter()
    quantize(unet, weights=qint8, activations=None)
    freeze(unet)
    quant_s = time.perf_counter() - t1
    print(f"int8 量化完成：{quant_s:.1f}s", flush=True)

    tmp_dir = out_dir.with_name(out_dir.name + ".tmp")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        t2 = time.perf_counter()
        unet.save_pretrained(str(tmp_dir))
        save_s = time.perf_counter() - t2
        del unet
        gc.collect()
        tmp_weight = tmp_dir / "diffusion_pytorch_model.safetensors"
        if not tmp_weight.is_file() or tmp_weight.stat().st_size < 1_000_000_000:
            print("量化后权重文件异常，保留 fp16 UNet。", file=sys.stderr)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return 3
        print(f"已保存 int8 UNet：{tmp_weight.stat().st_size / 1048576:.0f} MiB，{save_s:.1f}s；正在校验重新加载…", flush=True)
        verify_state(tmp_dir, tmp_weight)
    except Exception as exc:
        print(f"验证失败，保留 fp16 UNet：{exc}", file=sys.stderr)
        # 失败时不要留下约 2.45 GB 的 unet-int8.tmp（下载/量化的最大磁盘垃圾来源）。
        shutil.rmtree(tmp_dir, ignore_errors=True)
        try:
            del unet
        except Exception:
            pass
        gc.collect()
        return 4

    # 替换目标目录。
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp_dir.rename(out_dir)
    meta = {
        "format": "optimum-quanto int8 weight-only (Linear + Conv2d)",
        "source": str(src_unet),
        "params": params,
        "bytes": out_weight.stat().st_size,
        "loadS": round(load_s, 1),
        "quantS": round(quant_s, 1),
        "saveS": round(save_s, 1),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    (out_dir / "_quant_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"int8 UNet 已就绪：{out_dir}")

    if not args.keep_fp16:
        gc.collect()
        t3 = time.perf_counter()
        try:
            shutil.rmtree(src_unet)
            print(f"已删除 fp16 UNet，释放 {source_bytes / 1073741824:.2f} GB（删除耗时 {time.perf_counter() - t3:.1f}s）")
        except OSError as exc:
            print(f"fp16 UNet 删除失败（可手动删除）：{exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""景深壁纸 2.5.0 双层图片生成流水线。

输入：一张含人物（真人照片或二次元插画）的图片。
输出：
  - foreground.png  人物层（RGBA，只有人物与发丝/细线，背景透明）
  - background.png  场景层（RGB，完整背景；原人物区域由生成式模型重建）
  - layers.zip      两层 PNG 的压缩包（附说明）
  - alpha.png       matte 诊断用灰度图
  - meta.json       尺寸、耗时、模型、覆盖率、提示词等信息

2.2 二次元增强：
  - 自动局部二次抠图：ISNet 的主体面积明显大于 BiRefNet（>=1.30 倍）时，按人物 bbox
    自动裁出头部/发丝与袖摆/上身两块局部图，用 BiRefNet HR 2048 再抠一次；再用
    保持长宽比的 letterbox 构图复核一次，补回被 2048² 压扁后漏掉的长发、大袖摆、
    裙摆；最后用 ISNet / BiRefNet 的高置信区域做距离门控的并集补充与连通域清理。
  - 场景感知提示词：WD ViT Tagger v3 读“原图 + 人物涂灰图”，只保留场景类标签
    （cherry blossoms / window / couch / east asian architecture…）。用户没有填写
    背景描述时，把这些标签作为 SDXL 提示词，让背景补全遵循原图可见的场景逻辑。
  - 背景清理区可略大于人物 alpha（把紧贴人物的高置信服饰残片也交给 SDXL 重画），
    避免 SDXL 把残片当成参考、把背景继续补成衣服。

2.4 / 2.4.1 二次元服饰 / 饰品补全与透明通道校验：
  - 在不擦除已抠好的发丝 / 半透明边缘的前提下，把紧贴人物的漏抠衣料、
    纱摆、花饰、流苏并入 alpha（只加不擦）；2.4.1 起要求候选连通块整体
    以浅色低饱和为主，拒绝 2.4.0 会误吞的枝干 / 沙发靠垫 / 青绿色器皿；
  - 输出后重新打开 foreground.png 与 ZIP 内的 foreground.png，校验 RGBA 模式、
     alpha 0..255 且含全透明像素；meta 记录透明 / 半透明 / 不透明占比。

2.4.2 二次元服饰 / 衣角 / 饰品 / 头发增强：
  - 头发：保留 2.4.1 的右对齐发丝框，再加一个按主体顶部中位位置居中、放大
    的新发丝框（0.66×短边，上限 1536）；两个框都跑 BiRefNet HR 后取并集，
    既保留旧覆盖，又补上居中框多覆盖的左侧 / 上方发丝与发饰；
  - 衣角 / 服饰：新增「同色衣摆延展」——从人物下半身的主色 hue 出发，把
    相接的深色长裙拖尾、铺地衣摆、下摆布片补回 alpha（质心须在下半身，
    不用 ISNet、不增加背景暖色）；
  - 饰品：新增「流苏 / 垂饰回收」——专门回收下半身竖直细长、浅色低饱和、
    离主体较近的流苏 / 珠串 / 细长挂饰（即使 ISNet 完全没响应）；
  - 以上全部只加不擦，分别有 --no-hem-extension / --no-ornament-rescue。

2.1 背景流程（2.2 沿用）：
  - 干净底色引导：用人物周围可见背景做行插值，得到不含人影的低频引导图；
    它只作为 SDXL 的弱初始信号（strength=0.99），避免把原人物轮廓带入 latent。
  - 高分辨率 SDXL：高清档约 3MP（2048×1472 / 1408×2112），快速档约 2.5MP；
    UNet 使用 int8 weight-only 量化（画质几乎无损，模型体积约减半、显存更低）。
  - Real-ESRGAN x2：在 CUDA 上把生成背景提升约 4 倍像素后再缩回原图尺寸，
    因此 12MP 以内的图片拥有原生级细节，而不是 1MP 放大后的“糊背景”。
  - 清晰融合：不再用 LaMa 替换整块低频；SDXL 主导整块重建，只在遮罩边界带
    做低频色调协调，并用距离场连续羽化（边界权重严格为 0）消除接缝。
  - 二次元：isnet-anime（若已安装，否则回退 BiRefNet）+ 动漫风格 SDXL Inpainting。
  - 自动识别：anime_real_cls MobileNetV3 ONNX 判断真人 / 二次元，可用参数覆盖。
  - 兼容模式：无显卡或生成式模型不可用时，自动回退 1.0 的 LaMa 背景补全。

所有推理均在本机完成，不上传图片。
本脚本只通过 stdout 输出 JSON Lines 进度/结果，日志写到 stderr。

2.5.0 资源优化（不新增功能、不新增模型、输出图像保持一致）：
  - BiRefNet HR / Portrait 的 ONNX Runtime CPU 会话关闭 arena / memory pattern /
    buffer 复用，并启用 ORT_PARALLEL；实测 2048² 抠图峰值 RSS 与提交内存大幅下降；
  - 延迟到真正需要时才 import torch / preload CUDA DLL，纯 CPU 抠图阶段不再常驻
    torch 与 CUDA 运行库；CUDA 可用性改用轻量驱动探测；
  - Real-ESRGAN CUDA provider 采用 kSameAsRequested / HEURISTIC / 不启用大 workspace；
  - 每趟推理结束立即释放 ONNX session；总耗时与内存指标见 README / VERIFICATION。
  - 完整运行时安全清理 + NTFS 透明压缩由 scripts/setup_runtime.ps1 完成，本脚本不改模型权重。
"""
from __future__ import annotations

import argparse
import csv
import gc
import importlib.util
import io
import json
import math
import os
import re
import shutil
import sys
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "runtime"
MODELS = RUNTIME / "models"
SDXL_DIR = MODELS / "sdxl-inpaint"
SDXL_UNET_FP16 = SDXL_DIR / "unet" / "diffusion_pytorch_model.fp16.safetensors"
SDXL_UNET_INT8_DIR = SDXL_DIR / "unet-int8"
SDXL_UNET_INT8 = SDXL_UNET_INT8_DIR / "diffusion_pytorch_model.safetensors"
ISNET_MODEL = MODELS / "isnet_anime.onnx"
ANIME_CLS_MODEL = MODELS / "anime_real_mobilenet.onnx"
ANIME_CLS_META = MODELS / "anime_real_meta.json"
ESRGAN_MODEL = MODELS / "real_esrgan_x2_fp16.onnx"
WD_TAGGER_MODEL = MODELS / "wd-vit-tagger-v3.onnx"
WD_TAGGER_TAGS = MODELS / "wd-vit-tagger-v3.tags.csv"

# ONNX Runtime 的 CUDA EP 优先复用 PyTorch 自带的 CUDA / cuDNN 运行库，
# 这样无需再安装约 2.4 GB 的 nvidia-* pip 包（它们和 torch/lib 是重复副本）。
# 2.5.0：这里只登记 DLL 搜索目录，不立即 preload。纯 CPU 的 BiRefNet / ISNet
# 抠图不需要 CUDA 库，也不应提前 import torch；等真正要跑 SDXL / GPU ONNX 时
# 再加载，可在高清二次元抠图阶段少占约 0.4 GB 常驻内存（含 preload + torch）。
_site = RUNTIME / "venv" / "Lib" / "site-packages"
_torch_lib = _site / "torch" / "lib"
_dll_dirs = []
if _torch_lib.is_dir():
    _dll_dirs.append(_torch_lib)
_nv_root = _site / "nvidia"
if _nv_root.is_dir():
    _dll_dirs.extend(sorted(p for p in _nv_root.glob("*/bin") if p.is_dir()))
for _dll_dir in _dll_dirs:
    try:
        os.add_dll_directory(str(_dll_dir))
    except (AttributeError, OSError):
        pass
    os.environ["PATH"] = str(_dll_dir) + os.pathsep + os.environ.get("PATH", "")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import numpy as np
from PIL import Image, ImageOps, ImageFilter
from scipy import ndimage

try:
    import onnxruntime as ort
except Exception as exc:  # pragma: no cover - 环境损坏时给出可读错误
    ort = None
    _ORT_IMPORT_ERROR = exc
else:
    _ORT_IMPORT_ERROR = None
_ort_cuda_preloaded = False


def _preload_ort_cuda_runtime() -> None:
    """仅在即将使用 ONNX CUDA EP 时加载 CUDA / cuDNN 运行库（2.5.0）。

    提前在模块 import 时调用 `ort.preload_dlls()` 会为所有 CPU 抠图任务也加载
    约 0.5 GB CUDA DLL。这里延后到 Real-ESRGAN / LaMa 真正尝试 CUDA 之前：
    - 若 torch 已 import（生成式 SDXL 路径），CUDA/cuDNN 已由 torch 加载，直接复用；
    - 若 torch 尚未 import（engine=classic / 手动指定 classic），才调用 preload。
    失败只记日志，后续 session 仍会按原逻辑回退到 CPU。
    """
    global _ort_cuda_preloaded
    if _ort_cuda_preloaded:
        return
    _ort_cuda_preloaded = True
    if ort is None or not _torch_lib.is_dir() or not hasattr(ort, "preload_dlls"):
        return
    if "torch" in sys.modules:
        return
    try:
        ort.preload_dlls(directory=str(_torch_lib))
    except Exception as _exc:  # 回退到 PATH 查找，不影响后续 session 创建
        log(f"ort.preload_dlls skipped: {_exc}")


class PipelineError(RuntimeError):
    """用户可读的处理失败。"""


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def log(message: str) -> None:
    sys.stderr.write(f"[depth-wallpaper] {message}\n")
    sys.stderr.flush()


def progress(stage: str, value: float, message: str) -> None:
    emit({"type": "progress", "stage": stage, "progress": round(max(0.0, min(1.0, value)), 4), "message": message})


def _file_ok(path: Path, min_size: int = 50_000_000) -> bool:
    try:
        return path.is_file() and path.stat().st_size >= min_size
    except OSError:
        return False


def _sdxl_files_ok() -> bool:
    shared = all(
        _file_ok(SDXL_DIR / rel, 1 if not rel.endswith(".safetensors") else 50_000_000)
        for rel in (
            "model_index.json",
            "scheduler/scheduler_config.json",
            "text_encoder/config.json",
            "text_encoder/model.fp16.safetensors",
            "text_encoder_2/config.json",
            "text_encoder_2/model.fp16.safetensors",
            "tokenizer/merges.txt",
            "tokenizer/vocab.json",
            "tokenizer_2/merges.txt",
            "tokenizer_2/vocab.json",
            "vae/config.json",
            "vae/diffusion_pytorch_model.fp16.safetensors",
        )
    )
    if not shared:
        return False
    # 2.1 默认使用 int8 UNet（约 2.45 GB）；也兼容尚未量化的 2.0 fp16 UNet。
    return _file_ok(SDXL_UNET_INT8, 1_000_000_000) or _file_ok(SDXL_UNET_FP16, 4_000_000_000)


def _torch_ready() -> bool:
    # 2.5.0：只做轻量存在性探测，不 import torch。SDXL 模型加载时再真正 import；
    # 否则即使这次走 CPU 抠图，也会提前把 torch_cuda / cuDNN 全部映射进进程。
    try:
        return importlib.util.find_spec("torch") is not None
    except Exception:
        return False


def _cuda_ready() -> bool:
    """不 import torch 的 CUDA 可用性探测。

    Windows 上直接询问 NVIDIA 驱动（nvcuda.dll 的 cuInit/cuDeviceGetCount），
    不创建 CUDA context，也不加载 torch/CUDA 运行库；SDXL 真正加载时 torch 仍会
    自行检查并失败回退。非 Windows 保持原来的 torch 探测方式。
    """
    if os.name == "nt":
        try:
            import ctypes

            nvcuda = ctypes.WinDLL("nvcuda.dll")
            if int(nvcuda.cuInit(0)) != 0:
                return False
            count = ctypes.c_int(0)
            if int(nvcuda.cuDeviceGetCount(ctypes.byref(count))) != 0:
                return False
            return count.value > 0
        except Exception:
            return False
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def generative_ready() -> tuple[bool, str]:
    """返回 (是否可用, 原因)。不在探测阶段初始化 CUDA 上下文。"""
    if ort is None:
        return False, f"ONNX Runtime 不可用：{_ORT_IMPORT_ERROR}"
    if not _sdxl_files_ok():
        return False, "缺少 SDXL Inpainting 模型文件"
    if not _torch_ready():
        return False, "未安装 PyTorch"
    if not _cuda_ready():
        return False, "未检测到可用 CUDA 显卡"
    return True, ""


def choose_matte_model(quality: str, subject: str) -> tuple[Path, str, str]:
    """选择人物蒙版模型。

    二次元快速档用 ISNet Anime（约 1 秒，且能排除背景花丛等误识别）；
    二次元高清档仍用 BiRefNet HR 2048 保住细长发丝，再用 ISNet 作为主体支持域
    去掉角色以外的误识别块。
    """
    if subject == "anime" and quality == "fast" and _file_ok(ISNET_MODEL, 50_000_000):
        return ISNET_MODEL, "ISNet Anime（1024 动漫人物分割）", "isnet"
    if quality == "fast":
        return MODELS / "birefnet_portrait_fp16.onnx", "BiRefNet Portrait（1024 高清快速）", "birefnet"
    return MODELS / "birefnet_hr_matting_fp16.onnx", "BiRefNet HR Matting（2048 发丝级）", "birefnet"


def require_models(quality: str, subject: str, engine: str) -> tuple[Path, str, str, bool, list[str]]:
    """检查所需模型；返回 (matte_path, matte_label, matte_kind, use_generative, warnings)。"""
    warnings: list[str] = []
    matte_path, matte_label, matte_kind = choose_matte_model(quality, subject)
    missing = [str(p) for p in (matte_path,) if not _file_ok(p, 50_000_000)]
    if missing:
        raise PipelineError(
            "抠图模型文件缺失或不完整：" + "；".join(missing) + "。请运行插件目录下的 scripts/setup_runtime.ps1 重新下载模型。"
        )

    use_generative = False
    if engine == "generative":
        ok, reason = generative_ready()
        if not ok:
            raise PipelineError("生成式场景重建引擎不可用：" + reason + "。可改用 engine='auto' 或 'classic'。")
        use_generative = True
    elif engine == "auto":
        ok, reason = generative_ready()
        if ok:
            use_generative = True
        else:
            log(f"generative engine unavailable, fallback to LaMa: {reason}")
            warnings.append("生成式场景重建暂不可用（" + reason + "），已回退到兼容模式；背景细节会少一些。")
    else:
        pass
    if not use_generative and not _file_ok(MODELS / "biglama_dynamic.onnx", 50_000_000):
        raise PipelineError("背景补全模型 LaMa 缺失或不完整：请运行脚本 scripts/setup_runtime.ps1 重新下载模型。")
    return matte_path, matte_label, matte_kind, use_generative, warnings


def load_input(path: Path) -> tuple[Image.Image, bytes | None]:
    if not path.is_file():
        raise PipelineError(f"找不到输入图片：{path}")
    try:
        with Image.open(path) as src:
            icc = src.info.get("icc_profile")
            im = ImageOps.exif_transpose(src)
            if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                # 透明输入先合成到白底，避免透明区域变成黑块；正常照片不会走这个分支。
                rgba = im.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                im = flat
            else:
                im = im.convert("RGB")
            if icc is not None:
                icc = bytes(icc)
            return im.copy(), icc
    except PipelineError:
        raise
    except Exception as exc:
        raise PipelineError(f"无法读取图片，请确认它是 JPG / PNG / WebP / BMP 格式的正常图片。原始错误：{exc}") from exc


# ---------------------------------------------------------------------------
# 人物类型识别（真人照片 / 二次元插画）
# ---------------------------------------------------------------------------
def classify_subject(im: Image.Image) -> dict:
    info = {"requested": "auto", "resolved": "real", "animeProbability": None, "source": "default"}
    if ort is None or not _file_ok(ANIME_CLS_MODEL, 1_000_000):
        return info
    try:
        labels = ["anime", "real"]
        if ANIME_CLS_META.is_file():
            try:
                labels = json.loads(ANIME_CLS_META.read_text(encoding="utf-8")).get("labels", labels)
            except Exception:
                pass
        so = ort.SessionOptions()
        so.log_severity_level = 3
        sess = ort.InferenceSession(str(ANIME_CLS_MODEL), sess_options=so, providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0]
        h, w = int(inp.shape[2]), int(inp.shape[3])
        small = im.convert("RGB").resize((w, h), Image.Resampling.BILINEAR)
        arr = np.asarray(small, dtype=np.float32) / 255.0
        arr = ((arr - 0.5) / 0.5).transpose(2, 0, 1)[None].astype(np.float32)
        out = np.asarray(sess.run(None, {inp.name: arr})[0][0], dtype=np.float32)
        # 输出已是两类概率；保险起见仅在明显是 logits 时做 softmax。
        if float(out.min()) < -0.05 or abs(float(out.sum()) - 1.0) > 0.05:
            out = np.exp(out - out.max())
            out = out / out.sum()
        probs = {str(lbl).lower(): float(p) for lbl, p in zip(labels, out.tolist())}
        anime_p = probs.get("anime", float(out[0]))
        info.update(
            {
                "resolved": "anime" if anime_p >= 0.30 else "real",
                "animeProbability": round(anime_p, 4),
                "source": "classifier",
            }
        )
        log(f"subject classifier: anime={anime_p:.4f} -> {info['resolved']}")
    except Exception as exc:
        log(f"subject classifier failed, default real: {exc}")
    return info


# ---------------------------------------------------------------------------
# 蒙版
# ---------------------------------------------------------------------------
def _clean_alpha(alpha: np.ndarray, label: str = "") -> np.ndarray:
    alpha = np.where(alpha < 0.006, 0.0, alpha)
    alpha = np.where(alpha > 0.994, 1.0, alpha)
    return alpha


def _check_person_coverage(alpha: np.ndarray) -> float:
    coverage = float((alpha > 0.5).mean())
    if coverage < 0.0015:
        raise PipelineError("没有识别到明显的人物。请换一张人物主体更清晰、构图更完整的图片。")
    if coverage > 0.97:
        raise PipelineError("人物几乎占满整张画面，背景没有足够信息可供补全。请换一张留出更多背景的图片。")
    return coverage


def _birefnet_session_options() -> "ort.SessionOptions":
    """BiRefNet HR 2048 的低内存 ONNX Runtime 会话配置（2.5.0）。

    实测（RTX 5060 机器，CPU EP，2048×2048）：
      - 默认 arena + memory pattern + mem reuse：峰值 RSS 11.85 GB、提交 24.19 GB；
      - 关闭 arena/pattern，关闭 buffer 复用，并行执行：峰值 8.30 GB、提交 9.37 GB，
        单次推理 95 s（默认 106.5 s），8-bit alpha 逐字节一致。
    `execution_mode=ORT_PARALLEL` 让 planner 按节点释放中间 buffer；`enable_mem_reuse=False`
    关闭跨节点复用池；CPU EP 没有 provider 级 arena 策略，只能关闭整个 arena。
    快速档（1024 Portrait）同样使用这套配置，避免 1024 推理也因 arena 预留达到数 GB。
    """
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.enable_cpu_mem_arena = False
    so.enable_mem_pattern = False
    so.enable_mem_reuse = False
    so.execution_mode = ort.ExecutionMode.ORT_PARALLEL
    return so


def run_birefnet(im: Image.Image, quality: str, path: Path, label: str) -> tuple[Image.Image, str, float]:
    size = 1024 if quality == "fast" else 2048
    w, h = im.size
    progress("matte_load", 0.04, f"正在加载人物抠图模型：{label}")
    t0 = time.perf_counter()
    so = _birefnet_session_options()
    sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
    load_ms = (time.perf_counter() - t0) * 1000.0
    log(f"matte session ready: {label}, load={load_ms:.0f}ms")

    progress("matte", 0.10, "正在识别人物轮廓、发丝与半透明边缘，请稍候…")
    arr = np.asarray(im.resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = np.transpose((arr - mean) / std, (2, 0, 1))[None].astype(np.float32)
    t1 = time.perf_counter()
    out = sess.run(None, {"input_image": tensor})[0]
    # 立即释放 session；不要让它与后面的全分辨率 alpha / 后处理数组重叠。
    del sess
    gc.collect()
    infer_ms = (time.perf_counter() - t1) * 1000.0
    a = np.asarray(out[0, 0], dtype=np.float32)
    if float(a.min()) < -0.02 or float(a.max()) > 1.02:
        a = 1.0 / (1.0 + np.exp(-np.clip(a, -60.0, 60.0)))
    a = np.clip(a, 0.0, 1.0)
    alpha_img = Image.fromarray((a * 255.0).round().astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    alpha = _clean_alpha(np.asarray(alpha_img, dtype=np.float32) / 255.0)
    coverage = _check_person_coverage(alpha)
    alpha_img = Image.fromarray(np.clip(alpha * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(f"matte done: model=birefnet infer={infer_ms:.0f}ms coverage={coverage:.4f}")
    return alpha_img, "CPU", load_ms + infer_ms


def run_isnet_anime(im: Image.Image, path: Path, quiet: bool = False) -> tuple[Image.Image, str, float]:
    """isnet-anime（skytnt/anime-seg）：RGB /255、长边 1024、居中零填充到 1024²。"""
    w, h = im.size
    if not quiet:
        progress("matte_load", 0.04, "正在加载二次元人物分割模型：ISNet Anime…")
    t0 = time.perf_counter()
    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
    load_ms = (time.perf_counter() - t0) * 1000.0
    inp = sess.get_inputs()[0]
    size = int(inp.shape[2]) if len(inp.shape) >= 4 and isinstance(inp.shape[2], int) else 1024
    scale = size / float(max(w, h))
    nw = max(8, int(round(w * scale)))
    nh = max(8, int(round(h * scale)))
    if not quiet:
        progress("matte", 0.10, "正在识别二次元人物的头发、衣摆与细线边缘，请稍候…")
    t1 = time.perf_counter()
    small = im.convert("RGB").resize((nw, nh), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.float32) / 255.0
    canvas = np.zeros((size, size, 3), dtype=np.float32)
    top = (size - nh) // 2
    left = (size - nw) // 2
    canvas[top : top + nh, left : left + nw] = arr
    tensor = np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32)
    out = sess.run(None, {inp.name: tensor})[0]
    del sess
    gc.collect()
    infer_ms = (time.perf_counter() - t1) * 1000.0
    a = np.asarray(out, dtype=np.float32)
    while a.ndim > 2:
        a = a[0]
    a = a[top : top + nh, left : left + nw]
    # isnet 输出通常是已经过 sigmoid 的 0..1；如果是 logits 则补做 sigmoid。
    if float(a.min()) < -0.02 or float(a.max()) > 1.02:
        a = 1.0 / (1.0 + np.exp(-np.clip(a, -60.0, 60.0)))
    a = np.clip(a, 0.0, 1.0)
    alpha_img = Image.fromarray((a * 255.0).round().astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    alpha = _clean_alpha(np.asarray(alpha_img, dtype=np.float32) / 255.0)
    coverage = _check_person_coverage(alpha)
    alpha_img = Image.fromarray(np.clip(alpha * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(f"matte done: model=isnet-anime outputRange=({float(out.min()):.3f},{float(out.max()):.3f}) infer={infer_ms:.0f}ms coverage={coverage:.4f}")
    return alpha_img, "CPU", load_ms + infer_ms


def filter_alpha_by_support(alpha_img: Image.Image, support_img: Image.Image) -> tuple[Image.Image, int, int]:
    """用 ISNet 的主体支持域剔除 BiRefNet 在二次元插画里误认的背景花丛等孤立块。

    只删除与支持域几乎不重叠的 BiRefNet 连通域；角色连在一起的发丝/衣摆仍完整保留。
    返回 (新 alpha, 保留连通域数, 删除连通域数)。若过滤后主体面积损失过大则保持原样。
    """
    a = np.asarray(alpha_img, dtype=np.float32) / 255.0
    sup = np.asarray(support_img.convert("L"), dtype=np.float32) / 255.0
    h, w = a.shape
    base = a > 0.015
    labels, count = ndimage.label(base)
    if count == 0:
        return alpha_img, 0, 0
    radius = int(max(4, round(min(w, h) * 0.008)))
    # 距离变换等价于半径为 radius 的圆盘膨胀，在 10MP 以上图片上快一个数量级。
    support = ndimage.distance_transform_edt(~(sup > 0.30)) <= radius
    flat_labels = labels.ravel()
    sizes = np.bincount(flat_labels, minlength=count + 1)
    overlaps = np.bincount(flat_labels, weights=support.ravel().astype(np.float32), minlength=count + 1)
    keep = np.zeros(count + 1, dtype=bool)
    big_enough = sizes >= 4
    keep[1:] = big_enough[1:] & (overlaps[1:] >= np.maximum(2.0, sizes[1:] * 0.04))
    keep_n = int(keep.sum())
    drop_n = int(count - keep_n)
    if keep_n == 0:
        log("alpha support filter: no component kept, keep original alpha")
        return alpha_img, 0, 0
    kept_mask = keep[labels]
    allowed = ndimage.binary_dilation(kept_mask, iterations=2)
    new_a = np.where(allowed, a, 0.0)
    new_cov = float((new_a > 0.5).mean())
    old_cov = float((a > 0.5).mean())
    if old_cov <= 0 or new_cov < old_cov * 0.50:
        log(f"alpha support filter: coverage dropped too much ({old_cov:.4f}->{new_cov:.4f}), keep original alpha")
        return alpha_img, 0, 0
    out = Image.fromarray(np.clip(new_a * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(f"alpha support filter: kept={keep_n} dropped={drop_n} coverage={old_cov:.4f}->{new_cov:.4f}")
    return out, keep_n, drop_n


# ---------------------------------------------------------------------------
# 二次元高清局部精修（2.2）
# ---------------------------------------------------------------------------
def _birefnet_new_session(path: Path):
    so = _birefnet_session_options()
    return ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])


def _birefnet_infer(sess, rgb_square: np.ndarray) -> np.ndarray:
    """把已经准备好、边长 2048 的 RGB(0..1) 方图送进 BiRefNet HR，返回 0..1 alpha。"""
    arr = np.asarray(rgb_square, dtype=np.float32)
    if float(arr.max()) > 1.5:
        arr = arr / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = np.transpose((arr - mean) / std, (2, 0, 1))[None].astype(np.float32)
    out = sess.run(None, {"input_image": tensor})[0]
    a = np.asarray(out[0, 0], dtype=np.float32)
    if float(a.min()) < -0.02 or float(a.max()) > 1.02:
        a = 1.0 / (1.0 + np.exp(-np.clip(a, -60.0, 60.0)))
    return np.clip(a, 0.0, 1.0)


def _birefnet_square_alpha(sess, img: Image.Image, size: int = 2048) -> np.ndarray:
    """整图直接缩放成 size²（与 2.1 行为一致），返回原图尺寸的 0..1 alpha。"""
    w, h = img.size
    arr = np.asarray(img.resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    a = _birefnet_infer(sess, arr)
    alpha = Image.fromarray((a * 255.0).round().astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    return np.asarray(alpha, dtype=np.float32) / 255.0


def _birefnet_letterbox_alpha(sess, img: Image.Image, size: int = 2048) -> np.ndarray:
    """保持长宽比：长边缩到 2048，短边用 edge 填充到 2048²，再还原到原图尺寸。

    对竖图，2.1 的整图直接压成正方形会把人物横向压扁约 2 倍，长发/大袖摆容
    易被当成背景。等比构图能把这些轮廓找回来（同时也会把靠得很近的枝干等算进来，
    之后用距离门控 + ISNet 过滤处理）。
    """
    w, h = img.size
    scale = size / float(max(w, h))
    nw, nh = max(8, int(round(w * scale))), max(8, int(round(h * scale)))
    small = img.resize((nw, nh), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32) / 255.0
    pad_l = (size - nw) // 2
    pad_r = size - nw - pad_l
    pad_t = (size - nh) // 2
    pad_b = size - nh - pad_t
    canvas = np.pad(arr, ((pad_t, pad_b), (pad_l, pad_r), (0, 0)), mode="edge")
    a = _birefnet_infer(sess, canvas)[pad_t : pad_t + nh, pad_l : pad_l + nw]
    alpha = Image.fromarray((a * 255.0).round().astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    return np.asarray(alpha, dtype=np.float32) / 255.0


def _crop_edge_window(h: int, w: int, ramp: int, left: bool, right: bool, top: bool, bottom: bool) -> np.ndarray:
    """裁剪块在“切断人物”的边上羽化到 0；贴着原图边缘的边不羽化。"""
    wy = np.ones(h, dtype=np.float32)
    wx = np.ones(w, dtype=np.float32)
    if top:
        wy[:ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False)
    if bottom:
        wy[h - ramp :] = np.linspace(1.0, 0.0, ramp)
    if left:
        wx[:ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False)
    if right:
        wx[w - ramp :] = np.linspace(1.0, 0.0, ramp)
    return wy[:, None] * wx[None, :]


def _plan_anime_hair_crop(main: np.ndarray, w: int, h: int) -> tuple[int, int, int, int]:
    """2.4.2：按主体顶部 22% 区域的实际中位 x 规划“居中”发丝裁剪框。

    旧版把发丝裁剪贴到主体 bbox 的最右侧，在横图 / 宽图（例如双手举过头顶）
    上会整体偏到右边，只裁到一侧头发和发饰。这里以头顶带中位 x 居中，并把
    框从 0.61×短边（上限 1024）放大到 0.66×短边（上限 1536）；与 2.4.1 的
    legacy 右对齐发丝框同时使用（两者取并集），避免单独用居中框时丢掉右侧
    发丝。贴边时夹到画面内。返回 (x0, y0, x1, y1)。
    """
    ys, xs = np.where(main)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    top_h = max(1, by1 - by0)
    top_end = by0 + max(1, int(round(0.22 * top_h)))
    _, top_xs = np.where(main[by0:top_end])
    head_cx = float(np.median(top_xs)) if top_xs.size else float((bx0 + bx1) / 2)
    s1 = int(np.clip(round(min(w, h) * 0.66), 640, 1536))
    s1 = min(s1, w, h)
    x0 = int(np.clip(round(head_cx - s1 / 2.0), 0, max(0, w - s1)))
    y0 = max(0, min(h - s1, by0 - int(round(0.08 * s1))))
    return (x0, y0, x0 + s1, y0 + s1)


def _plan_anime_hair_crop_legacy(main: np.ndarray, w: int, h: int) -> tuple[int, int, int, int]:
    """2.4.1 的右对齐发丝裁剪框（0.61×短边、上限 1024）。

    2.4.2 保留这个框与新的居中框一起跑：在 1280×2560 样图上，只改用居中框会
    把右侧头发 / 发饰裁掉，实测 refine 覆盖率从 33.22% 降到 32.61%。两者取并集
    既保留旧覆盖，又补上居中框多覆盖的左侧与上方发丝。
    """
    ys, xs = np.where(main)
    bx1, by0, by1 = int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    edge_margin = 0.35 * min(w, h)
    right = w if (w - bx1) <= edge_margin else min(w, bx1 + int(round(0.04 * w)))
    s1 = int(np.clip(round(min(w, h) * 0.61), 512, 1024))
    s1 = min(s1, w, h)
    x0 = max(0, right - s1)
    y0 = max(0, min(h - s1, by0 - int(round(0.08 * s1))))
    return (x0, y0, x0 + s1, y0 + s1)


def _plan_anime_hair_center_guard_x(main: np.ndarray, w: int, h: int) -> tuple[int, int]:
    """2.4.2：居中发丝框的横向保护范围（头发冠部 15% 区域 bbox ± 0.15×短边）。

    居中发丝框比旧框更靠左，会顺带看到左肩旁边的枝干 / 沙发边缘。实测只换居中框
    时，用户样图在小臂 / 沙发旁的左侧多出 4,375px（x 254–372, y 797–1195）背景。
    这里只让居中框在头发冠部横向范围外扩 0.15×短边内生效；旧的右对齐框不受影响。
    """
    ys, xs = np.where(main)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    top_end = by0 + max(1, int(round(0.15 * (by1 - by0))))
    _, top_xs = np.where(main[by0:top_end])
    if not top_xs.size:
        return (0, w)
    margin = int(round(0.15 * min(w, h)))
    return (max(0, int(top_xs.min()) - margin), min(w, int(top_xs.max()) + 1 + margin))


def refine_anime_alpha(
    im: Image.Image,
    alpha_img: Image.Image,
    isnet_img: Image.Image,
    birefnet_path: Path,
    enabled: bool = True,
) -> tuple[Image.Image, np.ndarray | None, dict]:
    """二次元高清的自动局部精修（2.2）。

    触发条件：ISNet 判定的二次元主体面积 >= BiRefNet 主体面积 × 1.30，且
    ISNet 有 >= 0.6% 画面的区域被 BiRefNet 判成背景（竖图/长发/大袖摆时常见）。

    补救步骤：
      1) 以人物 bbox 为基准，自动取「头部/发丝」和「袖摆/上身」两块局部正方形裁剪，
         用 BiRefNet HR 2048 再做一次抠图（局部上下文更大，能把整图漏掉的发丝和
         袖摆找回来）。裁剪边按羽化窗口合入，不会留下平直的裁剪切边。
      2) 用保持长宽比的 letterbox 构图再跑一次 BiRefNet HR，补回长袖、大裙摆等
         被 2048² 压扁后漏掉的轮廓。
      3) 用 ISNet 与 BiRefNet 高置信区域做「距离门控」的并集补充（只接受离人物
         主体不超过 0.07×短边 的补丁），再用连通域清理去掉孤立误检。

    返回 (最终 alpha, 背景清理附加区 bool 数组或 None, 诊断信息)。
    """
    w, h = im.size
    a = np.asarray(alpha_img.convert("L"), dtype=np.float32) / 255.0
    isn = np.asarray(isnet_img.convert("L"), dtype=np.float32) / 255.0
    cov0 = float((a > 0.5).mean())
    is_cov = float((isn > 0.5).mean())
    miss = (isn > 0.5) & (a < 0.35)
    info: dict = {
        "enabled": bool(enabled),
        "triggered": False,
        "baseCoverage": round(cov0, 4),
        "isnetCoverage": round(is_cov, 4),
        "missCoverage": round(float(miss.mean()), 4),
        "seconds": 0.0,
    }
    if not enabled or cov0 <= 0.0 or is_cov <= 0.0:
        return alpha_img, None, info
    ratio = is_cov / max(cov0, 1e-6)
    info["coverageRatio"] = round(ratio, 3)
    if ratio < 1.30 or float(miss.mean()) < 0.006:
        return alpha_img, None, info
    info["triggered"] = True
    t0 = time.perf_counter()
    log(f"anime refine: base={cov0:.4f} isnet={is_cov:.4f} ratio={ratio:.2f} miss={float(miss.mean()):.4f}")

    # 用“最大连通域”作人物锚点（2.1 的 filtered alpha 可能还带着顶部枝干之类的小杂点，
    # 直接取全图 bbox 会被拉到 y=0，裁剪框就全错了）。
    alab, an = ndimage.label(a > 0.5)
    asizes = np.bincount(alab.ravel(), minlength=an + 1)
    amain = alab == (int(np.argmax(asizes[1:])) + 1) if an else (a > 0.5)
    ys, xs = np.where(amain)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    # 主体贴近画面右缘（尤其竖图）时把“袖摆”裁剪贴到右缘，否则只留 4% 边距。
    edge_margin = 0.35 * min(w, h)
    right = w if (w - bx1) <= edge_margin else min(w, bx1 + int(round(0.04 * w)))
    # 头部/发丝裁剪（2.4.2）：保留 2.4.1 的右对齐框，再加一个按主体顶部居中、
    # 放大的新框；两块都跑 BiRefNet HR 后取并集，避免单独换居中框丢掉右侧发丝。
    legacy_hair_box = _plan_anime_hair_crop_legacy(amain, w, h)
    center_hair_box = _plan_anime_hair_crop(amain, w, h)
    center_guard_x = _plan_anime_hair_center_guard_x(amain, w, h)
    crop_plan: list[tuple[str, tuple[int, int, int, int]]] = []
    if legacy_hair_box == center_hair_box:
        crop_plan.append(("hair", center_hair_box))
    else:
        crop_plan.append(("hair", legacy_hair_box))
        crop_plan.append(("hair_center", center_hair_box))
    # 袖摆/上身裁剪：主体高度 29% 处，边长 0.5×短边
    s2 = int(np.clip(round(min(w, h) * 0.5), 480, 900))
    x0b = max(0, right - s2)
    y0b = max(0, min(h - s2, by0 + int(round(0.29 * (by1 - by0)))))
    sleeve_box = (x0b, y0b, x0b + s2, y0b + s2)
    crop_plan.append(("sleeve", sleeve_box))
    info["crops"] = [{"kind": kind, "box": [int(v) for v in box]} for kind, box in crop_plan]
    info["hairCenterGuardX"] = [int(center_guard_x[0]), int(center_guard_x[1])]
    log("anime refine boxes: " + " ".join(f"{kind}={box}" for kind, box in crop_plan))

    progress("matte_refine", 0.14, "正在对二次元人物的发丝与袖摆做局部二次抠图…")
    sess = _birefnet_new_session(birefnet_path)
    try:
        u = a.copy()
        for name, box in crop_plan:
            crop = im.crop(box)
            arr = np.asarray(crop.resize((2048, 2048), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            ca = _birefnet_infer(sess, arr)
            ca_img = Image.fromarray((ca * 255.0).round().astype(np.uint8), "L").resize(crop.size, Image.Resampling.BILINEAR)
            ca = np.asarray(ca_img, dtype=np.float32) / 255.0
            ca = np.clip((ca - 0.05) / 0.95, 0.0, 1.0)
            ramp = int(np.clip(round(0.06 * max(crop.size)), 24, 72))
            win = _crop_edge_window(
                crop.size[1], crop.size[0], ramp,
                left=box[0] > 0, right=box[2] < w, top=box[1] > 0, bottom=box[3] < h,
            )
            full = np.zeros((h, w), dtype=np.float32)
            full[box[1] : box[3], box[0] : box[2]] = ca * win
            if name == "hair_center":
                # 2.4.2：只允许居中发丝框在头发冠部 ± 0.15×短边 的横向范围内贡献；
                # 避免它把左肩旁的枝干 / 沙发边缘一并带进前景。旧 hair 框不受限制。
                gx0, gx1 = center_guard_x
                span = np.zeros(w, dtype=np.float32)
                span[gx0:gx1] = 1.0
                ramp = int(min(24, max(1, (gx1 - gx0) // 4)))
                if gx0 > 0:
                    span[gx0 : gx0 + ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False)
                if gx1 < w:
                    span[gx1 - ramp : gx1] = np.linspace(1.0, 0.0, ramp)
                full *= span[None, :]
            u = np.maximum(u, full)
            log(f"anime refine crop {name}: box={box} mean={float(ca.mean()):.4f}")

        progress("matte_refine", 0.21, "正在用等比构图复核被压扁的长发、袖摆与裙摆轮廓…")
        lb = _birefnet_letterbox_alpha(sess, im)
    finally:
        try:
            del sess
        except Exception:
            pass
        gc.collect()

    lab, n = ndimage.label(u > 0.5)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    main = lab == (int(np.argmax(sizes[1:])) + 1) if n else np.zeros_like(u, dtype=bool)
    dmain = ndimage.distance_transform_edt(~main)
    gate_d = int(np.clip(round(0.07 * min(w, h)), 32, 140))
    gate = dmain <= gate_d
    l_soft = np.clip((lb - 0.5) / 0.5, 0.0, 1.0) * (lb > 0.5)
    i_soft = np.clip((isn - 0.35) / 0.5, 0.0, 1.0) * (isn > 0.35)
    u2 = np.maximum.reduce([u, l_soft * gate, i_soft * gate])

    # 连通域清理：只保留与主体连通（2px 容差）或足够大的块，去掉孤立误检。
    adj = ndimage.binary_dilation(main, iterations=2)
    lab2, n2 = ndimage.label(u2 > 0.5)
    sz = np.bincount(lab2.ravel(), minlength=n2 + 1)
    keep = np.zeros(n2 + 1, dtype=bool)
    for cid in range(1, n2 + 1):
        if sz[cid] >= 20 and ((lab2 == cid) & adj).any():
            keep[cid] = True
    final = np.where(ndimage.binary_dilation(keep[lab2], iterations=2), u2, 0.0) if n2 else u2
    final = np.clip(final, 0.0, 1.0)

    # 背景重建时额外清理的“疑似衣物残片”区域：高置信 letterbox / ISNet 且靠近主体。
    flab, fn = ndimage.label(final > 0.5)
    if fn:
        fsizes = np.bincount(flab.ravel(), minlength=fn + 1)
        fm = flab == (int(np.argmax(fsizes[1:])) + 1)
        fd = ndimage.distance_transform_edt(~fm)
        extra = ((lb > 0.45) | (isn > 0.35)) & (fd <= gate_d) & (final < 0.5)
    else:
        extra = np.zeros((h, w), dtype=bool)

    out = Image.fromarray(np.clip(final * 255.0, 0, 255).round().astype(np.uint8), "L")
    info.update(
        {
            "gateDistance": int(gate_d),
            "finalCoverage": round(float((final > 0.5).mean()), 4),
            "extraMaskCoverage": round(float(extra.mean()), 4),
            "seconds": round(time.perf_counter() - t0, 1),
        }
    )
    log(
        f"anime refine done: coverage {cov0:.4f}->{float((final > 0.5).mean()):.4f} "
        f"gateD={gate_d} extraMask={float(extra.mean()):.4f} {info['seconds']}s"
    )
    return out, extra, info


# ---------------------------------------------------------------------------
# 二次元服饰 / 饰品补全（2.4 / 2.4.1 保守整块过滤）
# ---------------------------------------------------------------------------
def rescue_anime_costume(
    im: Image.Image,
    alpha_img: Image.Image,
    isnet_img: Image.Image,
    enabled: bool = True,
) -> tuple[Image.Image, dict]:
    """在保留 2.3 主体蒙版的前提下，保守补回整块浅色衣料 / 饰品（2.4.1）。

    2.4.0 的初版只用像素级规则（ISNet > 0.45、距离 ≤ 0.17×短边、Luma ≥ 150
    或 Saturation ≤ 0.30）决定是否补入，结果把与人物相接的浅色沙发靠垫、枝干、
    青绿色器皿也一并并入人物层，用户不得不拿成品再到外部去背景。

    2.4.1 改为「先找候选连通块，再审查整块颜色」：
      * 候选块仍须来自 ISNet > 0.45、距离当前 alpha ≤ 0.17×短边（上限 320px）
        且与主体相连（2px 容差）的像素，颜色偏浅或低饱和（作为粗筛）。
      * 候选块至少 150px；只有块的**中位 Luma ≥ 145 且中位饱和度 ≤ 0.17**
        才整块计入。黄褐枝干、绿色沙发 / 靠垫、青绿色器皿等背景块通常整块
        饱和度更高或更暗，会被整块拒绝，不会只留下边缘碎屑。
      * 仍只填补合并后内部的小孔（≤ 2500px）；对最终 mask 做 1px 高斯柔化，
        再与原 alpha 取最大值，保证 2.2/2.3 已经抠好的发丝与半透明边缘
        一个像素都不会被擦掉。
      * 扩张总面积超过画面 8%（2.4.0 为 20%）时视为异常并放弃。

    返回 (新 alpha 或原 alpha, 诊断信息)。这仍是启发式补全，不能保证找回
    每一片轻纱；与人物同色、低饱和的浅色道具仍可能被带入，界面上会如实提示。
    """
    w, h = im.size
    a = np.asarray(alpha_img.convert("L"), dtype=np.float32) / 255.0
    isn = np.asarray(isnet_img.convert("L"), dtype=np.float32) / 255.0
    base = a > 0.5
    info: dict = {
        "enabled": bool(enabled),
        "triggered": False,
        "gatePx": 0,
        "isnetThreshold": 0.45,
        "lightLuma": 150,
        "maxSaturation": 0.30,
        "componentMinPixels": 150,
        "componentMedianLumaMin": 145,
        "componentMedianSatMax": 0.17,
        "maxAddedCoverage": 0.08,
    }
    if not enabled or not base.any():
        return alpha_img, info
    t0 = time.perf_counter()

    short = min(w, h)
    gate = int(np.clip(round(0.17 * short), 48, 320))
    info["gatePx"] = gate
    dist = ndimage.distance_transform_edt(~base)

    rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    sat = (mx - mn) / np.maximum(mx, 1.0)
    light = (luma >= 150.0) | (sat <= 0.30)

    cand = (isn > 0.45) & (dist <= gate) & light & ~base
    if not cand.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    # 2.4.1：像素级粗筛后逐块审查。一个候选块只要整体不够浅 / 不够低饱和，
    # 就整块丢弃；避免 2.4.0 里枝干、沙发靠垫、青绿色器皿被整块并入。
    comp_n = 0
    kept_components = 0
    rejected_components = 0
    rejected_pixels = 0
    near_base = ndimage.binary_dilation(base, iterations=2)
    comp_lab, comp_n = ndimage.label(cand, structure=np.ones((3, 3)))
    kept = np.zeros((h, w), dtype=bool)
    if comp_n:
        sizes = np.bincount(comp_lab.ravel(), minlength=comp_n + 1)
        for cid in range(1, comp_n + 1):
            if sizes[cid] < 150:
                rejected_components += 1
                rejected_pixels += int(sizes[cid])
                continue
            m = comp_lab == cid
            med_y = float(np.median(luma[m]))
            med_s = float(np.median(sat[m]))
            if med_y < 145.0 or med_s > 0.17 or not bool((m & near_base).any()):
                rejected_components += 1
                rejected_pixels += int(sizes[cid])
                continue
            kept |= m
            kept_components += 1
    info.update(
        {
            "candidateComponents": int(comp_n),
            "keptComponents": int(kept_components),
            "rejectedComponents": int(rejected_components),
            "rejectedCandidatePixels": int(rejected_pixels),
        }
    )
    cand = kept
    if not cand.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    merged = base | cand
    # 只填小孔（衣料上的印花、饰品镂空、丝线间隙），不填手臂/发丝之间透出背景的大孔。
    filled = ndimage.binary_fill_holes(merged)
    holes = filled & ~merged
    lab, n = ndimage.label(holes)
    hole_pixels = 0
    if n:
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        keep = np.zeros(n + 1, dtype=bool)
        for cid in range(1, n + 1):
            if sizes[cid] <= 2500:
                keep[cid] = True
        kept = keep[lab]
        hole_pixels = int(kept.sum())
        merged = merged | kept

    soft = ndimage.gaussian_filter(merged.astype(np.float32), sigma=1.0)
    soft = np.clip((soft - 0.20) / 0.60, 0.0, 1.0)
    out = np.maximum(a, soft)
    added_cov = float((out > 0.5).mean() - base.mean())
    info.update(
        {
            "addedCoverage": round(added_cov, 4),
            "filledHolePixels": hole_pixels,
            "seconds": round(time.perf_counter() - t0, 2),
        }
    )
    # 2.4.1：正常整块白纱补全在 0.5%~8%；超过 8% 宁可回退，避免再次吞入背景。
    if added_cov < 0.0005 or added_cov > 0.08:
        log(f"anime costume rescue skipped: added={added_cov:.4f} gate={gate}")
        return alpha_img, info

    info["triggered"] = True
    out_img = Image.fromarray(np.clip(out * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(
        f"anime costume rescue: base={base.mean():.4f} +{added_cov:.4f} "
        f"gate={gate} holePx={hole_pixels} {info['seconds']}s"
    )
    return out_img, info


# ---------------------------------------------------------------------------
# 二次元服饰 / 衣角 / 饰品增强（2.4.2）
# ---------------------------------------------------------------------------
def extend_anime_hem(
    im: Image.Image,
    alpha_img: Image.Image,
    enabled: bool = True,
) -> tuple[Image.Image, dict]:
    """2.4.2：按「下装主色」延展下摆 / 裙摆 / 拖尾（只加不擦）。

    2.4.1 的服饰补全只回收浅色低饱和小块，像深青色长裙拖尾、铺在脚边的
    衣摆这类与背景同处画面下半部的大块衣料仍然容易漏掉。这里不再使用
    ISNet（它在这类拖尾上的置信度通常很低），而是：

      * 从人物**下半身**的已抠出区域统计主色 hue（只取出现最多的 1~2 个
        色相区间，避免把肤色 / 花瓣 / 木质背景的暖色也当成衣料）；
      * 只沿这些主色，找与当前人物 alpha 相接（2px 容差）、质心位于
        下半身带（主体 bbox 高度的 78% 以下）的同色连通块；
      * 单块面积 1000px ~ 7% 画面（防止把整片海洋 / 天空吞掉），块内
        中位饱和度 >=0.30、中位亮度 0.08~0.82；
      * 总新增不超过画面 10%，只补小孔（<=3000px），再与原 alpha 取最大值。

    典型的受益对象：长裙拖尾、铺地衣摆、下摆垂带。暖色的枝干 / 地板 /
    桌面不在「下装主色」里，不会被带入；上半身的同色靠垫 / 窗帘因为
    质心不落在下半身带也会被排除。仍是启发式：若下装主色本身与背景
    大件同色且相连，可能把同色背景带入，此时可用 --no-hem-extension 关闭。
    """
    t0 = time.perf_counter()
    a = np.asarray(alpha_img.convert("L"), dtype=np.float32) / 255.0
    base = a > 0.5
    info: dict = {
        "enabled": bool(enabled),
        "triggered": False,
        "palettePixels": 0,
        "hueBins": [],
        "hueMarginDeg": 20,
        "minSaturation": 0.30,
        "componentMinPixels": 1000,
        "componentMaxFraction": 0.07,
        "lowerBandFraction": 0.78,
        "maxAddedCoverage": 0.10,
        "seconds": 0.0,
    }
    if not enabled or not base.any():
        return alpha_img, info

    H, W = a.shape
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    delta = mx - mn
    hue = np.zeros_like(mx)
    nz = delta > 1e-6
    m = (mx == r) & nz
    hue[m] = ((g[m] - b[m]) / delta[m]) % 6
    m = (mx == g) & nz
    hue[m] = (b[m] - r[m]) / delta[m] + 2
    m = (mx == b) & nz
    hue[m] = (r[m] - g[m]) / delta[m] + 4
    hue = (hue * 60.0) % 360.0
    sat = np.where(mx > 0, delta / np.maximum(mx, 1e-6), 0.0)
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    main_lab, main_n = ndimage.label(base)
    if not main_n:
        return alpha_img, info
    main_sizes = np.bincount(main_lab.ravel(), minlength=main_n + 1)
    main = main_lab == (int(np.argmax(main_sizes[1:])) + 1)
    ys_main, _ = np.where(main)
    by0, by1 = int(ys_main.min()), int(ys_main.max())
    y_band = by0 + 0.78 * (by1 - by0)
    info["lowerBandY"] = int(round(y_band))

    # 「下装主色」只从人物下半部分的已抠出像素学习；上半身的发色、肤色、
    # 头饰以及背景花枝不参与调色板。
    yy_grid = np.arange(H, dtype=np.float32)[:, None]
    palette_region = yy_grid >= (by0 + 0.50 * (by1 - by0))
    fg = base & palette_region & (sat >= 0.25) & (luma >= 0.08) & (luma <= 0.85)
    fg_count = int(fg.sum())
    info["palettePixels"] = fg_count
    if fg_count < 500:
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info
    hist, edges = np.histogram(hue[fg], bins=18, range=(0.0, 360.0))
    peak = int(hist.max())
    # 只取计数最多的两个色相（色环上可能跨越 0°/360° 的也按环形距离处理），
    # 避免下半身少量肤色 / 背景暖色也进入调色板。
    threshold = max(fg_count * 0.004, peak * 0.15)
    ranked = sorted(range(len(hist)), key=lambda i: int(hist[i]), reverse=True)
    active = [i for i in ranked if hist[i] >= threshold][:2]
    info["hueBins"] = [
        {"from": int(edges[i]), "to": int(edges[i + 1]), "pixels": int(hist[i])}
        for i in active
    ]
    if not active:
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    margin = 20.0
    in_hue = np.zeros_like(base)
    for i in active:
        lo, hi = float(edges[i]), float(edges[i + 1])
        center = (lo + hi) / 2.0
        half = (hi - lo) / 2.0 + margin
        ring_dist = np.abs(((hue - center + 180.0) % 360.0) - 180.0)
        in_hue |= ring_dist <= half
    cand = (
        in_hue
        & (sat >= 0.30)
        & (luma >= 0.04)
        & (luma <= 0.90)
        & (~base)
    )
    if not cand.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    comp_lab, comp_n = ndimage.label(cand, structure=np.ones((3, 3)))
    sizes = np.bincount(comp_lab.ravel(), minlength=comp_n + 1)
    area_min = max(1000, int(round(0.00035 * W * H)))
    info["effectiveComponentMinPixels"] = area_min
    area_max = 0.07 * W * H
    near_base = ndimage.binary_dilation(base, iterations=2)
    keep = np.zeros((H, W), dtype=bool)
    rejected = 0
    accepted_boxes = []
    for cid in range(1, comp_n + 1):
        area = int(sizes[cid])
        if area < area_min or area > area_max:
            rejected += 1
            continue
        m = comp_lab == cid
        ys, xs = np.where(m)
        if float(ys.mean()) < y_band:
            rejected += 1
            continue
        if not bool((m & near_base).any()):
            rejected += 1
            continue
        med_sat = float(np.median(sat[m]))
        med_luma = float(np.median(luma[m]))
        if med_sat < 0.30 or med_luma < 0.08 or med_luma > 0.82:
            rejected += 1
            continue
        keep |= m
        accepted_boxes.append(
            {
                "box": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                "pixels": area,
                "medianSaturation": round(med_sat, 2),
                "medianLuma": round(med_luma, 2),
            }
        )
    info.update(
        {
            "candidateComponents": int(comp_n),
            "acceptedComponents": len(accepted_boxes),
            "rejectedComponents": int(rejected),
            "acceptedBoxes": accepted_boxes,
        }
    )
    if not keep.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info
    pre_added = float((keep & ~base).mean())
    if pre_added > 0.10:
        info["reason"] = "component-cap"
        info["rawAddedCoverage"] = round(pre_added, 4)
        info["seconds"] = round(time.perf_counter() - t0, 2)
        log(f"anime hem extension skipped: raw added={pre_added:.4f}")
        return alpha_img, info

    merged = base | keep
    filled = ndimage.binary_fill_holes(merged)
    holes = filled & ~merged
    lab_h, n_h = ndimage.label(holes)
    filled_pixels = 0
    if n_h:
        h_sizes = np.bincount(lab_h.ravel(), minlength=n_h + 1)
        keep_h = np.zeros(n_h + 1, dtype=bool)
        for cid in range(1, n_h + 1):
            if h_sizes[cid] <= 3000:
                keep_h[cid] = True
        kept_h = keep_h[lab_h]
        filled_pixels = int(kept_h.sum())
        merged = merged | kept_h
    added_cov = float((merged & ~base).mean())
    if added_cov > 0.10:
        info["reason"] = "cap"
        info["rawAddedCoverage"] = round(added_cov, 4)
        info["seconds"] = round(time.perf_counter() - t0, 2)
        log(f"anime hem extension skipped after hole fill: added={added_cov:.4f}")
        return alpha_img, info

    soft = ndimage.gaussian_filter(merged.astype(np.float32), sigma=1.0)
    soft = np.clip((soft - 0.20) / 0.60, 0.0, 1.0)
    out = np.maximum(a, soft)
    added_cov = float((out > 0.5).mean() - base.mean())
    if added_cov < 0.0008:
        info["reason"] = "below-min"
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    info.update(
        {
            "triggered": True,
            "addedCoverage": round(added_cov, 4),
            "filledHolePixels": filled_pixels,
            "seconds": round(time.perf_counter() - t0, 2),
        }
    )
    out_img = Image.fromarray(np.clip(out * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(
        f"anime hem extension: base={base.mean():.4f} +{added_cov:.4f} "
        f"bands={[(p['from'], p['to']) for p in info['hueBins']]} "
        f"components={len(accepted_boxes)} holes={filled_pixels} {info['seconds']}s"
    )
    return out_img, info


def rescue_anime_ornaments(
    im: Image.Image,
    alpha_img: Image.Image,
    enabled: bool = True,
) -> tuple[Image.Image, dict]:
    """2.4.2：回收下摆垂挂的浅色流苏 / 珠串 / 细长挂饰（只加不擦）。

    2.4.1 的服饰补全依赖 ISNet > 0.45；真实插画里白色流苏、珠串常被
    ISNet 判成背景（例如用户样图右侧流苏的 ISNet 响应接近 0），因此
    一直补不回来。这里针对「下半身、竖直细长、浅色低饱和、离主体较近」
    的独立小块做定向回收：

      * 亮度 >=0.62、饱和度 <=0.20 的像素（不含已抠区域）；
      * 连通块高度 >=40px、高宽比 >=1.8、面积 500~20000px、质心位于
        主体高度 62% 以下、离主体 <= 0.07×短边（上限 160px）；
      * 块内中位亮度 >=0.65、中位饱和度 <=0.18；
      * 再串上 12px 内的微小亮块（珠串 / 连接件，80~600px），
        用轻量闭运算桥接珠串与流苏之间的细缝；
      * 总新增不超过画面 2%，只补小孔，最终与原 alpha 取最大值。

    只用于下半身垂饰：不再把上半身的同色窗帘 / 花枝算进来（实验里
    上半身候选正是先前的误召回）。开关：--no-ornament-rescue。
    """
    t0 = time.perf_counter()
    a = np.asarray(alpha_img.convert("L"), dtype=np.float32) / 255.0
    base = a > 0.5
    info: dict = {
        "enabled": bool(enabled),
        "triggered": False,
        "brightLumaMin": 0.62,
        "maxSaturation": 0.20,
        "minHeightPx": 40,
        "minAspect": 1.8,
        "componentMinPixels": 500,
        "componentMaxPixels": 20000,
        "maxAddedCoverage": 0.02,
        "seconds": 0.0,
    }
    if not enabled or not base.any():
        return alpha_img, info
    H, W = a.shape
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    delta = mx - mn
    sat = np.where(mx > 0, delta / np.maximum(mx, 1e-6), 0.0)
    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

    main_lab, main_n = ndimage.label(base)
    if not main_n:
        return alpha_img, info
    main_sizes = np.bincount(main_lab.ravel(), minlength=main_n + 1)
    main = main_lab == (int(np.argmax(main_sizes[1:])) + 1)
    ys_main, xs_main = np.where(main)
    by0, by1 = int(ys_main.min()), int(ys_main.max())
    y_band = int(by0 + 0.62 * (by1 - by0))
    gate = int(np.clip(round(0.07 * min(H, W)), 48, 160))
    info["lowerBandY"] = y_band
    info["gatePx"] = gate

    dist = ndimage.distance_transform_edt(~base)
    bright = (luma >= 0.62) & (sat <= 0.20) & (~base)
    if not bright.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info
    lab, n = ndimage.label(bright, structure=np.ones((3, 3)))
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    keep = np.zeros((H, W), dtype=bool)
    seeds = []
    for cid in range(1, n + 1):
        area = int(sizes[cid])
        if area < 500 or area > 20000:
            continue
        m = lab == cid
        ys, xs = np.where(m)
        bw = int(xs.max() - xs.min() + 1)
        bh = int(ys.max() - ys.min() + 1)
        if bh < 40 or bh < 1.8 * bw:
            continue
        if float(ys.mean()) < y_band:
            continue
        min_dist = float(dist[m].min())
        if min_dist > gate:
            continue
        med_l = float(np.median(luma[m]))
        med_s = float(np.median(sat[m]))
        if med_l < 0.65 or med_s > 0.18:
            continue
        keep |= m
        seeds.append(
            {
                "box": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                "pixels": area,
                "minDistance": round(min_dist, 1),
                "medianLuma": round(med_l, 2),
                "medianSaturation": round(med_s, 2),
            }
        )
    info["seedCount"] = len(seeds)
    info["seeds"] = seeds
    if not keep.any():
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    # 串上流苏附近的珠子 / 连接件：只接受很小的亮块，且必须紧邻已保留部分。
    for _ in range(3):
        dk = ndimage.distance_transform_edt(~keep)
        grew = 0
        for cid in range(1, n + 1):
            if bool((lab == cid)[keep].any()):
                continue
            area = int(sizes[cid])
            if area < 80 or area > 600:
                continue
            m = lab == cid
            if float(dk[m].min()) > 12.0:
                continue
            if float(dist[m].min()) > gate + 20:
                continue
            if float(luma[m].mean()) < 0.62 or float(sat[m].mean()) > 0.20:
                continue
            keep |= m
            grew += area
        if not grew:
            break
    pre_added = float((keep & ~base).mean())
    if pre_added > 0.02:
        info["reason"] = "cap"
        info["rawAddedCoverage"] = round(pre_added, 4)
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    merged = base | keep
    # 珠串 / 流苏之间常有 5~8px 的细线或间隙：做 3 次 3×3 闭运算桥接，避免
    # 人物层里出现悬浮的流苏碎片；2.4.2 最终只允许闭运算在已验证饰物附近
    # （10px 内）生效，避免对人物其他轮廓做无关的小孔填充。
    closed = ndimage.binary_closing(merged, structure=np.ones((3, 3)), iterations=3)
    near_kept = ndimage.binary_dilation(keep, iterations=10)
    merged = merged | (closed & near_kept)
    soft = ndimage.gaussian_filter(merged.astype(np.float32), sigma=1.0)
    soft = np.clip((soft - 0.20) / 0.60, 0.0, 1.0)
    out = np.maximum(a, soft)
    added_cov = float((out > 0.5).mean() - base.mean())
    if added_cov > 0.02:
        info["reason"] = "cap"
        info["rawAddedCoverage"] = round(added_cov, 4)
        info["seconds"] = round(time.perf_counter() - t0, 2)
        return alpha_img, info

    info.update(
        {
            "triggered": True,
            "addedCoverage": round(added_cov, 4),
            "keptPixels": int(keep.sum()),
            "seconds": round(time.perf_counter() - t0, 2),
        }
    )
    out_img = Image.fromarray(np.clip(out * 255.0, 0, 255).round().astype(np.uint8), "L")
    log(
        f"anime ornament rescue: base={base.mean():.4f} +{added_cov:.4f} "
        f"seeds={len(seeds)} keptPx={int(keep.sum())} {info['seconds']}s"
    )
    return out_img, info


# ---------------------------------------------------------------------------
# 二次元背景场景识别（WD ViT Tagger v3，可选；2.2）
# ---------------------------------------------------------------------------
_SCENE_TAG_KEYS = (
    "tree", "branch", "cherry blossom", "petal", "flower", "leaf", "leaves", "grass", "plant", "forest",
    "garden", "bush", "moss", "indoors", "outdoors", "window", "curtain", "door", "wall", "floor",
    "ceiling", "roof", "architecture", "building", "house", "room", "classroom", "street", "city",
    "bridge", "stairs", "staircase", "railing", "fence", "table", "chair", "couch", "sofa", "bench",
    "bed", "shelf", "desk", "lantern", "lamp", "vase", "pillow", "cushion", "rug", "carpet",
    "book", "painting", "mirror", "clock", "basket", "sky", "cloud", "sun", "moon", "star",
    "sunset", "sunrise", "ocean", "sea", "beach", "wave", "lake", "river", "waterfall", "mountain",
    "hill", "field", "meadow", "path", "road", "snow", "rain", "night", "rainbow", "umbrella",
    "fountain", "statue", "pillar", "tower", "castle", "temple", "shrine", "torii", "butterfly",
    "windowpane", "shoji", "tatami", "stool", "teacup", "tea set", "cup", "plate", "bowl", "pot",
)
_SCENE_TAG_BLOCK = (
    "hair", "sleeve", "dress", "clothes", "clothing", "outfit", "glove", "shoe", "hat", "headwear",
    "ornament", "ribbon", "necklace", "jewelry", "smile", "eye", "face", "pose", "standing",
    "sitting", "holding", "character", "girl", "boy", "solo", "focus", "viewer", "skirt", "shirt",
    "jacket", "uniform", "bride", "maid", "nurse", "school", "tie", "bow", "earring", "bare",
    "thigh", "leg", "arm", "hand", "finger", "breast", "cleavage", "navel", "makeup", "silhouette",
    "shadow", "looking", "from behind", "from side", "glasses", "mask", "cape", "veil", "tassel",
    "bead", "pearl", "collar", "belt", "boot", "heel", "sandal", "kimono", "yukata", "haori",
    "sarong", "robe", "gown", "cloak", "scarf", "sock", "pantyhose", "thighhighs", "tail", "horn",
    "wing", "weapon", "sword", "gun", "instrument", "microphone", "food", "drink", "title",
    "watermark", "logo", "signature", "text", "border", "frame", "letterboxed", "blurry", "jpeg",
    "lowres", "artist", "bad", "idol", "vocaloid", "ear",
)


def _tagger_ready() -> bool:
    return _file_ok(WD_TAGGER_MODEL, 100_000_000) and WD_TAGGER_TAGS.is_file()


def _tagger_preprocess(img: Image.Image, size: int = 448) -> np.ndarray:
    """WD tagger 约定：白底补成正方形 → BICUBIC 缩到 448 → RGB 转 BGR，0..1 浮点。"""
    w, h = img.size
    side = max(w, h)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(img.convert("RGB"), ((side - w) // 2, (side - h) // 2))
    canvas = canvas.resize((size, size), Image.Resampling.BICUBIC)
    arr = np.asarray(canvas, dtype=np.float32)[:, :, ::-1]
    return arr[None]


def _is_scene_tag(tag: str) -> bool:
    t = tag.lower()
    if any(k in t for k in _SCENE_TAG_BLOCK):
        return False
    return any(k in t for k in _SCENE_TAG_KEYS)


def detect_scene_tags(im: Image.Image, alpha_img: Image.Image) -> tuple[list[str], dict]:
    """用 WD ViT Tagger v3 读原图 + “人物抠掉后”的图，只保留场景类标签。

    原图标签里混着大量人物/服饰词（1girl、long hair、dress…），直接塞进提示词会
    让 SDXL 更想画人。这里把 ISNet 人物区域涂成中性灰再标一次，以背景标签为主，
    并只放行场景白名单里的词（cherry blossoms / window / couch …）。模型缺失时
    静默跳过，退回 2.1 的通用动漫背景提示词。
    """
    info: dict = {"available": _tagger_ready(), "model": "wd-vit-tagger-v3", "threshold": 0.24, "tags": []}
    if not info["available"] or ort is None:
        return [], info
    try:
        rows = list(csv.DictReader(WD_TAGGER_TAGS.open(encoding="utf-8")))
        names = [r["name"].replace("_", " ") for r in rows]
        cats = np.array([int(r["category"]) for r in rows])
        so = ort.SessionOptions()
        so.log_severity_level = 3
        sess = ort.InferenceSession(str(WD_TAGGER_MODEL), sess_options=so, providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0]
        size = int(inp.shape[1]) if len(inp.shape) >= 4 and isinstance(inp.shape[1], int) else 448

        def probs_for(img: Image.Image) -> np.ndarray:
            feed = {inp.name: _tagger_preprocess(img, size)}
            out = np.asarray(sess.run(None, feed)[0][0], dtype=np.float32)
            if float(out.min()) < -0.05 or float(out.max()) > 1.02:
                out = 1.0 / (1.0 + np.exp(-np.clip(out, -60.0, 60.0)))
            return out

        p_full = probs_for(im)
        w, h = im.size
        arr = np.asarray(im.convert("RGB"), dtype=np.uint8).copy()
        m = np.asarray(alpha_img.convert("L"), dtype=np.float32) / 255.0 > 0.5
        m = ndimage.binary_dilation(m, iterations=max(2, round(0.004 * min(w, h))))
        arr[m] = 128
        p_masked = probs_for(Image.fromarray(arr, "RGB"))
        pm = np.maximum(p_full, p_masked)
        gi = np.where(cats == 0)[0]
        order = gi[np.argsort(pm[gi])[::-1]]
        picked: list[dict] = []
        for i in order:
            if float(pm[i]) < 0.24:
                break
            if _is_scene_tag(names[i]):
                picked.append({"tag": names[i], "probability": round(float(pm[i]), 3)})
            if len(picked) >= 14:
                break
        info["tags"] = picked
        tags = [t["tag"] for t in picked]
        log("scene tags: " + (", ".join(tags) if tags else "(none)"))
        return tags, info
    except Exception as exc:  # 标签模型只是锦上添花，失败不影响主流程
        log(f"scene tagger failed: {exc}")
        info["available"] = False
        info["error"] = str(exc)[:200]
        return [], info


def build_inpaint_mask(alpha_img: Image.Image, fraction: float, min_radius: int, max_radius: int = 128) -> tuple[np.ndarray, np.ndarray, int]:
    w, h = alpha_img.size
    alpha = np.asarray(alpha_img, dtype=np.float32) / 255.0
    base = alpha > 0.015
    labels, count = ndimage.label(base)
    if count > 1:
        sizes = np.bincount(labels.ravel())
        keep = np.zeros(count + 1, dtype=bool)
        keep[1:] = sizes[1:] >= 4
        base = keep[labels]
    radius = int(np.clip(round(min(w, h) * fraction), min_radius, max_radius))
    # 圆盘膨胀的 O(N) 等价写法：每个像素到最近 alpha 像素的距离 <= radius。
    mask = ndimage.distance_transform_edt(~base) <= radius
    coverage = float(mask.mean())
    if coverage > 0.94:
        raise PipelineError("人物及边缘区域覆盖了超过 94% 的画面，无法合理补全背景。请换一张背景更多的图片。")
    return alpha, mask, radius


# ---------------------------------------------------------------------------
# 提示词
# ---------------------------------------------------------------------------
_ZH_PROMPT_TERMS = [
    ("海浪", "ocean waves"), ("浪花", "white sea foam"), ("海边", "sandy beach, ocean"), ("海滩", "sandy beach, ocean"),
    ("沙滩", "sandy beach"), ("大海", "ocean"), ("海面", "ocean surface"), ("海平线", "sea horizon"), ("海", "sea"),
    ("蓝天", "blue sky"), ("白云", "white clouds"), ("云", "clouds"), ("天空", "sky"), ("晚霞", "glowing sunset clouds"),
    ("日落", "sunset"), ("夕阳", "sunset"), ("黄昏", "dusk"), ("日出", "sunrise"), ("阳光", "warm sunlight"),
    ("雪山", "snowy mountains"), ("山脉", "mountains"), ("山脊", "mountain ridge"), ("山", "mountains"),
    ("森林", "forest"), ("树林", "forest"), ("树木", "trees"), ("草原", "grassland meadow"), ("草地", "grassy meadow"),
    ("花园", "garden"), ("樱花", "cherry blossoms"), ("花", "flowers"), ("湖", "lake"), ("河", "river"),
    ("城市", "city"), ("街道", "street"), ("建筑", "buildings"), ("楼房", "buildings"), ("桥", "bridge"),
    ("教室", "classroom"), ("室内", "interior"), ("房间", "room"), ("窗户", "window"), ("窗", "window"),
    ("夜景", "night scene"), ("夜晚", "night"), ("星空", "starry sky"), ("星星", "stars"), ("月亮", "moon"),
    ("雪地", "snowy ground"), ("雪", "snow"), ("秋天", "autumn"), ("秋叶", "autumn leaves"), ("春天", "spring"),
    ("夏天", "summer"), ("冬天", "winter"), ("暖色", "warm colors"), ("冷色", "cool colors"),
    ("清晰", "sharp focus"), ("高清", "highly detailed"), ("写实", "photorealistic"), ("动漫", "anime illustration"),
    ("插画", "illustration"), ("水彩", "watercolor painting"), ("油画", "oil painting"), ("厚涂", "painterly illustration"),
]


def translate_prompt(prompt: str) -> str:
    prompt = re.sub(r"\s+", " ", (prompt or "").strip())[:400]
    if not prompt:
        return ""
    # 中文常见场景词映射；英文提示词原样保留，便于用户使用 SDXL 擅长的英文。
    zh_parts: list[str] = []
    remaining = prompt
    # 先长后短地匹配并“消费”已匹配的词，避免「海面/海平线」又命中单字「海」、
    # 「白云」又命中「云」，导致提示词重复或语义跑偏。
    for zh, en in sorted(_ZH_PROMPT_TERMS, key=lambda item: len(item[0]), reverse=True):
        if zh in remaining:
            if en not in zh_parts:
                zh_parts.append(en)
            remaining = remaining.replace(zh, " ")
    ascii_part = re.sub(r"[^\x20-\x7E]+", " ", prompt)
    ascii_part = re.sub(r"\s+", " ", ascii_part).strip(" ,")
    if ascii_part:
        return ascii_part[:360]
    if zh_parts:
        return ", ".join(zh_parts)[:360]
    return prompt[:360]


def build_prompts(
    subject: str, user_prompt: str, scene_tags: list[str] | None = None
) -> tuple[str, str, str, str]:
    translated = translate_prompt(user_prompt)
    prompt_source = "user" if translated else "generic"
    auto_tags = [str(t).strip() for t in (scene_tags or []) if str(t).strip()][:14]
    if not translated and subject == "anime" and auto_tags:
        translated = ", ".join(auto_tags)
        prompt_source = "auto-scene"
    if subject == "anime":
        base = (
            "scenery, no humans, a seamless, highly detailed anime illustration background continuation, empty scenery without people, "
            "detailed background art, clean line art, crisp edges, rich colors, matching the surrounding art style, high quality"
        )
        negative = (
            "1girl, 1boy, girl, boy, woman, man, person, people, character, face, hair, eyes, skin, clothes, solo, "
            "multiple girls, text, watermark, logo, signature, frame, split image, blurry, out of focus, smeared, lowres, "
            "photo, photorealistic, 3d render, realistic"
        )
        if prompt_source == "auto-scene":
            # 场景标签来自原图，容易把人物/服饰也带进来；再加一层人物与衣料负面词。
            negative += (
                ", person, human, figure, body, limbs, hand, arm, leg, feet, dress, kimono, robe, sleeve, "
                "clothing, fabric, cloth, drape"
            )
    else:
        base = (
            "a seamless, highly detailed continuation of the surrounding real-world background, empty scene without people, "
            "natural lighting matching the scene, bright airy atmosphere, realistic textures, crisp focus, high resolution, no people"
        )
        negative = (
            "person, people, woman, man, girl, boy, child, human, human figure, portrait, photoshoot, model, face, head, body, hair, silhouette, crowd, character, "
            "text, watermark, logo, frame, blurry, out of focus, smeared, lowres, "
            "painting, illustration, cartoon, anime, 3d render"
        )
    prompt = f"{translated}, {base}" if translated else base
    return prompt[:500], negative[:1200], translated, prompt_source


# ---------------------------------------------------------------------------
# 生成式背景重建（SDXL Inpainting + Real-ESRGAN）
# ---------------------------------------------------------------------------
def pick_gen_size(w: int, h: int, max_pixels: float, max_side: int = 2304) -> tuple[int, int]:
    """按统一比例把原图缩到生成像素预算，避免 2.0 的宽高独立夹取导致比例变形。"""
    scale = min(1.0, math.sqrt(max_pixels / float(w * h)), max_side / float(max(w, h)))
    gw = max(256, int(round(w * scale / 64.0)) * 64)
    gh = max(256, int(round(h * scale / 64.0)) * 64)
    return gw, gh


def make_scene_guide(im: Image.Image, mask: np.ndarray, work_side: int = 768) -> tuple[Image.Image, dict]:
    """由人物周围可见背景生成干净的行插值低频引导图（不含人物、不跑 LaMa）。

    只作为 SDXL strength=0.99 的弱初始信号。之前直接把原图当 image 时，
    约 6.8% 的初始 latent 会保留原人物轮廓：动漫天空出现人形阴影，真人 3MP
    甚至把残留轮廓补成另一个人。换成不含人物的背景引导即可根治。
    """
    w, h = im.size
    scale = min(1.0, work_side / float(max(w, h)))
    sw, sh = max(32, int(round(w * scale))), max(32, int(round(h * scale)))
    small = np.asarray(im.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    smask = np.asarray(
        Image.fromarray(mask.astype(np.uint8) * 255, "L").resize((sw, sh), Image.Resampling.BILINEAR)
    ) > 127
    known = ~smask
    if not known.any():
        raise PipelineError("遮罩覆盖了全部画面，无法估算背景引导色。")
    guide = small.copy()
    xs = np.arange(sw)
    row_has_known = np.zeros(sh, dtype=bool)
    one_side_rows = 0
    for y in range(sh):
        kx = np.where(known[y])[0]
        if kx.size == 0:
            continue
        row_has_known[y] = True
        left_idx = np.searchsorted(kx, xs, side="right") - 1
        right_idx = np.searchsorted(kx, xs, side="left")
        left_ok = left_idx >= 0
        right_ok = right_idx < kx.size
        both = left_ok & right_ok
        if both.any():
            lx = kx[np.clip(left_idx, 0, kx.size - 1)]
            rx = kx[np.clip(right_idx, 0, kx.size - 1)]
            t = np.where(both, (xs - lx) / np.maximum(1, rx - lx), 0.0).astype(np.float32)
            vals = small[y, lx] * (1.0 - t[:, None]) + small[y, rx] * t[:, None]
            guide[y, both] = vals[both]
        only_left = left_ok & ~right_ok
        if only_left.any():
            guide[y, only_left] = small[y, kx[-1]]
            one_side_rows += 1
        only_right = right_ok & ~left_ok
        if only_right.any():
            guide[y, only_right] = small[y, kx[0]]
            one_side_rows += 1
    # 整行都在遮罩里的情况：从上下最近的有信息行填充。
    if not row_has_known.all():
        good_rows = np.where(row_has_known)[0]
        for y in range(sh):
            if not row_has_known[y]:
                nearest = good_rows[np.argmin(np.abs(good_rows - y))]
                guide[y] = guide[nearest]
    sigma = max(1.5, min(sh, sw) * 0.010)
    blurred = ndimage.gaussian_filter(guide, (sigma, sigma, 0), mode="nearest")
    guide = np.where(smask[..., None], blurred, small)
    guide_img = Image.fromarray(np.clip(guide, 0, 255).round().astype(np.uint8), "RGB").resize(
        (w, h), Image.Resampling.LANCZOS
    )
    arr = np.asarray(guide_img, dtype=np.float32)
    orig_arr = np.asarray(im, dtype=np.float32)
    arr[~mask] = orig_arr[~mask]
    info = {
        "method": "row-interpolation",
        "workSize": [sw, sh],
        "emptyRows": int((~row_has_known).sum()),
        "oneSideRows": int(one_side_rows),
    }
    log(f"scene guide: work={sw}x{sh} emptyRows={info['emptyRows']} oneSideRows={one_side_rows}")
    return Image.fromarray(np.clip(arr, 0, 255).round().astype(np.uint8), "RGB"), info


def _load_quantized_unet():
    """用 optimum-quanto 读取 int8 weight-only 的 UNet。

    Diffusers 0.41 的 QuantoConfig 加载路径只支持 Linear 且与直接 save_pretrained
    的 state dict 不兼容；这里在空模型上重建 QModule 结构，再加载已保存的
    `_data/_scale` 权重（缺失/多余键均为 0，数值与 fp16 模型一致）。
    """
    from accelerate import init_empty_weights
    from diffusers import UNet2DConditionModel
    from optimum.quanto import qint8, quantize
    from safetensors.torch import load_file

    cfg = UNet2DConditionModel.load_config(str(SDXL_UNET_INT8_DIR))
    with init_empty_weights():
        unet = UNet2DConditionModel.from_config(cfg)
    quantize(unet, weights=qint8, activations=None)
    state = load_file(str(SDXL_UNET_INT8))
    missing, unexpected = unet.load_state_dict(state, strict=False, assign=True)
    if missing or unexpected:
        raise RuntimeError(f"int8 UNet 权重不匹配：缺少 {len(missing)} 项，多余 {len(unexpected)} 项")
    if any(p.is_meta for p in unet.parameters()):
        raise RuntimeError("int8 UNet 仍有未初始化参数")
    return unet


def _load_sdxl() -> tuple[object, str]:
    import torch
    from diffusers import StableDiffusionXLInpaintPipeline

    torch.backends.cuda.matmul.allow_tf32 = True
    try:
        torch.backends.cudnn.allow_tf32 = True
    except Exception:
        pass
    extra = {}
    precision = "fp16"
    if _file_ok(SDXL_UNET_INT8, 1_000_000_000):
        try:
            extra["unet"] = _load_quantized_unet()
            precision = "int8"
            log("sdxl unet: int8 weight-only (2.45 GB on disk)")
        except Exception as exc:
            log(f"int8 unet unavailable: {exc}")
            if not _file_ok(SDXL_UNET_FP16, 4_000_000_000):
                raise PipelineError("SDXL int8 UNet 加载失败，且没有可回退的 fp16 UNet。请运行 scripts/setup_runtime.ps1。") from exc
    elif not _file_ok(SDXL_UNET_FP16, 4_000_000_000):
        raise PipelineError("缺少 SDXL 背景重建模型。请运行 scripts/setup_runtime.ps1。")
    pipe = StableDiffusionXLInpaintPipeline.from_pretrained(
        str(SDXL_DIR),
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
        local_files_only=True,
        **extra,
    )
    pipe.enable_model_cpu_offload()
    # diffusers 0.41 的 tiling/slicing 在 VAE 上，而不是在 Pipeline 上。
    try:
        pipe.vae.enable_tiling()
    except Exception as exc:
        log(f"vae tiling unavailable: {exc}")
    try:
        pipe.vae.enable_slicing()
    except Exception as exc:
        log(f"vae slicing unavailable: {exc}")
    try:
        pipe.set_progress_bar_config(disable=True)
    except Exception:
        pass
    return pipe, precision


def run_sdxl_inpaint(
    im: Image.Image,
    mask: np.ndarray,
    subject: str,
    quality: str,
    user_prompt: str,
    guide: Image.Image,
    scene_tags: list[str] | None = None,
) -> tuple[Image.Image, dict, float, tuple[int, int]]:
    """高分辨率 SDXL Inpainting：干净背景引导 + 弱初始信号 + 整块重建。"""
    w, h = im.size
    budget = 3_000_000.0 if quality == "high" else 2_500_000.0
    pixels = float(w * h)
    target_pixels = min(budget, pixels if pixels < 1_400_000.0 else max(1_400_000.0, pixels * 0.50))
    gw, gh = pick_gen_size(w, h, target_pixels)
    steps = 28 if quality == "high" else 16
    guidance = 7.5
    seed = 20261219
    strength = 0.99
    prompt, negative, translated, prompt_source = build_prompts(subject, user_prompt, scene_tags)
    log(f"sdxl gen size={gw}x{gh} ({gw * gh / 1e6:.2f}MP) steps={steps} guidance={guidance} strength={strength} seed={seed} subject={subject}")
    log(f"sdxl prompt: {prompt}")
    log(f"sdxl negative: {negative}")

    progress("engine_load", 0.38, "正在加载高分辨率场景重建模型：SDXL Inpainting…")
    t_load = time.perf_counter()
    pipe, precision = _load_sdxl()
    load_ms = (time.perf_counter() - t_load) * 1000.0
    log(f"sdxl loaded in {load_ms:.0f}ms (unet={precision})")

    im_gen = guide.resize((gw, gh), Image.Resampling.LANCZOS)
    mask_small = np.asarray(
        Image.fromarray((mask.astype(np.uint8) * 255), "L").resize((gw, gh), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) > 96.0
    # 缩小后仍保证蒙版内部完全被覆盖，避免头发/衣角边缘像素漏进生成上下文。
    mask_small = ndimage.binary_dilation(mask_small, iterations=2)
    mask_gen_img = Image.fromarray((mask_small.astype(np.uint8) * 255), "L")

    state = {"last_emit": 0.0}

    def on_step_end(p, step, timestep, callback_kwargs):
        now = time.perf_counter()
        if now - state["last_emit"] > 0.6 or step + 1 >= steps:
            state["last_emit"] = now
            progress(
                "inpaint",
                0.42 + 0.38 * (step + 1) / float(steps),
                f"正在依据背景引导生成高分辨率纹理：第 {step + 1}/{steps} 步…",
            )
        return callback_kwargs

    progress("inpaint", 0.42, "正在重塑天空、海面、山林或街道的高分辨率结构与纹理…")
    t_gen = time.perf_counter()
    torch = __import__("torch")
    try:
        torch.cuda.reset_peak_memory_stats()
    except Exception:
        pass
    generator = torch.Generator(device="cuda").manual_seed(seed)
    try:
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            image=im_gen,
            mask_image=mask_gen_img,
            width=gw,
            height=gh,
            strength=strength,
            num_inference_steps=steps,
            guidance_scale=guidance,
            generator=generator,
            output_type="pil",
            callback_on_step_end=on_step_end,
        )
    finally:
        try:
            del pipe
        except Exception:
            pass
        gc.collect()
        try:
            torch.cuda.empty_cache()
        except Exception:
            pass
    gen_ms = (time.perf_counter() - t_gen) * 1000.0
    painted_gen = result.images[0].convert("RGB")
    try:
        peak_mb = round(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0))
    except Exception:
        peak_mb = None
    log(f"sdxl generation done: {gen_ms:.0f}ms peakVram={peak_mb}MB")
    info = {
        "prompt": prompt,
        "negative": negative,
        "userPrompt": translated,
        "promptSource": prompt_source,
        "steps": steps,
        "guidance": guidance,
        "strength": strength,
        "seed": seed,
        "genSize": [gw, gh],
        "loadMs": round(load_ms),
        "genMs": round(gen_ms),
        "unetPrecision": precision,
        "peakVramMb": peak_mb,
        "model": f"SDXL Inpainting 0.1（{precision} UNet）",
    }
    return painted_gen, info, load_ms + gen_ms, (gw, gh)


def _run_esrgan(painted: Image.Image, model_path: Path, prefer_cuda: bool = True) -> tuple[Image.Image, float, str]:
    """Real-ESRGAN x2 ONNX（动态输入、RGB 0..1、NCHW）；优先 CUDA，失败回退 CPU。"""
    t0 = time.perf_counter()
    arr = np.ascontiguousarray(
        np.asarray(painted.convert("RGB"), dtype=np.float32).transpose(2, 0, 1)[None] / 255.0,
        dtype=np.float32,
    )
    so = ort.SessionOptions()
    so.log_severity_level = 3

    def run(providers, provider_options=None):
        kwargs = {"sess_options": so, "providers": providers}
        if provider_options is not None:
            kwargs["provider_options"] = provider_options
        sess = ort.InferenceSession(str(model_path), **kwargs)
        actual = (sess.get_providers() or ["CPUExecutionProvider"])[0]
        out = sess.run(None, {sess.get_inputs()[0].name: arr})[0]
        del sess
        return out, actual

    if prefer_cuda:
        _preload_ort_cuda_runtime()
        # 2.5.0：与 LaMa 相同的 CUDA 分配策略。Real-ESRGAN 默认的
        # kNextPowerOfTwo + 大 workspace 会让宿主内存提交和显存明显上升；
        # 改成 kSameAsRequested / HEURISTIC / 关闭大 workspace 后实测峰值
        # RSS 2.98 -> 1.77 GB、提交 11.0 -> 8.06 GB，上采样像素逐字节一致。
        cuda_options = {
            "arena_extend_strategy": "kSameAsRequested",
            "cudnn_conv_algo_search": "HEURISTIC",
            "cudnn_conv_use_max_workspace": "0",
        }
        try:
            out, actual = run(
                ["CUDAExecutionProvider", "CPUExecutionProvider"], [cuda_options, {}]
            )
        except Exception as exc:
            log(f"esrgan CUDA failed, retrying on CPU: {exc}")
            out, actual = run(["CPUExecutionProvider"])
    else:
        out, actual = run(["CPUExecutionProvider"])
    out = np.asarray(out, dtype=np.float32)[0].transpose(1, 2, 0)
    if float(out.max()) > 1.5:
        out = out / 255.0
    out = np.clip(out, 0.0, 1.0)
    img = Image.fromarray((out * 255.0).round().astype(np.uint8), "RGB")
    ms = (time.perf_counter() - t0) * 1000.0
    device = "CUDA" if actual.startswith("CUDA") else "CPU"
    return img, ms, device


def upscale_painted(
    painted_gen: Image.Image,
    w: int,
    h: int,
    quality: str,
    subject: str,
    esrgan_available: bool,
    prefer_cuda: bool = True,
) -> tuple[Image.Image, str, float]:
    """把生成背景提升到原图尺寸。两档都优先 Real-ESRGAN ×2，失败回退 Lanczos。"""
    t0 = time.perf_counter()
    painted = painted_gen
    upscaler = "lanczos"
    if esrgan_available and ort is not None and _file_ok(ESRGAN_MODEL, 5_000_000):
        try:
            progress("detail", 0.86, "正在提升生成背景的细节与清晰度（Real-ESRGAN x2 · CUDA）…")
            enhanced, ms, device = _run_esrgan(painted_gen, ESRGAN_MODEL, prefer_cuda=prefer_cuda)
            log(f"esrgan done: {ms:.0f}ms device={device} {painted_gen.size} -> {enhanced.size}")
            painted = enhanced
            upscaler = f"Real-ESRGAN x2（{device}）"
        except Exception as exc:
            log(f"esrgan failed, fallback to lanczos: {exc}")
            painted = painted_gen
    if painted.size != (w, h):
        painted = painted.resize((w, h), Image.Resampling.LANCZOS)
    if upscaler == "lanczos":
        painted = painted.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    else:
        # ESRGAN 补足中高频后只做极轻收尾；动漫稍轻，避免手绘边缘塑料化。
        painted = painted.filter(ImageFilter.UnsharpMask(radius=0.8, percent=6 if subject == "anime" else 8, threshold=2))
    ms = (time.perf_counter() - t0) * 1000.0
    return painted, upscaler, ms


def harmonize_boundary(orig: Image.Image, painted: Image.Image, mask: np.ndarray) -> tuple[Image.Image, dict]:
    """用调和插值（Laplace）把边界色差平滑外推到整个遮罩，只校色调不换结构。

    2.0 用 LaMa 低频替换整个遮罩（等价于让 SDXL 只剩高频），导致动漫灰黑竖条
    与真人海浪中尺度被抹平；而完全不做低频校正时，SDXL 整块天空/海面会比
    周围偏亮，合成后又出现人形明暗轮廓。这里在遮罩边界比较“原图可见区低频”
    与“生成图低频”的差值，再以边界值为 Dirichlet 条件在洞内求解 Laplace 方程，
    得到一张平滑的低频校正面具；把它加到 SDXL 结果上既保持整块细节清晰，
    又让颜色 / 曝光从边界到中心自然过渡。
    """
    H, W = mask.shape
    sw = max(64, int(round(W * min(1.0, 512.0 / float(max(W, H))))))
    sh = max(64, int(round(H * sw / float(W))))
    s_orig = np.asarray(orig.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    s_paint = np.asarray(painted.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    s_mask = np.asarray(
        Image.fromarray(mask.astype(np.uint8) * 255, "L").resize((sw, sh), Image.Resampling.BILINEAR)
    ) > 127
    sigma = max(1.5, max(4.0, 0.004 * min(H, W)) * sw / W)
    known = (~s_mask).astype(np.float32)
    hole = s_mask.astype(np.float32)
    G3 = lambda a: ndimage.gaussian_filter(a, (sigma, sigma, 0), mode="nearest")
    G2 = lambda a: ndimage.gaussian_filter(a, (sigma, sigma), mode="nearest")
    o_lp = G3(s_orig * known[..., None]) / (G2(known)[..., None] + 1e-6)
    p_lp = G3(s_paint * hole[..., None]) / (G2(hole)[..., None] + 1e-6)
    diff = np.clip(o_lp - p_lp, -40.0, 40.0)
    diff = np.nan_to_num(diff, nan=0.0, posinf=0.0, neginf=0.0)
    d = ndimage.distance_transform_edt(s_mask)
    layer = s_mask & (d <= 2.0)
    D = np.zeros((sh, sw, 3), dtype=np.float32)
    D[layer] = diff[layer]
    active = s_mask & ~layer
    iterations = 0
    if active.any():
        for iterations in range(1, 1201):
            pad = np.pad(D, ((1, 1), (1, 1), (0, 0)), mode="edge")
            avg = (pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]) * 0.25
            delta = float(np.abs(avg[active] - D[active]).max())
            D[active] = avg[active]
            if delta < 0.02:
                break
    D = ndimage.gaussian_filter(D, (0.6, 0.6, 0), mode="nearest")
    D = np.clip(D, -48.0, 48.0)
    D[~s_mask] = 0.0
    off_channels = [
        np.asarray(
            Image.fromarray(np.ascontiguousarray(D[..., c], dtype=np.float32), "F").resize(
                (W, H), Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        )
        for c in range(3)
    ]
    offset = np.stack(off_channels, axis=-1)
    offset[~mask] = 0.0
    paint_arr = np.asarray(painted, dtype=np.float32)
    arr = paint_arr + offset
    arr[~mask] = paint_arr[~mask]
    arr = np.clip(arr, 0.0, 255.0)
    info = {
        "method": "harmonic-laplace",
        "workSize": [sw, sh],
        "iterations": iterations,
        "maxOffset": round(float(np.abs(offset).max()), 2),
        "meanOffset": round(float(np.abs(offset[mask]).mean()), 2),
    }
    log(f"harmonic harmonize: work={sw}x{sh} iterations={iterations} maxOffset={info['maxOffset']} meanOffset={info['meanOffset']}")
    return Image.fromarray(arr.round().astype(np.uint8), "RGB"), info


# ---------------------------------------------------------------------------
# 兼容模式：LaMa（1.0 背景补全）
# ---------------------------------------------------------------------------
def _create_lama_session(model_path: Path, use_cuda: bool):
    so = ort.SessionOptions()
    so.log_severity_level = 3
    if use_cuda:
        opts = {
            "arena_extend_strategy": "kSameAsRequested",
            "cudnn_conv_algo_search": "HEURISTIC",
            "cudnn_conv_use_max_workspace": "0",
        }
        return ort.InferenceSession(
            str(model_path),
            sess_options=so,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
            provider_options=[opts, {}],
        )
    return ort.InferenceSession(str(model_path), sess_options=so, providers=["CPUExecutionProvider"])


def run_lama(
    im: Image.Image,
    mask: np.ndarray,
    max_side: int,
    max_pixels: int,
    inpaint_path: Path,
    progress_start: float = 0.33,
    progress_span: float = 0.19,
) -> tuple[Image.Image, str, float, tuple[int, int]]:
    w, h = im.size
    scale = min(1.0, max_side / max(w, h), math.sqrt(max_pixels / float(w * h)))
    tw = max(16, int(round(w * scale)))
    th = max(16, int(round(h * scale)))
    out_w = ((tw + 15) // 16) * 16
    out_h = ((th + 15) // 16) * 16

    im_small = im if (tw, th) == (w, h) else im.resize((tw, th), Image.Resampling.LANCZOS)
    mask_img = Image.fromarray((mask.astype(np.uint8) * 255), "L")
    if (tw, th) != (w, h):
        mask_small = np.asarray(mask_img.resize((tw, th), Image.Resampling.BILINEAR), dtype=np.float32) > 96.0
    else:
        mask_small = mask.copy()

    img_arr = np.asarray(im_small, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    mask_arr = mask_small.astype(np.float32)[None, None]
    if (out_w, out_h) != (tw, th):
        img_arr = np.pad(img_arr, ((0, 0), (0, 0), (0, out_h - th), (0, out_w - tw)), mode="symmetric")
        mask_arr = np.pad(mask_arr, ((0, 0), (0, 0), (0, out_h - th), (0, out_w - tw)), mode="edge")
    feeds = {"image": np.ascontiguousarray(img_arr, dtype=np.float32), "mask": np.ascontiguousarray(mask_arr, dtype=np.float32)}

    progress("inpaint_load", progress_start, "正在加载背景结构与色调补全模型：LaMa…")
    t0 = time.perf_counter()
    cuda_available = False
    try:
        cuda_available = ort is not None and "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        cuda_available = False
    sess = None
    device = "CPU"
    if cuda_available:
        try:
            _preload_ort_cuda_runtime()
            sess = _create_lama_session(inpaint_path, True)
            if sess.get_providers() and sess.get_providers()[0] == "CUDAExecutionProvider":
                device = "CUDA"
        except Exception as exc:
            log(f"CUDA session unavailable, falling back to CPU: {exc}")
            sess = None
    if sess is None:
        sess = _create_lama_session(inpaint_path, False)
    load_ms = (time.perf_counter() - t0) * 1000.0
    log(f"lama session ready: {device}, load={load_ms:.0f}ms")

    progress("inpaint", progress_start + progress_span * 0.45, f"正在推断人物背后的背景结构、地平线与大色块（{tw}×{th}，{device}）…")
    t1 = time.perf_counter()
    try:
        out = sess.run(None, feeds)[0]
    except Exception as exc:
        if device == "CUDA":
            log(f"CUDA inference failed, retrying on CPU: {exc}")
            try:
                del sess
            except Exception:
                pass
            gc.collect()
            sess = _create_lama_session(inpaint_path, False)
            device = "CPU"
            progress("inpaint", progress_start + progress_span * 0.72, "显卡推理失败，已自动改用 CPU 继续补全背景，耗时会更长一些…")
            out = sess.run(None, feeds)[0]
        else:
            raise
    infer_ms = (time.perf_counter() - t1) * 1000.0
    res = np.asarray(out[0], dtype=np.float32).transpose(1, 2, 0)
    if float(res.max()) <= 1.5:
        res = res * 255.0
    res = np.clip(res[:th, :tw], 0.0, 255.0).round().astype(np.uint8)
    painted = Image.fromarray(res, "RGB")
    if (tw, th) != (w, h):
        painted = painted.resize((w, h), Image.Resampling.LANCZOS)
        painted = painted.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
    log(f"lama done: infer={infer_ms:.0f}ms device={device} size={tw}x{th}")
    return painted, device, load_ms + infer_ms, (tw, th)


# ---------------------------------------------------------------------------
# 合成、保存、校验
# ---------------------------------------------------------------------------
def composite_scene(orig: Image.Image, painted: Image.Image, mask: np.ndarray, feather_px: float = 12.0) -> Image.Image:
    """仅替换遮罩内部；遮罩外的每个像素都保持原图字节不变。

    2.0 的 gaussian(mask)*1.18 + where(mask) 在边界处从 0 直接跳到约 0.59，
    反而会产生一条可见的轮廓接缝。2.1 改用距离场：边界权重严格为 0，
    向内按 smoothstep 平滑升到 1；羽化宽度小于外扩半径，不会带回人物边缘。
    """
    dist = ndimage.distance_transform_edt(mask)
    t = np.clip(dist / max(0.5, float(feather_px)), 0.0, 1.0)
    soft = t * t * (3.0 - 2.0 * t)
    soft = np.where(mask, soft, 0.0)
    orig_arr = np.asarray(orig, dtype=np.float32)
    paint_arr = np.asarray(painted, dtype=np.float32)
    out = orig_arr * (1.0 - soft[..., None]) + paint_arr * soft[..., None]
    return Image.fromarray(np.clip(out, 0.0, 255.0).round().astype(np.uint8), "RGB")


def save_png(im: Image.Image, path: Path, icc: bytes | None, mode: str | None = None) -> None:
    kwargs = {"compress_level": 6}
    if icc:
        kwargs["icc_profile"] = icc
    if mode:
        im = im.convert(mode)
    im.save(path, "PNG", **kwargs)


def save_zip(fg_path: Path, bg_path: Path, zip_path: Path, width: int, height: int, quality: str, subject: str, engine: str, prompt: str) -> None:
    readme = "\n".join(
        [
            "小米景深壁纸 · 两层图片（景深壁纸 2.5.0）",
            "========================================",
            f"分辨率：{width} × {height}（两张图必须同尺寸）",
            f"生成档位：{'高清（BiRefNet HR 2048 + SDXL 3MP 重建 + Real-ESRGAN ×2）' if quality == 'high' else '快速（快速抠图 + SDXL 2.5MP 重建 + Real-ESRGAN ×2）'}",
            f"人物类型：{'二次元插画' if subject == 'anime' else '真人照片'}",
            f"背景重建：{'SDXL Inpainting 高分辨率重建 + Real-ESRGAN ×2 + 调和色调协调' if engine == 'generative' else 'LaMa 兼容模式'}",
            f"背景提示词：{prompt or '（自动依据周围画面）'}",
            "二次元增强：检测到明显漏抠时会自动做局部二次抠图 + 等比构图复核；2.5.0 保留 2.4.2 的保守补全逻辑，",
            "    紧贴人物、整块以浅色低饱和为主的衣带 / 纱摆 / 花饰 / 流苏（只加不擦），",
            "    并按人物下半身主色延展同色衣摆 / 拖尾，再回收下摆的流苏 / 珠串（同样只加不擦）。",
            "    2.4.1 已修复 2.4.0 把沙发靠垫、枝干等背景误并入人物层的问题。",
            "    未填写背景描述时，会自动识别可见背景里的场景元素（樱花、窗、沙发…）来约束补全。",
            "",
            "foreground.png —— 人物层：RGBA PNG，只有人物与服饰 / 饰品，透明区 alpha=0。",
            "background.png —— 场景层：RGB PNG，完整背景，原人物位置已由 AI 重建。",
            "",
            "透明通道说明（重要）：",
            "  foreground.png 是带 alpha 透明通道的 RGBA PNG：背景区 alpha=0（全透明），",
            "  不是白底图片。Windows 照片 / 部分相册 / 部分看图软件会用白色（或黑色）垫底显示",
            "  透明区，这只是预览效果；不要把预览截图当作人物层。",
            "  · 传到手机：把 layers.zip 作为“文件”发送（微信 / QQ 请用“文件”而不是“图片”），",
            "    在手机文件管理里解压；经图片发送、相册二次保存、转 JPG 都会丢失透明通道并变成白底。",
            "  · 设置壁纸：打开支持双层壁纸的小米主题（如「AP14 超级景深」等），在「插入壁纸 →",
            "    上层壁纸 / 前景壁纸」里用“文件管理”选择 foreground.png；下层 / 背景选择 background.png。",
            "  · 若上层显示白底或把下层盖住：多半是该入口把 PNG 当普通图片 / 转成了 JPG；请改用",
            "    “文件管理”选择原始 .png，并在电脑上确认文件后缀仍为 .png。",
            "",
            "使用提示：",
            "1. 在支持双层壁纸的小米主题里使用「插入壁纸 / 景深效果」时，",
            "   把 foreground.png 作为前景/上层人物层，background.png 作为背景/下层场景层。",
            "2. 两张图保持原始尺寸，不要单独缩放、裁剪或二次压缩，否则可能对不齐。",
            "3. 景深效果依赖系统版本与具体入口，不同 HyperOS / MIUI 版本的入口名称可能不同。",
            "4. 本插件在本机离线计算；原始图片不会离开这台电脑。",
            "5. 被人物挡住的背景由 SDXL 生成式重建，是合理推断而非真实找回；",
            "   人物占画面比例越大，越需要检查场景层是否符合预期，可在界面里填写背景描述重试。",
            "6. 背景以 2.5–3MP 生成后再用 Real-ESRGAN ×2 提升到原生级细节；",
            "   12MP 以内的原图可 1:1 覆盖，更大的图片会先得到约 10–12MP 的细节再缩放。",
            "",
            "生成时间：" + datetime.now().isoformat(timespec="seconds"),
        ]
    ) + "\n"
    tmp_readme = zip_path.parent / "_README.txt"
    tmp_readme.write_text(readme, encoding="utf-8")
    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as zf:
            zf.write(fg_path, "foreground.png")
            zf.write(bg_path, "background.png")
            zf.write(tmp_readme, "使用说明.txt")
    finally:
        try:
            tmp_readme.unlink()
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--quality", choices=["high", "fast"], default="high")
    parser.add_argument("--subject", choices=["auto", "real", "anime"], default="auto")
    parser.add_argument("--prompt", default="")
    parser.add_argument("--engine", choices=["auto", "generative", "classic"], default="auto")
    parser.add_argument("--original-name", default="")
    # 仅用于调试 / 人工修复：复用一张与原图同尺寸的灰度 alpha（0-255），跳过抠图模型。
    parser.add_argument("--alpha-file", default="")
    # 2.2 二次元增强：默认开启；出问题时可用这两个开关退回 2.1 的抠图 / 通用提示词。
    parser.add_argument("--no-anime-refine", action="store_true")
    parser.add_argument("--no-scene-tags", action="store_true")
    # 2.4 起二次元服饰 / 饰品补全：只对高清档（BiRefNet HR + ISNet 双模型）生效；
    # 2.4.1 使用整块颜色审查的保守策略，避免吞入背景。
    parser.add_argument("--no-costume-rescue", action="store_true")
    # 2.4.2：同色衣摆延展与下摆流苏 / 垂饰回收（只对二次元高清档生效）。
    parser.add_argument("--no-hem-extension", action="store_true")
    parser.add_argument("--no-ornament-rescue", action="store_true")
    args = parser.parse_args()

    if ort is None:
        progress("error", 0.0, "ONNX Runtime 加载失败")
        emit({"type": "error", "message": f"ONNX Runtime 加载失败：{_ORT_IMPORT_ERROR}"})
        return 2

    out_dir = args.output_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()
    timings: dict[str, float] = {}
    warnings: list[str] = []

    try:
        progress("load", 0.01, "正在读取并检查图片…")
        im, icc = load_input(args.input.expanduser())
        w, h = im.size
        if w < 128 or h < 128:
            raise PipelineError(f"图片太小（{w}×{h}）。请使用至少 128×128 像素的图片。")
        if w * h > 45_000_000:
            raise PipelineError(f"图片像素过多（{w}×{h}，约 {w * h / 1e6:.1f} 百万像素）。请先缩小到 4500 万像素以内。")
        log(f"input: {args.input} {w}x{h} quality={args.quality} subject={args.subject} engine={args.engine}")

        # 1) 真人 / 二次元路由
        subject_info = {
            "requested": args.subject,
            "resolved": "anime" if args.subject == "anime" else "real",
            "animeProbability": None,
            "source": "manual",
        }
        if args.subject == "auto":
            progress("subject", 0.03, "正在判断是真人照片还是二次元插画…")
            subject_info = classify_subject(im)
            subject_info["requested"] = "auto"
        subject_resolved = subject_info["resolved"]
        log(f"subject: requested={args.subject} resolved={subject_resolved} ({subject_info.get('source')})")

        matte_path, matte_label, matte_kind, use_generative, engine_warnings = require_models(
            args.quality, subject_resolved, args.engine
        )
        warnings.extend(engine_warnings)

        # 2) 人物蒙版
        precomputed_alpha = args.alpha_file.strip()
        if precomputed_alpha:
            progress("matte_load", 0.04, "正在读取已有的人物蒙版（调试 / 人工修复）…")
            alpha_img = Image.open(precomputed_alpha).convert("L")
            if alpha_img.size != (w, h):
                raise PipelineError(f"alpha 尺寸 {alpha_img.size} 与原图 {w}×{h} 不一致。")
            matte_device = "precomputed"
            matte_label = "人工修复 alpha（局部二次抠图）"
            matte_cost = 0.0
            anime_support_dropped = 0
            log(f"matte: using precomputed alpha {precomputed_alpha}")
        else:
            if matte_kind == "isnet":
                alpha_img, matte_device, matte_cost = run_isnet_anime(im, matte_path)
            else:
                alpha_img, matte_device, matte_cost = run_birefnet(im, args.quality, matte_path, matte_label)
            anime_support_dropped = 0
            support_img = None
            if subject_resolved == "anime" and matte_kind == "birefnet" and _file_ok(ISNET_MODEL, 50_000_000):
                # 高清档保留 BiRefNet HR 的发丝细节，再用 ISNet 的二次元主体域去掉背景花丛等误识别。
                progress("matte_refine", 0.26, "正在用二次元分割模型清理主体之外的误识别区域…")
                support_img, _, _ = run_isnet_anime(im, ISNET_MODEL, quiet=True)
                filtered, _kept, anime_support_dropped = filter_alpha_by_support(alpha_img, support_img)
                alpha_img = filtered
                if anime_support_dropped:
                    matte_label = matte_label + " + ISNet 主体过滤"

        # 2.2：二次元高清自动局部精修（只在明显漏抠时触发，真人 / 快速档不受影响）。
        refine_extra = None
        refine_info: dict = {"enabled": False, "triggered": False}
        if (
            not precomputed_alpha
            and not args.no_anime_refine
            and subject_resolved == "anime"
            and matte_kind == "birefnet"
            and support_img is not None
        ):
            progress("matte_refine", 0.27, "正在检查二次元人物的发丝、袖摆与裙摆是否被漏抠…")
            refined_alpha, refine_extra, refine_info = refine_anime_alpha(
                im, alpha_img, support_img, matte_path, enabled=True
            )
            if refine_info.get("triggered"):
                alpha_img = refined_alpha
                matte_label = matte_label + " + 局部二次抠图 / 等比构图复核"
                matte_cost += float(refine_info.get("seconds", 0.0)) * 1000.0
                log(f"anime refine applied: coverage={refine_info.get('finalCoverage')}")

        # 2.4 / 2.4.1：二次元服饰 / 饰品补全（只加不擦）。即使 2.2 refine 没触发，只要高清档
        # 有 ISNet 支持域，也会把紧贴人物的浅色衣带、纱摆、花饰、流苏补回 alpha。
        costume_info: dict = {"enabled": False, "triggered": False}
        if (
            not precomputed_alpha
            and not args.no_costume_rescue
            and subject_resolved == "anime"
            and matte_kind == "birefnet"
            and support_img is not None
        ):
            progress("matte_refine", 0.31, "正在补全二次元人物的服饰、饰品与浅色衣料…")
            rescued_alpha, costume_info = rescue_anime_costume(im, alpha_img, support_img, enabled=True)
            if costume_info.get("triggered"):
                alpha_img = rescued_alpha
                matte_label = matte_label + " + 服饰 / 饰品补全"
                matte_cost += float(costume_info.get("seconds", 0.0)) * 1000.0
                log(f"anime costume rescue applied: +{costume_info.get('addedCoverage')} coverage")

        # 2.4.2：同色系下摆 / 裙摆 / 拖尾延展（只加不擦）。2.4.1 的浅色补全
        # 只覆盖浅色低饱和小块；深青色拖尾、铺地衣摆由「下装主色」延展找回。
        hem_info: dict = {"enabled": False, "triggered": False}
        if (
            not precomputed_alpha
            and not args.no_hem_extension
            and subject_resolved == "anime"
            and matte_kind == "birefnet"
            and support_img is not None
        ):
            progress("matte_refine", 0.315, "正在按人物下装主色延展长裙拖尾与衣摆…")
            hem_alpha, hem_info = extend_anime_hem(im, alpha_img, enabled=True)
            if hem_info.get("triggered"):
                alpha_img = hem_alpha
                matte_label = matte_label + " + 同色衣摆延展"
                matte_cost += float(hem_info.get("seconds", 0.0)) * 1000.0
                log(f"anime hem extension applied: +{hem_info.get('addedCoverage')} coverage")

        # 2.4.2：回收下摆垂挂的浅色流苏 / 珠串 / 细长挂饰（只加不擦）。
        ornament_info: dict = {"enabled": False, "triggered": False}
        if (
            not precomputed_alpha
            and not args.no_ornament_rescue
            and subject_resolved == "anime"
            and matte_kind == "birefnet"
            and support_img is not None
        ):
            progress("matte_refine", 0.32, "正在回收下摆的流苏、珠串与细长挂饰…")
            ornament_alpha, ornament_info = rescue_anime_ornaments(im, alpha_img, enabled=True)
            if ornament_info.get("triggered"):
                alpha_img = ornament_alpha
                matte_label = matte_label + " + 流苏 / 垂饰回收"
                matte_cost += float(ornament_info.get("seconds", 0.0)) * 1000.0
                log(f"anime ornament rescue applied: +{ornament_info.get('addedCoverage')} coverage")
        timings["matteMs"] = round(matte_cost)
        progress("matte_done", 0.325, "人物蒙版已生成，正在准备背景重建遮罩…")

        # 3) 背景重建遮罩：比 1.0 略收紧（SDXL 对边界上下文更稳），仍留光晕防残影。
        fraction = 0.025 if args.quality == "high" else 0.035
        alpha, mask, dilate_radius = build_inpaint_mask(alpha_img, fraction, 10)
        mask_source = "person-alpha"
        if refine_extra is not None and bool(np.asarray(refine_extra).any()):
            # 2.2：背景清理区可以略大于人物 alpha——把紧贴人物的高置信“疑似衣物残片”
            # 也交给 SDXL 重画，避免它把这些残片当成参考、把背景继续补成衣服。
            mask_src = (alpha > 0.015) | np.asarray(refine_extra, dtype=bool)
            mask = ndimage.distance_transform_edt(~mask_src) <= dilate_radius
            mask_source = "person-alpha+scene-cleanup"
        person_coverage = float((alpha > 0.5).mean())
        mask_coverage = float(mask.mean())
        log(f"mask: coverage={mask_coverage:.4f} radius={dilate_radius} person={person_coverage:.4f} source={mask_source}")
        if mask_coverage > 0.72:
            warnings.append("人物及边缘区域占画面比例较大，补全的背景会更依赖模型推断；建议检查场景层的自然度，必要时换构图或填写背景描述。")
        elif mask_coverage > 0.48 and not translate_prompt(args.prompt):
            warnings.append("人物遮挡面积较大，背景由模型依据周围可见画面推断；建议检查场景层，必要时填写背景描述后重试。")

        # 2.2：二次元背景场景识别（可选；模型缺失时静默跳过）。
        scene_tags: list[str] = []
        scene_info: dict = {"available": False}
        if subject_resolved == "anime" and not args.no_scene_tags:
            progress("scene", 0.33, "正在识别可见背景里的场景元素，用来约束背景补全…")
            scene_tags, scene_info = detect_scene_tags(im, alpha_img)

        # 4) 背景生成
        background_engine = "generative" if use_generative else "classic"
        background_prompt = ""
        background_negative = ""
        background_prompt_user = translate_prompt(args.prompt)
        background_prompt_source = "user" if background_prompt_user else "generic"
        upscaler = "none"
        inpaint_model = "LaMa"
        inpaint_device = "CPU"
        inpaint_size = (0, 0)
        sdxl_load_ms = 0
        sdxl_gen_ms = 0
        inpaint_precision = ""
        peak_vram_mb = None
        guide_info: dict = {}
        harmonize_info: dict = {}
        guide_ms = 0.0
        feather_px = 12.0

        if use_generative:
            try:
                # 4a) 用可见背景估算一张干净、不含人影的低频引导图。
                progress("guide", 0.33, "正在根据人物周围的可见背景估算色调与结构引导…")
                t_guide = time.perf_counter()
                guide_img, guide_info = make_scene_guide(im, mask)
                guide_ms = (time.perf_counter() - t_guide) * 1000.0
                timings["guideMs"] = round(guide_ms)

                # 4b) 高分辨率 SDXL：干净引导只作为 strength=0.99 的弱初始信号。
                painted_gen, sdxl_info, gen_cost, gen_size = run_sdxl_inpaint(
                    im, mask, subject_resolved, args.quality, args.prompt, guide_img, scene_tags=scene_tags
                )
                background_prompt = sdxl_info["prompt"]
                background_negative = sdxl_info["negative"]
                background_prompt_user = sdxl_info.get("userPrompt", background_prompt_user)
                background_prompt_source = sdxl_info.get("promptSource", background_prompt_source)
                sdxl_load_ms = sdxl_info["loadMs"]
                sdxl_gen_ms = sdxl_info["genMs"]
                inpaint_model = "SDXL Inpainting 0.1"
                inpaint_precision = sdxl_info["unetPrecision"]
                peak_vram_mb = sdxl_info.get("peakVramMb")
                inpaint_device = "CUDA"
                inpaint_size = gen_size

                # 4c) Real-ESRGAN ×2 提升到原生级像素后缩放回精确原图尺寸。
                painted, upscaler, upscale_cost = upscale_painted(
                    painted_gen,
                    w,
                    h,
                    args.quality,
                    subject_resolved,
                    _file_ok(ESRGAN_MODEL, 5_000_000),
                    prefer_cuda=True,
                )
                timings["upscaleMs"] = round(upscale_cost)

                # 4d) 只在边界带协调色调；洞中心保留 SDXL 的全频细节。
                progress("harmonize", 0.91, "正在用调和插值协调背景的色调与曝光，同时保持内部清晰细节…")
                t_harmonize = time.perf_counter()
                painted, harmonize_info = harmonize_boundary(im, painted, mask)
                timings["harmonizeMs"] = round((time.perf_counter() - t_harmonize) * 1000.0)
                timings["inpaintMs"] = round(gen_cost + upscale_cost + timings["harmonizeMs"] + guide_ms)
                log(
                    f"background generated: engine=sdxl gen={gen_size} unet={inpaint_precision} "
                    f"upscaler={upscaler} guide={guide_ms:.0f}ms total={timings['inpaintMs']}ms"
                )
            except Exception as exc:
                if args.engine != "auto":
                    raise
                log("generative background failed, falling back to LaMa:\n" + traceback.format_exc())
                warnings.append("生成式背景重建失败，已自动回退到兼容模式；背景细节会少一些。")
                use_generative = False
                background_engine = "classic"
                guide_info = {}
                harmonize_info = {}

        if not use_generative:
            painted, inpaint_device, inpaint_cost, inpaint_size = run_lama(
                im,
                mask,
                2048 if args.quality == "high" else 1536,
                3_300_000 if args.quality == "high" else 2_000_000,
                MODELS / "biglama_dynamic.onnx",
                progress_start=0.42,
                progress_span=0.38,
            )
            timings["inpaintMs"] = round(inpaint_cost)
            timings["lamaMs"] = round(inpaint_cost)
            background_engine = "classic"
            inpaint_model = "LaMa"
            inpaint_precision = ""
            peak_vram_mb = None
            upscaler = "lanczos"
            background_prompt = ""
            background_negative = ""
            progress("harmonize", 0.86, "正在用调和插值协调背景的色调与曝光…")
            t_harmonize = time.perf_counter()
            painted, harmonize_info = harmonize_boundary(im, painted, mask)
            timings["harmonizeMs"] = round((time.perf_counter() - t_harmonize) * 1000.0)
            timings["inpaintMs"] = round(inpaint_cost + timings["harmonizeMs"])

        # 5) 合成、导出
        if background_engine == "generative":
            # 更宽的连续羽化：生成区通常比原图可见区更锐，渐变到原图可避免 1:1 下
            # 出现一条“纹理锐度突变”的竖直/轮廓线；同时保留至少 8px 安全边距，
            # 不会触及人物 alpha 边缘。
            feather_px = float(np.clip(min(dilate_radius - 8.0, dilate_radius * 0.72), 2.0, 48.0))
        else:
            feather_px = float(np.clip(dilate_radius * 0.25, 1.5, 20.0))
        progress("compose", 0.94, "正在合成场景层并保留遮罩外的原始背景细节…")
        background = composite_scene(im, painted, mask, feather_px=feather_px)
        foreground = im.convert("RGBA")
        foreground.putalpha(alpha_img)

        fg_path = out_dir / "foreground.png"
        bg_path = out_dir / "background.png"
        alpha_path = out_dir / "alpha.png"
        zip_path = out_dir / "layers.zip"
        progress("save", 0.96, "正在保存人物层、场景层与压缩包…")
        save_png(foreground, fg_path, icc, "RGBA")
        save_png(background, bg_path, icc, "RGB")
        save_png(alpha_img, alpha_path, None, "L")
        save_zip(fg_path, bg_path, zip_path, w, h, args.quality, subject_resolved, background_engine, background_prompt)

        # 2.4：ZIP 里那份人物层也要重新打开校验，保证分发出去的包确实是透明 RGBA，
        # 而不是只校验了磁盘上的单文件。
        try:
            with zipfile.ZipFile(zip_path) as zf:
                with zf.open("foreground.png") as zfh:
                    zfg = Image.open(io.BytesIO(zfh.read()))
                    zfg.load()
                    if zfg.mode != "RGBA":
                        raise PipelineError("内部错误：ZIP 内的人物层不是 RGBA PNG，透明背景会丢失。")
                    z_alpha = np.asarray(zfg.getchannel("A"), dtype=np.uint8)
                    if not (z_alpha.min() == 0 and z_alpha.max() >= 250):
                        raise PipelineError("内部错误：ZIP 内的人物层没有有效透明通道。")
        except PipelineError:
            raise
        except Exception as exc:
            raise PipelineError(f"内部错误：无法校验 ZIP 内的人物层透明通道（{type(exc).__name__}: {exc}）。") from exc

        # 6) 输出校验：尺寸、模式、人物 RGB 零改动、遮罩外背景零改动。
        fg_check = Image.open(fg_path)
        bg_check = Image.open(bg_path)
        if fg_check.size != (w, h) or bg_check.size != (w, h):
            raise PipelineError("内部错误：输出层尺寸与原图不一致。")
        if fg_check.mode != "RGBA":
            raise PipelineError("内部错误：人物层不是 RGBA PNG，透明背景会丢失。")
        alpha_check = np.asarray(fg_check.getchannel("A"), dtype=np.uint8)
        if not (alpha_check.min() == 0 and alpha_check.max() >= 250):
            raise PipelineError("内部错误：人物层没有生成有效透明通道。")
        # 2.4：把「真的是透明 PNG」写成可核查的数据（界面会显示，meta 也会记录）。
        # 注意：Windows 相册 / 微信图片 / 部分看图软件会用白底垫着显示透明 PNG，
        # 这里校验的是文件字节，而不是查看器的显示效果。
        alpha_stats = {
            "mode": "RGBA",
            "transparentPct": round(float((alpha_check == 0).mean() * 100.0), 1),
            "semiPct": round(float(((alpha_check > 0) & (alpha_check < 255)).mean() * 100.0), 1),
            "opaquePct": round(float((alpha_check == 255).mean() * 100.0), 1),
            "verified": True,
        }
        if bg_check.mode != "RGB":
            raise PipelineError("内部错误：场景层不是 RGB PNG。")
        orig_u8 = np.asarray(im, dtype=np.uint8)
        fg_rgb = np.asarray(fg_check.convert("RGB"), dtype=np.uint8)
        bg_arr = np.asarray(bg_check.convert("RGB"), dtype=np.uint8)
        fg_rgb_diff = int(np.abs(fg_rgb.astype(np.int16) - orig_u8.astype(np.int16)).max())
        outside = ~mask
        outside_diff = int(np.abs(bg_arr[outside].astype(np.int16) - orig_u8[outside].astype(np.int16)).max()) if outside.any() else 0
        log(f"validation: fgRgbMaxDiff={fg_rgb_diff} bgOutsideMaxDiff={outside_diff} outsidePixels={int(outside.sum())}")
        if fg_rgb_diff != 0:
            raise PipelineError("内部错误：人物层 RGB 像素与原图不一致。")
        if outside_diff != 0:
            raise PipelineError("内部错误：场景层在遮罩之外发生了像素改动。")

        timings["totalMs"] = round((time.perf_counter() - t_all) * 1000.0)
        meta = {
            "version": "2.5.0",
            "width": w,
            "height": h,
            "quality": args.quality,
            "subjectRequested": args.subject,
            "subject": subject_resolved,
            "subjectInfo": subject_info,
            "matteModel": matte_label,
            "matteDevice": matte_device,
            "matteSource": "precomputed" if precomputed_alpha else "model",
            "animeCostumeRescue": costume_info,
            "animeHemExtension": hem_info,
            "animeOrnamentRescue": ornament_info,
            "foregroundAlpha": alpha_stats,
            "backgroundEngine": background_engine,
            "backgroundModel": (
                f"{inpaint_model} + {upscaler} + 调和色调协调"
                if background_engine == "generative"
                else "LaMa（兼容模式）"
            ),
            "inpaintDevice": inpaint_device,
            "inpaintSize": [int(inpaint_size[0]), int(inpaint_size[1])],
            "inpaintModel": inpaint_model,
            "inpaintPrecision": inpaint_precision,
            "sdxlPeakVramMb": peak_vram_mb,
            "upscaler": upscaler,
            "backgroundPrompt": background_prompt,
            "backgroundPromptUser": background_prompt_user,
            "backgroundPromptSource": background_prompt_source,
            "backgroundNegativePrompt": background_negative,
            "sceneTags": scene_tags,
            "scene": scene_info,
            "animeRefine": refine_info,
            "maskSource": mask_source,
            "guide": guide_info,
            "harmonize": harmonize_info,
            "matteMs": timings["matteMs"],
            "guideMs": timings.get("guideMs", 0),
            "sdxlLoadMs": sdxl_load_ms,
            "sdxlGenMs": sdxl_gen_ms,
            "lamaMs": timings.get("lamaMs", 0),
            "featherPx": round(float(feather_px), 2),
            "featherSigma": round(float(feather_px), 2),
            "upscaleMs": timings.get("upscaleMs", 0),
            "harmonizeMs": timings.get("harmonizeMs", 0),
            "inpaintMs": timings["inpaintMs"],
            "totalMs": timings["totalMs"],
            "personCoverage": round(person_coverage, 5),
            "maskCoverage": round(mask_coverage, 5),
            "dilateRadius": dilate_radius,
            "foregroundRgbMaxDiff": fg_rgb_diff,
            "backgroundOutsideMaxDiff": outside_diff,
            "outsidePixelsUnchanged": int(outside.sum()),
            "warnings": warnings,
            "files": {
                "foreground": "foreground.png",
                "background": "background.png",
                "zip": "layers.zip",
                "alpha": "alpha.png",
            },
            "originalName": args.original_name or args.input.name,
            "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        result = {
            **meta,
            "id": out_dir.name,
            "directory": str(out_dir),
            "foreground": str(fg_path),
            "background": str(bg_path),
            "zip": str(zip_path),
            "alpha": str(alpha_path),
            "foregroundBytes": fg_path.stat().st_size,
            "backgroundBytes": bg_path.stat().st_size,
            "zipBytes": zip_path.stat().st_size,
        }
        progress("done", 1.0, "两层图片已生成")
        emit({"type": "result", "result": result})
        return 0
    except PipelineError as exc:
        log("PipelineError: " + str(exc))
        try:
            emit({"type": "error", "message": str(exc)})
        except Exception:
            pass
        return 1
    except Exception as exc:
        log("Unhandled error:\n" + traceback.format_exc())
        friendly = "处理过程中出现意外错误，请查看插件日志或重试。" + f"（{type(exc).__name__}: {exc}）"
        try:
            emit({"type": "error", "message": friendly})
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())

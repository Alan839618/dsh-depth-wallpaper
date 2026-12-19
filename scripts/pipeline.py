#!/usr/bin/env python3
"""景深壁纸 2.0 双层图片生成流水线。

输入：一张含人物（真人照片或二次元插画）的图片。
输出：
  - foreground.png  人物层（RGBA，只有人物与发丝/细线，背景透明）
  - background.png  场景层（RGB，完整背景；原人物区域由生成式模型重建）
  - layers.zip      两层 PNG 的压缩包（附说明）
  - alpha.png       matte 诊断用灰度图
  - meta.json       尺寸、耗时、模型、覆盖率、提示词等信息

2.0 背景流程：
  - 真人：BiRefNet HR Matting / Portrait 抠图；SDXL Inpainting 0.1 依据可见场景
    生成清晰、连续的背景结构与纹理；Real-ESRGAN x2 补足细节后按原图分辨率合成。
  - 二次元：isnet-anime（若已安装，否则回退 BiRefNet）+ 动漫风格 SDXL Inpainting。
  - 自动识别：anime_real_cls MobileNetV3 ONNX 判断真人 / 二次元，可用参数覆盖。
  - 兼容模式：无显卡或生成式模型不可用时，自动回退 1.0 的 LaMa 背景补全。

所有推理均在本机完成，不上传图片。
本脚本只通过 stdout 输出 JSON Lines 进度/结果，日志写到 stderr。
"""
from __future__ import annotations

import argparse
import gc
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
ISNET_MODEL = MODELS / "isnet_anime.onnx"
ANIME_CLS_MODEL = MODELS / "anime_real_mobilenet.onnx"
ANIME_CLS_META = MODELS / "anime_real_meta.json"
ESRGAN_MODEL = MODELS / "real_esrgan_x2_fp16.onnx"

# 供 pip 安装的 NVIDIA 运行库目录，ONNX Runtime（兼容模式与 Real-ESRGAN）使用。
_nv_root = RUNTIME / "venv" / "Lib" / "site-packages" / "nvidia"
if _nv_root.is_dir():
    for _bin in _nv_root.glob("*/bin"):
        try:
            os.add_dll_directory(str(_bin))
        except (AttributeError, OSError):
            pass
        os.environ["PATH"] = str(_bin) + os.pathsep + os.environ.get("PATH", "")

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
    return all(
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
            "unet/config.json",
            "unet/diffusion_pytorch_model.fp16.safetensors",
            "vae/config.json",
            "vae/diffusion_pytorch_model.fp16.safetensors",
        )
    )


def _torch_ready() -> bool:
    try:
        import torch  # noqa: F401
    except Exception:
        return False
    return True


def _cuda_ready() -> bool:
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
    # LaMa 既用于兼容模式，也为 2.0 生成式流程提供可靠的背景结构与色调锚点。
    if not _file_ok(MODELS / "biglama_dynamic.onnx", 50_000_000):
        raise PipelineError("背景结构补全模型 LaMa 缺失或不完整：请运行脚本 scripts/setup_runtime.ps1 重新下载模型。")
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
            if not _file_ok(MODELS / "biglama_dynamic.onnx", 50_000_000):
                raise PipelineError("背景补全模型不可用：" + reason + "；同时缺少 LaMa 兼容模型。请运行 scripts/setup_runtime.ps1。")
            log(f"generative engine unavailable, fallback to LaMa: {reason}")
            warnings.append("生成式场景重建暂不可用（" + reason + "），已回退到兼容模式；背景细节会少一些。")
    else:
        pass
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


def run_birefnet(im: Image.Image, quality: str, path: Path, label: str) -> tuple[Image.Image, str, float]:
    size = 1024 if quality == "fast" else 2048
    w, h = im.size
    progress("matte_load", 0.04, f"正在加载人物抠图模型：{label}")
    t0 = time.perf_counter()
    so = ort.SessionOptions()
    so.log_severity_level = 3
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


def build_prompts(subject: str, user_prompt: str) -> tuple[str, str, str]:
    translated = translate_prompt(user_prompt)
    if subject == "anime":
        base = (
            "a seamless, highly detailed anime illustration background continuation, empty scenery without people, "
            "detailed background art, clean line art, crisp edges, rich colors, matching the surrounding art style, high quality"
        )
        negative = (
            "1girl, 1boy, girl, boy, woman, man, person, people, character, face, hair, eyes, skin, clothes, solo, "
            "multiple girls, text, watermark, logo, signature, frame, split image, blurry, out of focus, smeared, lowres, "
            "photo, photorealistic, 3d render, realistic"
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
    return prompt[:500], negative, translated


# ---------------------------------------------------------------------------
# 生成式背景重建（SDXL Inpainting + Real-ESRGAN）
# ---------------------------------------------------------------------------
def pick_gen_size(w: int, h: int, max_pixels: float) -> tuple[int, int]:
    aspect = w / float(h)
    gw = int(round(math.sqrt(max_pixels * aspect) / 8.0)) * 8
    gw = int(np.clip(gw, 512, 1536))
    gh = int(round((gw / aspect) / 8.0)) * 8
    gh = int(np.clip(gh, 512, 1536))
    return gw, gh


def _load_sdxl():
    import torch
    from diffusers import StableDiffusionXLInpaintPipeline

    torch.backends.cuda.matmul.allow_tf32 = True
    try:
        torch.backends.cudnn.allow_tf32 = True
    except Exception:
        pass
    pipe = StableDiffusionXLInpaintPipeline.from_pretrained(
        str(SDXL_DIR),
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
        local_files_only=True,
    )
    pipe.enable_model_cpu_offload()
    try:
        pipe.enable_vae_tiling()
    except Exception:
        pass
    try:
        pipe.enable_vae_slicing()
    except Exception:
        pass
    try:
        pipe.set_progress_bar_config(disable=True)
    except Exception:
        pass
    return pipe


def run_sdxl_inpaint(
    im: Image.Image,
    mask: np.ndarray,
    subject: str,
    quality: str,
    user_prompt: str,
) -> tuple[Image.Image, dict, float, tuple[int, int]]:
    """用 SDXL Inpainting 依据未遮挡区域生成完整背景；返回 gen 分辨率图与信息。"""
    w, h = im.size
    max_pixels = 1_050_000 if quality == "high" else 800_000
    gw, gh = pick_gen_size(w, h, max_pixels)
    steps = 28 if quality == "high" else 16
    guidance = 7.5
    seed = 20261219
    prompt, negative, translated = build_prompts(subject, user_prompt)
    log(f"sdxl gen size={gw}x{gh} steps={steps} guidance={guidance} seed={seed} subject={subject}")
    log(f"sdxl prompt: {prompt}")
    log(f"sdxl negative: {negative}")

    progress("engine_load", 0.54, "正在加载场景细节重建模型：SDXL Inpainting（首次约 10–40 秒）…")
    t_load = time.perf_counter()
    pipe = _load_sdxl()
    load_ms = (time.perf_counter() - t_load) * 1000.0
    log(f"sdxl loaded in {load_ms:.0f}ms")

    im_gen = im.resize((gw, gh), Image.Resampling.LANCZOS)
    mask_small = np.asarray(
        Image.fromarray((mask.astype(np.uint8) * 255), "L").resize((gw, gh), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) > 96.0
    # 缩小后仍保证蒙版内部完全被覆盖，避免头发/衣角边缘像素漏进生成上下文。
    mask_small = ndimage.binary_dilation(mask_small, iterations=2)
    mask_gen_img = Image.fromarray((mask_small.astype(np.uint8) * 255), "L")

    state = {"last_emit": 0.0}

    def on_step_end(p, step, timestep, callback_kwargs):
        # 进度条从 0.56 平滑走到 0.86。
        now = time.perf_counter()
        if now - state["last_emit"] > 0.6 or step + 1 >= steps:
            state["last_emit"] = now
            progress(
                "inpaint",
                0.56 + 0.30 * (step + 1) / float(steps),
                f"正在依据可见背景生成清晰纹理：第 {step + 1}/{steps} 步…",
            )
        return callback_kwargs

    progress("inpaint", 0.56, "正在依据结构锚点生成清晰的海面、天空、建筑等细节…")
    t_gen = time.perf_counter()
    torch = __import__("torch")
    generator = torch.Generator(device="cuda").manual_seed(seed)
    try:
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            image=im_gen,
            mask_image=mask_gen_img,
            width=gw,
            height=gh,
            strength=0.99,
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
    log(f"sdxl generation done: {gen_ms:.0f}ms")
    info = {
        "prompt": prompt,
        "negative": negative,
        "userPrompt": translated,
        "steps": steps,
        "guidance": guidance,
        "seed": seed,
        "genSize": [gw, gh],
        "loadMs": round(load_ms),
        "genMs": round(gen_ms),
    }
    return painted_gen, info, load_ms + gen_ms, (gw, gh)


def blend_lowfreq_highfreq(lama_painted: Image.Image, sdxl_gen: Image.Image, gw: int, gh: int, quality: str) -> tuple[Image.Image, float]:
    """LaMa 负责色调/结构低频锚点，SDXL 负责高频纹理与清晰细节。

    直接使用 SDXL 结果常出现“补全区比周围暗/灰一个色阶”的人形色块；把 SDXL 的
    高频细节叠加到 LaMa 的低频结构上，可以同时得到与周围背景一致的曝光和清晰纹理。
    """
    lama_arr = np.asarray(lama_painted.resize((gw, gh), Image.Resampling.LANCZOS), dtype=np.float32)
    sdxl_arr = np.asarray(sdxl_gen.convert("RGB"), dtype=np.float32)
    if lama_arr.shape != sdxl_arr.shape:
        raise PipelineError("内部错误：背景结构图与细节图尺寸不一致。")
    sigma = max(4.0, min(gw, gh) * (0.008 if quality == "high" else 0.009))
    lama_low = ndimage.gaussian_filter(lama_arr, (sigma, sigma, 0), mode="nearest")
    sdxl_low = ndimage.gaussian_filter(sdxl_arr, (sigma, sigma, 0), mode="nearest")
    hybrid = np.clip(sdxl_arr + (lama_low - sdxl_low), 0.0, 255.0).round().astype(np.uint8)
    log(f"hybrid blend: size={gw}x{gh} sigma={sigma:.1f}")
    return Image.fromarray(hybrid, "RGB"), sigma


def _run_esrgan_cpu(painted: Image.Image, model_path: Path) -> tuple[Image.Image, float]:
    """Real-ESRGAN x2 ONNX（FaceFusion 导出，动态输入、RGB 0..1、NCHW）。"""
    t0 = time.perf_counter()
    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(model_path), sess_options=so, providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    arr = np.asarray(painted.convert("RGB"), dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    out = sess.run(None, {inp.name: np.ascontiguousarray(arr, dtype=np.float32)})[0]
    out = np.asarray(out, dtype=np.float32)[0].transpose(1, 2, 0)
    if float(out.max()) > 1.5:
        out = out / 255.0
    out = np.clip(out, 0.0, 1.0)
    img = Image.fromarray((out * 255.0).round().astype(np.uint8), "RGB")
    ms = (time.perf_counter() - t0) * 1000.0
    return img, ms


def upscale_painted(painted_gen: Image.Image, w: int, h: int, quality: str, subject: str, esrgan_available: bool) -> tuple[Image.Image, str, float]:
    """把生成背景放大到原图尺寸。高清档优先 Real-ESRGAN x2，失败回退 Lanczos + 轻锐化。"""
    t0 = time.perf_counter()
    painted = painted_gen
    upscaler = "lanczos"
    if quality == "high" and esrgan_available and ort is not None and _file_ok(ESRGAN_MODEL, 5_000_000):
        try:
            progress("detail", 0.90, "正在提升生成背景的细节与清晰度（Real-ESRGAN x2）…")
            enhanced, ms = _run_esrgan_cpu(painted_gen, ESRGAN_MODEL)
            log(f"esrgan done: {ms:.0f}ms {painted_gen.size} -> {enhanced.size}")
            painted = enhanced
            upscaler = "Real-ESRGAN x2"
        except Exception as exc:
            log(f"esrgan failed, fallback to lanczos: {exc}")
            painted = painted_gen
    if painted.size != (w, h):
        painted = painted.resize((w, h), Image.Resampling.LANCZOS)
    if upscaler == "lanczos":
        # 低分辨率生成后直接放大时做轻度锐化，避免看起来发糊；只在遮罩内参与合成。
        painted = painted.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
    else:
        # ESRGAN 后做极轻的收尾，避免锐化过头产生白边。
        painted = painted.filter(ImageFilter.UnsharpMask(radius=0.8, percent=18, threshold=2))
    ms = (time.perf_counter() - t0) * 1000.0
    return painted, upscaler, ms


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
def composite_scene(orig: Image.Image, painted: Image.Image, mask: np.ndarray, feather_sigma: float = 1.35) -> Image.Image:
    """仅替换遮罩内部；遮罩外的每个像素都保持原图字节不变。

    feather_sigma 控制遮罩内侧的羽化宽度。生成式重建的背景在遮罩边缘与原始背景
    有极轻微色差，适当加宽羽化（约卷积半径的 1/4）可消除“人形轮廓”接缝；宽羽化
    仍远小于遮罩外扩半径，不会把人物边缘重新带回来。
    """
    m = mask.astype(np.float32)
    soft = ndimage.gaussian_filter(m, sigma=max(0.5, float(feather_sigma)), mode="nearest")
    soft = np.clip(soft * 1.18, 0.0, 1.0)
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
            "小米景深壁纸 · 两层图片（景深壁纸 2.0）",
            "========================================",
            f"分辨率：{width} × {height}（两张图必须同尺寸）",
            f"生成档位：{'高清（BiRefNet HR 2048 + SDXL 2.0）' if quality == 'high' else '快速（BiRefNet Portrait 1024 + SDXL 2.0）'}",
            f"人物类型：{'二次元插画' if subject == 'anime' else '真人照片'}",
            f"背景重建：{'LaMa 结构 + SDXL Inpainting 纹理 + Real-ESRGAN x2' if engine == 'generative' else ('LaMa 大遮挡保守补全' if engine == 'conservative' else 'LaMa 兼容模式')}",
            f"背景提示词：{prompt or '（自动依据周围画面）'}",
            "",
            "foreground.png —— 人物层：RGBA PNG，只有人物，背景透明。",
            "background.png —— 场景层：RGB PNG，完整背景，原人物位置已由 AI 重建。",
            "",
            "使用提示：",
            "1. 在小米手机相册 / 主题壁纸里使用「景深效果」或支持双层壁纸的工具时，",
            "   把 foreground.png 作为前景/人物层，background.png 作为背景/场景层。",
            "2. 两张图保持原始尺寸，不要单独缩放、裁剪或二次压缩，否则可能对不齐。",
            "3. 景深效果依赖系统版本与具体入口，不同 HyperOS / MIUI 版本的入口名称可能不同。",
            "4. 本插件在本机离线计算；原始图片不会离开这台电脑。",
            "5. 被人物挡住的背景由 SDXL 生成式重建，是合理推断而非真实找回；",
            "   人物占画面比例越大，越需要检查场景层是否符合预期，可在界面里填写背景描述重试。",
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
        if matte_kind == "isnet":
            alpha_img, matte_device, matte_cost = run_isnet_anime(im, matte_path)
        else:
            alpha_img, matte_device, matte_cost = run_birefnet(im, args.quality, matte_path, matte_label)
        anime_support_dropped = 0
        if subject_resolved == "anime" and matte_kind == "birefnet" and _file_ok(ISNET_MODEL, 50_000_000):
            # 高清档保留 BiRefNet HR 的发丝细节，再用 ISNet 的二次元主体域去掉背景花丛等误识别。
            progress("matte_refine", 0.26, "正在用二次元分割模型清理主体之外的误识别区域…")
            support_img, _, _ = run_isnet_anime(im, ISNET_MODEL, quiet=True)
            filtered, _kept, anime_support_dropped = filter_alpha_by_support(alpha_img, support_img)
            alpha_img = filtered
            if anime_support_dropped:
                matte_label = matte_label + " + ISNet 主体过滤"
        timings["matteMs"] = round(matte_cost)
        progress("matte_done", 0.32, "人物蒙版已生成，正在准备背景重建遮罩…")

        # 3) 背景重建遮罩：比 1.0 略收紧（SDXL 对边界上下文更稳），仍留光晕防残影。
        fraction = 0.025 if args.quality == "high" else 0.035
        alpha, mask, dilate_radius = build_inpaint_mask(alpha_img, fraction, 10)
        person_coverage = float((alpha > 0.5).mean())
        mask_coverage = float(mask.mean())
        log(f"mask: coverage={mask_coverage:.4f} radius={dilate_radius} person={person_coverage:.4f}")
        if mask_coverage > 0.72:
            warnings.append("人物及边缘区域占画面比例较大，补全的背景会更依赖模型推断；建议检查场景层的自然度，必要时换构图或填写背景描述。")

        # 4) 背景生成
        background_engine = "generative" if use_generative else "classic"
        background_prompt = ""
        background_negative = ""
        upscaler = "none"
        inpaint_model = "LaMa"
        inpaint_device = "CPU"
        inpaint_size = (0, 0)
        sdxl_load_ms = 0
        sdxl_gen_ms = 0
        lama_painted = None
        lama_cost = 0
        lama_device = "CPU"
        lama_size = (0, 0)
        hybrid_sigma = 0.0
        feather_sigma = 1.35

        if use_generative:
            try:
                # 4a) LaMa：先补出与周围色调一致的低频结构与色块（例如海平线、天空/海面/沙滩的明暗带）。
                lama_painted, lama_device, lama_cost, lama_size = run_lama(
                    im,
                    mask,
                    1365 if args.quality == "high" else 1024,
                    2_000_000 if args.quality == "high" else 1_300_000,
                    MODELS / "biglama_dynamic.onnx",
                    progress_start=0.33,
                    progress_span=0.19,
                )
                timings["lamaMs"] = round(lama_cost)

                # 4b) 大遮挡保守模式：没有背景描述时跳过 SDXL，避免大洞生成“空中楼阁”式伪影。
                if mask_coverage > 0.48 and not translate_prompt(args.prompt):
                    painted = lama_painted
                    inpaint_device = lama_device
                    inpaint_size = lama_size
                    inpaint_model = "LaMa（大遮挡保守模式）"
                    background_engine = "conservative"
                    upscaler = "lanczos"
                    feather_sigma = float(np.clip(dilate_radius * 0.10, 1.35, 8.0))
                    timings["inpaintMs"] = round(lama_cost)
                    warnings.append(
                        f"人物及边缘区域占画面约 {mask_coverage * 100:.0f}%，大遮挡下直接生成纹理容易产生伪影；"
                        "本次已使用保守的 LaMa 结构补全（背景较平滑）。可在「背景描述」填写具体场景（例如：蓝天、白云、海平线）后重试 2.0 细节重建。"
                    )
                    log("large mask conservative mode: skip SDXL, keep LaMa structure")
                else:
                    # 4c) SDXL：在 LaMa 结构提示下生成清晰的高频纹理与细节，再用频率分离融合。
                    progress("inpaint", 0.52, "背景结构已补全，正在生成清晰纹理与细节（SDXL Inpainting）…")
                    painted_gen, sdxl_info, gen_cost, gen_size = run_sdxl_inpaint(
                        im, mask, subject_resolved, args.quality, args.prompt
                    )
                    background_prompt = sdxl_info["prompt"]
                    background_negative = sdxl_info["negative"]
                    sdxl_load_ms = sdxl_info["loadMs"]
                    sdxl_gen_ms = sdxl_info["genMs"]
                    inpaint_model = "SDXL Inpainting 0.1"
                    inpaint_device = "CUDA"
                    inpaint_size = gen_size
                    progress("blend", 0.88, "正在融合结构补全与生成纹理，保持周围色调并消除接缝…")
                    hybrid_gen, hybrid_sigma = blend_lowfreq_highfreq(
                        lama_painted, painted_gen, gen_size[0], gen_size[1], args.quality
                    )
                    progress("detail", 0.90, "正在把生成背景提升到原图分辨率并匹配清晰度…")
                    painted, upscaler, upscale_cost = upscale_painted(
                        hybrid_gen, w, h, args.quality, subject_resolved, _file_ok(ESRGAN_MODEL, 5_000_000)
                    )
                    timings["upscaleMs"] = round(upscale_cost)
                    timings["inpaintMs"] = round(lama_cost + gen_cost + upscale_cost)
                    log(
                        f"background generated: engine=hybrid(LaMa+SDXL) gen={gen_size} sigma={hybrid_sigma:.1f} "
                        f"upscaler={upscaler} total={timings['inpaintMs']}ms"
                    )
            except Exception as exc:
                if args.engine != "auto":
                    raise
                log("generative background failed, falling back to LaMa:\n" + traceback.format_exc())
                warnings.append("生成式背景重建失败，已自动回退到兼容模式；背景细节会少一些。")
                use_generative = False
                background_engine = "classic"

        if not use_generative:
            if lama_painted is not None:
                # LaMa 结构补全已经成功，SDXL 细节阶段失败：直接保留 LaMa 结果，不重复等待。
                painted = lama_painted
                inpaint_device = lama_device
                inpaint_size = lama_size
                inpaint_cost = lama_cost
            else:
                painted, inpaint_device, inpaint_cost, inpaint_size = run_lama(
                    im,
                    mask,
                    2048 if args.quality == "high" else 1536,
                    3_300_000 if args.quality == "high" else 2_000_000,
                    MODELS / "biglama_dynamic.onnx",
                    progress_start=0.56,
                    progress_span=0.18,
                )
            timings["inpaintMs"] = round(inpaint_cost)
            background_engine = "classic"
            inpaint_model = "LaMa"
            upscaler = "lanczos"
            feather_sigma = 1.35
            background_prompt = ""
            background_negative = ""

        # 5) 合成、导出
        if background_engine == "generative":
            feather_sigma = float(np.clip(dilate_radius * 0.25, 1.35, 20.0))
        progress("compose", 0.93, "正在合成场景层并保留遮罩外的原始背景细节…")
        background = composite_scene(im, painted, mask, feather_sigma=feather_sigma)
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

        # 6) 输出校验：尺寸、模式、人物 RGB 零改动、遮罩外背景零改动。
        fg_check = Image.open(fg_path)
        bg_check = Image.open(bg_path)
        if fg_check.size != (w, h) or bg_check.size != (w, h):
            raise PipelineError("内部错误：输出层尺寸与原图不一致。")
        alpha_check = np.asarray(fg_check.getchannel("A"), dtype=np.uint8)
        if not (alpha_check.min() == 0 and alpha_check.max() >= 250):
            raise PipelineError("内部错误：人物层没有生成有效透明通道。")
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
            "version": "2.0.0",
            "width": w,
            "height": h,
            "quality": args.quality,
            "subjectRequested": args.subject,
            "subject": subject_resolved,
            "subjectInfo": subject_info,
            "matteModel": matte_label,
            "matteDevice": matte_device,
            "backgroundEngine": background_engine,
            "backgroundModel": (
                "LaMa + SDXL Inpainting 0.1"
                if background_engine == "generative"
                else ("LaMa（大遮挡保守模式）" if background_engine == "conservative" else "LaMa（兼容模式）")
            ),
            "inpaintDevice": inpaint_device,
            "inpaintSize": [int(inpaint_size[0]), int(inpaint_size[1])],
            "inpaintModel": inpaint_model,
            "upscaler": upscaler,
            "backgroundPrompt": background_prompt,
            "backgroundPromptUser": translate_prompt(args.prompt),
            "backgroundNegativePrompt": background_negative,
            "matteMs": timings["matteMs"],
            "sdxlLoadMs": sdxl_load_ms,
            "sdxlGenMs": sdxl_gen_ms,
            "lamaMs": timings.get("lamaMs", 0),
            "hybridSigma": round(float(hybrid_sigma), 2),
            "featherSigma": round(float(feather_sigma), 2),
            "upscaleMs": timings.get("upscaleMs", 0),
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

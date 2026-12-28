# 验证记录 · 景深壁纸 2.5.0

本文件记录 2.5.0、2.4.2、2.4.1、2.4、2.3、2.2 与 2.1 在开发机上的实测结果，便于复现与判断适用边界。数据来自单次或少量运行，耗时随硬件 / 负载变化，不是跨设备的性能基准。2.5.0 的资源优化数据是“同机同图同种子”的 2.4.2 / 2.5.0 两轮对照；2.4.2 及更早章节保留原记录。

## 2.5.0 实测：运行内存与磁盘优化（不新增功能 / 模型）

### 目标与约束

2026-12-28 用户要求“今天不用创新，只做两件事”：① 优化算法，尽可能减少运行内存；② 在保留已有功能的前提下尽可能减小存储占用；完成后更新仓库。2.5.0 因此是纯资源优化版本：

- 不新增功能、不新增 / 不更换模型、不改抠图 / 背景算法与提示词；
- 以用户 1280×2560 二次元样图（`quality=high`、`subject=anime`、无背景描述）为基准，要求 `foreground.png` / `background.png` 与 2.4.2 **逐字节一致**；快速档真人样图也要求输出逐字节一致；
- 存储只做**安全清理 + 无损 NTFS 透明压缩**，不对权重 / 输出做额外有损量化或降分辨率；保留全部模型与 2.4.1 / 2.4.2 后处理。

### A. BiRefNet HR 2048 的 ONNX Runtime 会话参数 A/B

工具：`_depth-wallpaper-research/v243/ort_bench.py`。每个配置在独立进程中运行一次，输入为用户样图缩放到的 2048×2048，预处理 / 推理 / 8-bit alpha 转换与 `run_birefnet` 一致；用 `psutil` 记录进程生命周期 `peak_wset` / `peak_pagefile`，并比较 alpha 字节与 float32 输出 SHA-256（`alphaU8Sha` / `alphaFloatSha`）。

| 配置 | 峰值 RSS | 峰值提交 | 推理耗时 | alpha 字节 | 结论 |
| --- | ---: | ---: | ---: | --- | --- |
| 默认（arena + pattern + mem reuse，顺序） | 11,854.8 MB | 24,185.3 MB | 106.5 s | 基准 `f5e14d8e…` | 2.4.2 行为 |
| 仅关闭 arena | 11,358.7 MB | 13,657.6 MB | 77.2 s | 相同 | 提交大降、略快；RSS 只降 0.5 GB |
| 关闭 arena + pattern | 9,351.9 MB | 13,660.1 MB | 75.1 s | 相同 | RSS 再降 2 GB；仍保留 mem reuse |
| 关闭 arena + pattern + mem reuse（顺序） | 8,636.4 MB | 9,371.4 MB | 76.8 s | 相同 | 更快、提交最低档 |
| **关闭 arena + pattern + mem reuse + `ORT_PARALLEL`** | **8,303.2 MB** | **9,373.7 MB** | **95.0 s** | **相同** | **采用**：RSS 最低、提交低、略慢于顺序但快于默认 |
| 并行 + 8 线程 | 8,636.5 MB | 9,371.5 MB | 96.1 s | 相同 | 更慢、RSS 更高；不用 |
| 并行 + 31 线程 | 8,644.2 MB | 9,379.8 MB | 102.5 s | **不同** | 线程数改变浮点归约顺序；不用 |
| 并行 + `disable_prepacking=1` | 8,637.9 MB | 9,373.4 MB | 94.8 s | **不同** | 数据布局 / 舍入变化；不用 |
| `ExecutionOrder.MEMORY_EFFICIENT` | — | — | — | — | ORT 1.23.2 非 training build 不支持，初始化报错；不采用 |

- 最终配置：`enable_cpu_mem_arena=False`、`enable_mem_pattern=False`、`enable_mem_reuse=False`、`execution_mode=ORT_PARALLEL`，线程数保持默认。
- 采用配置的 8-bit alpha 与 float32 输出哈希均与默认一致：`alphaU8Sha=f5e14d8edb563f36d7e9`、`alphaFloatSha=8877816ae55abb8c648d`。
- 快速档 BiRefNet Portrait 1024 也启用同一套配置：快速真人 E2E 的 matte 阶段峰值 RSS 7,811.8 → 5,322.1 MB，输出哈希不变。
- 补充：快速档 / 其他阶段仍使用默认 ORT 配置（ISNet / WD Tagger / 分类器 / LaMa），未改变这些小模型的行为。

### B. Real-ESRGAN ×2 的 CUDA provider A/B

工具：`_depth-wallpaper-research/v243/esrgan_bench.py`，输入 896×1792 → 输出 1792×3584；独立进程；CUDA provider 与默认一致地复用 torch/lib 的 CUDA / cuDNN。

| provider 选项 | 峰值 RSS | 峰值提交 | 推理耗时 | 8-bit 像素 SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 默认（无 provider_options） | 2,976.0 MB | 10,997.5 MB | 48.5 s | `5cec283b408d498eb8bc` |
| **`arena_extend_strategy=kSameAsRequested` + `cudnn_conv_algo_search=HEURISTIC` + `cudnn_conv_use_max_workspace=0`（采用）** | **1,769.6 MB** | **8,060.3 MB** | **44.7 s** | **`5cec283b408d498eb8bc`（相同）** |

- 采用后上采样像素逐字节一致；峰值 RSS −40.6%、提交 −26.7%、速度略快。
- 该选项与 `_create_lama_session` 已有的 CUDA 配置一致；CPU 回退路径仍保留。

### C. 延迟 import torch / preload CUDA 运行库

- 2.4.2 的 `pipeline.py` 在模块 import 时无条件 `ort.preload_dlls(directory=torch/lib)`，随后 `generative_ready()` → `_torch_ready()` 会 `import torch` 并调用 `torch.cuda.is_available()`；即使只跑 CPU 抠图，也已把 torch_cuda / cuDNN / cuBLAS / cuSPARSE 等全部加载进进程。实测在 numpy+scipy+PIL 已 import 的进程中，`preload_dlls` 增加约 527 MB 私有提交 / 178 MB RSS，`import torch` 再增加约 222 MB 私有提交 / 188 MB RSS。
- 2.5.0：移除 import 期 `preload_dlls`；`_torch_ready()` 改为 `importlib.util.find_spec("torch")`；`_cuda_ready()` 在 Windows 上用 `nvcuda.dll` 的 `cuInit` + `cuDeviceGetCount`（不创建 CUDA context、不导入 torch），失败回退原检测；仅当 `run_lama` / `_run_esrgan` 真正需要 ONNX CUDA 时才 `_preload_ort_cuda_runtime()`（torch 已导入时直接复用其 CUDA/cuDNN）。
- 结果：纯 CPU 抠图阶段 `torch not in sys.modules`；`generative_ready()` 仍正确返回；SDXL 加载时再 import torch；ESRGAN / LaMa 的 CUDA 路径均正常（快速档真人 E2E 的 `esrgan done ... device=CUDA`、classic LaMa 的 `lama session ready: CUDA`）。
- 该优化同时让 `-CpuOnly` 兼容模式不再加载无用 CUDA DLL；对 GPU 完整模式的 E2E 峰值主要在 matte / ESRGAN 阶段，收益体现在抠图阶段常驻内存和启动时间。

### D. 完整 E2E 对照（同机、同图、同种子）

用户 1280×2560 样图，`quality=high`、`subject=anime`、无背景描述；两轮输出保存于 `_depth-wallpaper-research/v243/baseline_high/` 与 `_depth-wallpaper-research/v243/e2e_final/`（2.5.0 版本）；对照数据同时有 `e2e_high_opt1/`（优化后、尚未升版本号的中间运行，输出与 final 相同）。内存用 `v243/profile_pipeline.py` 对实际 worker（launcher 子进程）按 0.2 s 采样，取进程生命周期 `peak_wset` / `peak_pagefile`。

| 指标 | 2.4.2（本轮重跑） | 2.5.0（`e2e_final`） | 变化 |
| --- | ---: | ---: | ---: |
| `foreground.png` SHA-256 | `e31cfa89cd7e2229730717dd14aa2da099926ec5c32cdb4d89c62fa9f8264df1` | 相同 | 逐字节一致 |
| `background.png` SHA-256 | `74445135eca5ac322c3b9c74c6170e775c7b682dc34eaf04f754daea3e6d9bfd` | 相同 | 逐字节一致 |
| worker 峰值工作集 | 12,069.9 MB | 8,923.9 MB | −26.1% |
| worker 峰值提交 | 43,021.9 MB | 15,586.7 MB | −63.8% |
| worker 峰值工作集阶段 | matte / matte_refine | matte_refine | — |
| worker 峰值提交阶段 | matte | detail | — |
| `totalMs` | 854,277 ms（14:14） | 637,854 ms（10:38） | −25.3% |
| wall（profile elapsed） | 859.7 s（14:20） | 640.4 s（10:40） | −25.5% |
| `matteMs` | 672,083 ms | 498,278 ms | −25.9% |
| `sdxlLoadMs` / `sdxlGenMs` | 33,015 / 80,272 ms | 17,467 / 72,728 ms | — |
| `upscaleMs` / `harmonizeMs` | 50,227 / 4,145 ms | 40,922 / 3,355 ms | — |
| `sdxlPeakVramMb` | 3,193 MB | 3,193 MB | 相同 |
| `personCoverage` / `maskCoverage` | 0.48092 / 0.62946 | 相同 | 相同 |
| `foregroundAlpha` | 51.4 / 0.9 / 47.7 | 相同 | 相同 |
| `foregroundRgbMaxDiff` / `backgroundOutsideMaxDiff` | 0 / 0 | 0 / 0 | 相同 |
| `outsidePixelsUnchanged` | 1,214,189 | 1,214,189 | 相同 |

- 2.5.0 阶段峰值（`e2e_final`）：`matte` 8,653.6 MB WS / 10,208.6 MB 提交；`matte_refine` 8,599.8 MB / 10,388.1 MB；`scene`（WD Tagger）745.8 MB / 2,293.0 MB；`inpaint`（SDXL 加载 + 生成）6,011.9 MB / 12,432.4 MB；`detail`（ESRGAN）7,218.5 MB / 15,587.2 MB；`harmonize` / `compose` / `save` 约 6.4 GB WS / 9.6–9.7 GB 提交（SDXL 释放后的 PyTorch / CUDA 残留仍常驻，直到进程退出）。
- 2.4.2 基线中系统物理内存曾接近 15.8/15.8 GB、系统页面文件历史峰值 34,662 MB；2.5.0 的 1 秒系统采样：物理已用峰值 14,301.7 MB（可用最低 1,874.9 MB）、系统提交峰值 24,592.0 MB、页面文件使用峰值 4,322.1 MB。
- **快速档真人 E2E**（2048×1365，`subject=real`、`quality=fast`，`smoke_real_fast_final`，清理 + 压缩后的运行时）：峰值 5,726.9 MB WS / 14,853.8 MB 提交（峰值阶段 inpaint / detail），总耗时 147.0 s；`foreground.png` / `background.png` 与清理前的 `smoke_real_fast/` **SHA-256 相同**（`CB0E97DD…` / `E5A47585…`）；`zipBytes` 仅因说明文件时间戳不同相差 1 字节。该组没有同条件的纯 2.4.2 原始基线，不作前后百分比。
- **classic 路径**（2048×1365 真人、`engine=classic`、`--alpha-file`）：LaMa CUDA session 正常，`lamaMs=53,906`，`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`；验证延迟 preload 在未 import torch 时仍能走 CUDA。

### E. 存储优化实测

基线（2026-12-28 前）：`runtime/venv` 5.31 GiB（5,701,515,252 B）+ `runtime/models` 5.62 GiB（6,031,431,555 B）= **10.93 GiB（11,732,946,807 B）**。

2.5.0 执行 `scripts/setup_runtime.ps1 -MaintenanceOnly` 后：

| 项目 | 清理前 | 清理 + 压缩后 | 说明 |
| --- | ---: | ---: | --- |
| venv 逻辑大小 | 5.31 GiB | 4.92 GiB | 清理约 0.39 GiB（含 pycache、测试、无引用 DLL、torch/bin 等） |
| models 逻辑大小 | 5.62 GiB | 5.62 GiB | 不删 / 不压缩任何权重；只删模型示例 / Hub 元数据约 1.6 MB |
| 逻辑合计 | 10.93 GiB | 10.54 GiB | −0.39 GiB |
| venv 实际占用（NTFS） | 5.31 GiB | **3.48 GiB** | 最终测量压缩 7,132 个文件（DLL/EXE/PYD），约 −1.44 GiB |
| models 实际占用（NTFS） | 5.62 GiB | 5.62 GiB | 未压缩 |
| **实际合计（NTFS）** | **10.93 GiB** | **9.09 GiB** | **−1.84 GiB（−16.8%）** |

- 清理明细：`__pycache__` 约 53 MB；scipy / sympy / networkx / mpmath / regex / fsspec / colorama 测试目录约 27 MB；`torch/bin`（7.75 MB）、`torch/share`、`numpy/_core/include`；onnxruntime 的 `transformers` / `tools` / `quantization` / `backend` / `datasets` 与 TensorRT provider；`sentencepiece`；`torch/lib` 的 4 个无引用 DLL（`cusolverMg64_11.dll` 144.6 MB、`curand64_10.dll` 68.6 MB、`nvrtc64_120_0.alt.dll` 82.7 MB、`cufftw64_11.dll` 0.2 MB）；模型示例 / README / `.gitattributes` / `_manifest.json` / `configuration.json` 约 1.6 MB。
- 关键修正：**numpy 必须整体保留**——`numpy.testing` 会 import `numpy._core.tests._natype`；2.5.0 初版误把 `numpy` 放进测试目录清理列表，导致 `scipy.ndimage` / `transformers` 导入失败。已恢复 numpy 2.2.6 测试文件，并从清理列表移除整个 numpy；重跑 `-MaintenanceOnly` 确认 `numpy/_core/tests/_natype.py` 保留、`from scipy import ndimage` 正常、快速档 E2E 通过。`torch/testing` 与 `numpy/testing` 一直保留；`nvrtc64_120_0.dll` 三件套（约 89 MB）保留，避免失去 cuDNN / cuBLAS JIT 能力。
- NTFS 压缩由 `compact /c /exe /s:runtime\venv` 完成；只对只读的 `.dll` / `.exe` / `.pyd` 生效；模型权重不压缩（避免影响加载速度）。`-NoCompress` 可关闭；`-MaintenanceOnly` 只做清理 / 压缩、不联网。
- 其他存储修复：`download_parallel.py` 失败清理 `.part`；`quantize_sdxl.py` 失败清理 `unet-int8.tmp`；`fetch_sdxl.py` 首次安装跳过示例 / Hub 元数据；`-ForceModelDownload` 在已有 int8 UNet 时不再重拉 4.9 GB fp16 副本；setup 加 UTF-8 BOM（Windows PowerShell 5.1 可直接 `-File`），pip 加 `--no-compile`。
- 清理后检查：`*.part` / `*.tmp` 无残留；正常插件运行（`PYTHONDONTWRITEBYTECODE=1`）不重建 `__pycache__`；直接手工跑测试时 venv Python 会因 `distutils-precedence.pth` 重建 `_distutils_hack/__pycache__`（8 KB），最终发布前已再次清理。

### F. 测试与界面回归（2.5.0 最终代码）

- `_depth-wallpaper-research/v242/test_anime_enhancements.py`：**68 项通过**；`v241/test_costume_rescue.py`：**24 项通过**；`v250/test_alpha_contract.py`（v242 的 2.5.0 版本，指向 `v250/e2e_final`）：**58 项通过**——RGBA / alpha 0..255、透明占比 51.4 / 0.9 / 47.7、单文件与 ZIP 内 `foreground.png` 字节一致、透明合成无白蒙层、2.4.1 实心像素零损失、RGB / 遮罩外最大差 0、`meta.version=2.5.0`、ZIP 2.5.0 文案与三个增强字段齐备。
- 缓存逐字节回放（costume / hem / ornament、PNG re-encode）**PASS**；2.4.2 的 68 / 24 项断言不依赖版本号，保持不变。
- `node --check index.js client.js`、`py_compile`、JSON 解析（package / locale）、locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）、UI probe **64 项**、历史管理 API **47 项**（详见 v23 测试脚本）通过；更新后的资源 / 时间文案通过 smoke / probe（probe 中写死的 56.6 / 42.1 等固定 fixture 不随版本变化）。
- 清理 / 压缩后的运行时：`torch 2.7.1+cu128`（CUDA True、cuDNN 90701）、`onnxruntime-gpu 1.23.2`、`diffusers / transformers / accelerate / optimum.quanto` import 正常；`pip check` 无 broken requirements；CUDA conv / matmul 通过；`pipeline.py --help` exit 0；快速档真人 E2E 与 classic LaMa 路径通过。
- 重载本地插件后：`cordis_inspect` Host `Tool.listTools` 的 `depth_wallpaper` 描述含 **2.5.0** 与内存 / 存储数字；`Slots.listSubTree` 中 `conversation.composer.dock/depth-wallpaper-entry` 与 `shell.overlay/depth-wallpaper-dialog` 均 active。另：本机 DSH 已升到 0.4.0-rc.1，2.4.2 原 `engines.dsh=^0.3.0-rc.4` 会被 bundle 判定 `incompatible-version`、导致 rows 为空且工具不加载；2.5.0 已改为 `^0.3.0-rc.4 || ^0.4.0-rc.1`，重载后确认恢复。
- 未做界面截图级验收；以上 UI 测试为 Node 状态流 / 代码检查，不替代真实点击验收。

### G. 限制与未采用

- 仍受 16 GB 内存 / 8 GB 显存限制：2.5.0 峰值 8.72 GB WS / 15.22 GB 提交已明显下降，但高清 2048 CPU 推理 + SDXL + ESRGAN 同进程运行仍不适合同时开其他重负载程序；一次只跑一个任务。
- 高清二次元仍约 10–12 分钟（本轮 10 分 38 秒）；快速档约 2.5–4 分钟；大图（4096×2932）ESRGAN 整卡显存仍可能接近 8 GB（未在本轮重测大图，历史数据见前文 2.4 节）。
- NTFS 压缩只在 NTFS 卷、文件未被占用时生效；压缩文件带只读属性，升级运行库前需 `compact /u /s:runtime\venv` 或 `-NoCompress` 重装。非 NTFS 卷会跳过压缩，逻辑大小仍约 10.54 GiB。
- 没有删除 NVRTC 三件套、没有对模型 / 输出做有损量化、没有引入新模型或第三方依赖；`runtime/` 与示例输出仍不入库。

### 2.5.0 复现命令

```powershell
$PY = "D:\deepseek harness\dsh-depth-wallpaper\runtime\venv\Scripts\python.exe"
$R  = "D:\deepseek harness\_depth-wallpaper-research"
$env:PYTHONDONTWRITEBYTECODE = "1"
# 内存 A/B（独立进程）
& $PY -B "$R\v243\ort_bench.py" --label default --save
& $PY -B "$R\v243\ort_bench.py" --label arena_off --no-arena
& $PY -B "$R\v243\ort_bench.py" --label arena_off_pattern_off --no-arena --no-pattern
& $PY -B "$R\v243\ort_bench.py" --label parallel_no_reuse --no-arena --parallel --no-mem-reuse
& $PY -B "$R\v243\esrgan_bench.py" --label default2
& $PY -B "$R\v243\esrgan_bench.py" --label tuned --tuned
# 完整高清 / 快速 E2E（输出到 v243\e2e_final / v243\smoke_real_fast_final）
& $PY -B "$R\v243\profile_pipeline.py" --label e2e_final --input '<用户样图>' --output-dir "$R\v243\e2e_final" --quality high --subject anime
# 清理 / 压缩（仅现有运行时；本地插件目录）
powershell -NoProfile -ExecutionPolicy Bypass -File 'D:\deepseek harness\dsh-depth-wallpaper\scripts\setup_runtime.ps1' -MaintenanceOnly
# 实际磁盘占用
& $PY -B "$R\v243\measure_runtime.py" 'D:\deepseek harness\dsh-depth-wallpaper\runtime'
# 回归
& $PY -B "$R\v242\test_anime_enhancements.py"
& $PY -B "$R\v241\test_costume_rescue.py"
& $PY -B "$R\v250\test_alpha_contract.py"
```


## 2.4.2 实测：二次元衣摆 / 流苏 / 发丝增强

### 目标与 2.4.1 的漏抠定位

2026-12-25 用户要求做 2.4.2 小更新：加强对二次元人物的识别，重点增强服饰、衣角、装饰品、头发的抠出。复核用户 1280×2560 样图的 2.4.1 最终 alpha（覆盖率 39.74%）后，确认三类实际漏抠：

1. **衣角 / 裙摆**：左下与脚边大片深青色长裙拖尾、铺地衣摆完全漏掉；右下裙摆 / 白纱下缘仍有缺口（2.4.1 的浅色补全依赖 ISNet，深色衣料不满足浅色 / 低饱和粗筛）。
2. **装饰品**：右下白流苏 + 两颗珠子漏掉；ISNet 对该流苏响应接近 0（整块被判成背景），所以依赖 `ISNet>0.45` 的 2.4.1 补全补不到。
3. **头发**：2.4.1 的 hair crop 固定贴着主体 bbox 最右边取 0.61×短边（上限 1024）；对用户样图旧框为 `(499,382,1280,1163)`，对 4096×2932 宽样图会偏到 `(3072,0,4096,1024)`，漏掉另一侧头发 / 发饰。**只改成居中框也不对**：2.4.2 首轮 E2E（只看居中框）refine 覆盖率从 33.22% 降到 32.61%，右侧头发区域（x 1100–1280, y 340–1650）少了 18,005px。改成**保留旧框 + 新增居中框取并集**后右侧损失归零，但新居中框又会在左肩旁带入 4,375px 背景（x 254–372, y 797–1195，褐色枝干 / 沙发边；见 `centered_crop_added_overlay.jpg`）。最终再加横向保护带：居中框只在头发冠部 15% bbox ±0.15×短边（用户样图为 x 373–1167）内贡献，旧框不受限制。

研究评估了一个动漫特化 ToonOut ONNX 模型（BiRefNet 微调，MIT，470MB）：在用户复杂插图上 raw square 覆盖率 84.65%、letterbox 98.88%，局部裁剪也几乎全白，会严重吞背景，**未纳入 2.4.2**；不新增模型、不改安装脚本 / 随附模型清单。

### 实现（仅二次元高清档，只加不擦）

- **双发丝裁框**：`_plan_anime_hair_crop_legacy` 保持 2.4.1 的右对齐框（0.61×短边、上限 1024）；`_plan_anime_hair_crop` 新增顶部 22% 区域中位 x 居中的框（0.66×短边、上限 1536）；`_plan_anime_hair_center_guard_x` 给居中框一个顶部 15% 区域 bbox ±0.15×短边 的横向保护带（用户 `hairCenterGuardX=[373,1167]`，24px 羽化）。两框与 sleeve、letterbox 一起跑 BiRefNet HR，取并集；居中框贡献再乘保护带。用户样图旧框 `(499,382,1280,1163)`、新框 `(318,376,1163,1221)`；宽图 B 旧框 `(3072,0,4096,1024)`、新框 `(1422,0,2958,1536)`。两 helper 的裁框边长都会 `min(s1,w,h)`，避免短边 512–639 时越界。
- **`extend_anime_hem()`（衣摆 / 拖尾）**：从主体高度 50% 以下、饱和度 ≥0.25 的已抠 pixels 统计 hue（18 个 20° bin，取计数最多的前 2 个色相，门槛 `max(fg_count*0.004, peak*0.15)`，色相按 0°/360° 环形距离匹配 ±20°）；只吸纳主色、Sat≥0.30、Luma 0.04–0.90、非 base 的 8 连通块；要求面积 `max(1000, 0.00035×W×H)`（1280×2560 实际 1,147px）~ 7% 画面、与 base 2px 相接、质心 y ≥ 主体 bbox 的 78%、块内中位 Sat≥0.30 / Luma 0.08–0.82；预检新增 >10% 或补洞后 >10% 放弃；填 ≤3000px 小孔，1px 高斯后与原 alpha 取 max。`--no-hem-extension` 关闭。
- **`rescue_anime_ornaments()`（下摆流苏 / 珠串 / 细长挂饰）**：取 Luma≥0.62、Sat≤0.20、非 base 的 8 连通块；seed 需面积 500–20000、高≥40px、高宽比≥1.8、质心 y ≥ 主体 bbox 的 62%、离 base ≤ `clip(0.07×短边,48,160)`px、中位 Luma≥0.65 / Sat≤0.18；再链式吸收 12px 内 80–600px 的亮块（珠子 / 连接件），在已保留饰物 10px 邻域内做 3 次 3×3 闭运算桥接细缝；总新增 ≤2%，1px 高斯后与原 alpha 取 max。`--no-ornament-rescue` 关闭。
- 顺序：`refine → rescue_anime_costume → extend_anime_hem → rescue_anime_ornaments`；`meta.json` 新增 `animeHemExtension`、`animeOrnamentRescue`，`matteModel` 追加 `同色衣摆延展`、`流苏 / 垂饰回收`。

### A. 隔离蒙版结果（2.4.1 的 refine+rescue 缓存蒙版 + 只加新两步）

目的：在不重跑 BiRefNet 的情况下单独验证 2.4.2 的衣摆 / 流苏两步，输入为 2.4.1 的 `39.74%` 最终 alpha。

| 指标 | 2.4.1 | 仅加衣摆延展 | 再加流苏 / 垂饰回收（2.4.2 新两步） |
| --- | ---: | ---: | ---: |
| 人物 alpha>0.5 覆盖率 | 39.74% | 47.83% | **48.03%** |
| 长裙拖尾 ROI（x 20–300, y 2350–2540） | 0.0% | 81.1% | 82.8% |
| 右侧流苏 ROI（x 988–1028, y 1853–1982） | 0.0% | 2.2% | **62.2%** |
| 流苏上珠子 ROI（x 995–1018, y 1803–1847） | 0.0% | 0.0% | **61.1%** |
| 右上窗帘 / 花枝（x 1095–1175, y 589–744） | 0.0% | 0.0% | 0.0% |

- 衣摆：候选 233 个、接受 **3** 个（89,208 / 163,755 / 8,250px），`addedCoverage=0.0809`，填洞 3,953px；`hueBins=[180–200,200–220]`。左上半身靠垫 ROI 仅因 1px 边缘柔化多 23px（0.014% ROI，没有从衣摆步骤新增）。
- 流苏：3 个 seed（`(1144,1852,39×73)`、`(988,1853,40×129)` 流苏、`(250,2305,39×109)` 裙摆垂饰），kept 5,400px，`addedCoverage=0.0020`；上衣 / 上半身窗帘被「质心在 62% 以下」排除（早期不加此限制会在右上窗帘 / 花枝误召回，已修正）。
- 只加不擦：两步之后 `>= base` 全部成立；总扩张 2.4.1 的 39.74% → 48.03%（+8.29pp）。
- 样图 B（4096×2932 白衣男孩）与 C（4096×2546 海滩人物）：新两步均不触发，alpha 字节不变；B 的下装主色为白色（不饱和）没有调色板，C 有粉色主色但无合格组件。

> 隔离测试把衣摆 / 流苏直接加在 2.4.1 的 stage3 上，方便定位；完整 E2E 会在双发丝框 refine 后的新 alpha 上运行，数值以 B 节为准。

### B. 2.4.2 测试与端到端

- `_depth-wallpaper-research/v242/test_anime_enhancements.py`：**68 项通过**（合成用例 + 真实缓存 + 发丝框 helper；详见上面 A 节与 CHANGELOG）。
- `_depth-wallpaper-research/v241/test_costume_rescue.py`：**24 项通过**（`rescue_anime_costume` 未改，回归保持；样图 A +6.52pp、B +0.15pp、C 不触发）。
- `_depth-wallpaper-research/v242/test_alpha_contract.py`：**58 项通过**——2.4.2 E2E `foreground.png` 为 RGBA、alpha 0..255；`foregroundAlpha` 全透明 **51.4%** / 半透明 **0.9%** / 不透明 **47.7%** 与 PNG 实测一致；单文件与 ZIP 内 `foreground.png` 字节一致；透明区合成到洋红 / 绿 / 深色底不产生白色蒙层；2.4.1 的 stage2 / stage3 实心像素零损失；人物层 RGB 最大差 0；遮罩外背景 1,214,189 像素最大差 0；`meta.version=2.4.2`、`animeHemExtension` / `animeOrnamentRescue` / `hairCenterGuardX`、`matteModel` 文案与 ZIP 2.4.2 使用说明齐备。
- **2.4.2 完整高清 E2E**（用户 1280×2560 样图，`quality=high`、`subject=anime`、未写背景描述）：`meta.version=2.4.2`；`totalMs=749755`（**12 分 30 秒**）；`matteMs=595187`（refine 478.6s，四趟 2048²：legacy hair / centered hair / sleeve / letterbox）；`personCoverage=0.48092`（**48.09%**，2.4.1 为 39.74%，+8.35pp）；`maskCoverage=0.62946`（2.4.1 为 0.54215）；`foregroundAlpha` 全透明 51.4% / 半透明 0.9% / 不透明 47.7%；`inpaintSize=[896,1792]`、`sdxlGenMs=78975`、`upscaleMs=49180`、`harmonizeMs=3666`、`inpaintMs=144611`、`sdxlPeakVramMb=3193`；`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`、`outsidePixelsUnchanged=1214189`；warnings 仍提示人物遮挡面积较大。
- 2.4.2 E2E 分区对比（2.4.1 最终 alpha → 2.4.2，alpha>0.5 命中率）：长裙拖尾 ROI **0.0% → 82.8%**、右侧流苏 **0.0% → 62.2%**、流苏珠子 **0.0% → 61.1%**；右上窗帘 / 花枝 **0.0% → 0.0%**；顶部枝干区 7.4% → 7.5%（+22px，0.01% ROI）；左上靠垫 30.4% → 30.8%（+534px，0.13% ROI，是居中发丝框保护带后门控 / 柔化的少量残留）；头发 ROI 与 2.4.1 相比 lost=0（head +36、mid +799、right +4、left +127px）。相对 2.4.1 最终 alpha 合计新增 273,764px、未擦除任何实心像素；相对「隔离 hem+orn」多出 1,991px（居中新发丝框 + 保护带的净贡献），未损失任何实心像素。
- **E2E 过程记录**：`animeRefine.finalCoverage=0.3329`（2.4.1 为 0.3322）；`crops=[hair(499,382,1280,1163), hair_center(318,376,1163,1221), sleeve(640,1019,1280,1659)]`、`hairCenterGuardX=[373,1167]`；`animeCostumeRescue` 候选 327 / 保留 7 / 拒绝 320、`addedCoverage=0.0650`、`filledHolePixels=8339`；`animeHemExtension` 候选 217 / 接受 3、`addedCoverage=0.0809`、`filledHolePixels=3953`、`effectiveComponentMinPixels=1147`；`animeOrnamentRescue` 3 seeds / 5,400px / `addedCoverage=0.0020`（均为本次 E2E 实测；与 A 节缓存隔离测试的 233 候选 / 327 → 7 略有差异，原因是双发丝框改变了 refine 输出）。
- 端到端输出目录：`_depth-wallpaper-research/v242/e2e_user_high/`；四联预览 `_depth-wallpaper-research/v242/e2e_preview.jpg`（原图 / 人物层棋盘格 / 场景层 / 合成）。背景仍由 SDXL 自动推断，不作质量提升声明；`e2e_preview.jpg` 中背景中下部仍可见生成伪影，合成时被人物层遮住；如需更自然背景可填写场景描述重试。
- 客户端 / 回归：`node --check index.js client.js`、`py_compile`、JSON 解析通过；locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）通过；UI probe **64 项通过**；2.3 历史管理 API **47 项通过**（均为 2.4.2 代码下重跑）。

**2.4.2 复现**：

```powershell
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v242\test_anime_enhancements.py'
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v242\test_alpha_contract.py'
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v241\test_costume_rescue.py'
& 'runtime\venv\Scripts\python.exe' 'scripts\pipeline.py' `
  --input 'D:\deepseek harness\景深壁纸输出\20261222-221324-9f06f1\input.jpg' `
  --output-dir '_depth-wallpaper-research\v242\e2e_user_high' `
  --quality high --subject anime
```

测试文件（`v242/`、`v241/`、`v24/`）与用户样图只保留在研究目录，不入库。

---

## 2.4.1 实测：修复 2.4.0 的服饰补全误吞背景

### 用户反馈与根因

2026-12-23 用户反馈：拿到的“人物图”还要送到第三方网站去背景并转成 PNG 才能用。我们检查了用户 2026-12-22 的真实输出 `景深壁纸输出/20261222-221324-9f06f1/`：

- `foreground.png` 仍是合法的 **1280×2560 RGBA PNG**（alpha 0..255；全透明 56.55% / 半透明 1.33% / 不透明 42.12%），单文件与 ZIP 内副本字节一致；所以“格式”不是空的。
- 但这次 2.4.0 的**人物蒙版确实有 bug**：2.4.0 相对 2.3 基线（33.22%）暴增的 **9.50 个百分点** 中，包含大块沙发靠垫、枝干、青绿色器皿等背景。用户下载后看到的不是干净人物层，只能再去网站抠一遍背景。
- 根因定位：`rescue_anime_costume()` 初版只做像素级筛选（ISNet > 0.45 + 距离 ≤ 218px + Luma ≥ 150 或 Saturation ≤ 0.30），再整体并集。ISNet 在这张复杂插画上输出 **42.87%** 的宽泛区域，且沙发 / 靠垫的浅色高光也满足像素门控。原 `test_costume_rescue.py` 只检查了顶部 / 地面总量和“只加不擦”，没检查被新增的大块背景，因此漏过了这个回归。
- 复算确认：`BiRefNet base 21.11% → refine 33.22% → 2.4.0 costume rescue 42.71%`；问题来自 **rescue 这一步**，不是透明通道或 refine。

### 修复（2.4.1）

把“像素级并集”改成“**先找候选连通块，再审查整块颜色**”：候选块须至少 150px、位于主体 2px 内、块内中位 Luma ≥ 145，并且中位饱和度 ≤ 0.17，才整块纳入；任何一项不满足就整块拒绝。同时把总扩张上限从画面 **20% 收紧到 8%**。详细实现见 `scripts/pipeline.py` 的 `rescue_anime_costume()` 与 `CHANGELOG.md` 的 2.4.1 条目。

对用户样图的实际结果：

| 指标 | 2.3 基线 | 2.4.0（bug） | 2.4.1（修复后） |
| --- | ---: | ---: | ---: |
| 人物 alpha>0.5 覆盖率 | 33.22% | 42.71% | **39.74%** |
| 右侧白纱 / 花饰（x 840–1280, y 760–1900） | 51.8% | 70.1% | 70.0% |
| 左侧浅色羽饰 / 花饰（x 0–380, y 1450–1900） | 45.5% | 84.9% | 83.9% |
| 底部裙摆 / 流苏（x 0–1280, y 1900–2450） | 14.5% | 19.1% | 17.8% |
| 顶部背景（y 0–500） | 1.3% | 1.4% | 1.3% |
| 左上方枝干区（x 0–520, y 478–880） | 7.4% | 19.6% | **7.4%（无新增）** |
| 底部地面（y 2450–2560） | 0.0% | 0.0% | 0.0% |

- 候选块：2.4.0 共 **331 个 / 302,384 px**；2.4.1 保留 **6 个**、拒绝 **325 个（97,317 px）**。被拒绝的包括枝干、绿色沙发靠垫与青绿色器皿；右侧白纱、左侧花饰与底部裙摆仍保留。
- 透明占比（2.4.1 修复后的 alpha）：全透明 **59.7%** / 半透明 **0.9%** / 不透明 **39.4%**（最终 E2E 以 `meta.json` 和 PNG 实测为准，见下）。
- 不变式：仍只加不擦（原 alpha 实心像素零损失）；保留了右纱 / 花饰 / 部分流苏，不是简单回退到 2.3。
- **仍需说明的边界**：这是保守启发式，不是完美分割；与人物同色、低饱和的浅色道具仍可能被整块带入；极细透明飘带 / 发丝 / 长刀仍可能漏抠。需要严格边界时可用 `--no-costume-rescue` 回退到 2.3 抠图结果。

### 2.4.1 测试与端到端

- `_depth-wallpaper-research/v241/test_costume_rescue.py`：**24 项通过**。合成用例覆盖“浅色衣料被加入 / 浅色但高饱和的整块道具被拒绝 / >8% 异常扩张回退 / 空 ISNet 不改动 / 原 alpha 无损失”；真实样图 A：+6.52pp、右纱新增 18.2pp、顶部枝干 0 新增、地面 0 新增、原实心像素零损失；样图 B：+0.15pp、天空未吞；样图 C：+0.05pp（低于阈值，未应用）。
- **2.4.1 高清端到端**（真实用户样图，`quality=high`、`subject=anime`、未写背景描述）：`meta.version=2.4.1`；`animeCostumeRescue` 记录 `candidateComponents=331`、`keptComponents=6`、`rejectedComponents=325`、`rejectedCandidatePixels=97317`、`addedCoverage=0.0652`、`filledHolePixels=8543`、`seconds=0.53`；`personCoverage=0.39737`；`maskCoverage=0.54215`（2.4.0 为 0.58124，2.3 基线为 0.51356）；`foregroundAlpha` 全透明 **59.7%** / 半透明 **0.9%** / 不透明 **39.4%**；`matteMs=448155`（含 refine 339.4s）；`totalMs=610006`（10 分 10 秒）；`inpaintSize=[896,1792]`、`sdxlGenMs=69455`、`sdxlPeakVramMb=3193`、`upscaleMs=45336`；`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`、`outsidePixelsUnchanged=1500288`；warnings 仍提示「人物遮挡面积较大…建议检查场景层」。
- 端到端输出目录：`_depth-wallpaper-research/v241/e2e_user_high/`（研究目录，不入库）；`e2e_preview.jpg` 为原图 / 2.4.1 人物层（棋盘格）/ 场景层 / 合成四联图。修复后遮罩覆盖率 0.54215，背景由 SDXL 自动推断的观感仍不作质量提升声明；自动场景重建仍可能与原画画风不同，可按需填写更具体的背景描述重试。
- `_depth-wallpaper-research/v241/test_alpha_contract.py`：**39 项通过**（在 2.4 的 36 项基础上增加整块过滤字段、2.3/pre-rescue 实心像素零损失、覆盖率上限、顶部枝干零新增等断言）：单文件与 ZIP 内 `foreground.png` 为 RGBA 且字节一致、alpha 0..255、无白色蒙层、`foregroundAlpha` 与 PNG 一致、2.4.1 的 ZIP 说明含新文案。
- 界面 / 回归：`node --check index.js client.js`、`py_compile`、JSON 解析通过；locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）通过；UI probe **64 项通过**；2.3 历史管理 API **47 项通过**。`cordis_inspect` 实时状态见本节下方。

**2.4.1 复现**：

```powershell
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v241\test_costume_rescue.py'
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v241\test_alpha_contract.py'
& 'runtime\venv\Scripts\python.exe' 'scripts\pipeline.py' `
  --input 'D:\deepseek harness\景深壁纸输出\20261222-221324-9f06f1\input.jpg' `
  --output-dir '_depth-wallpaper-research\v241\e2e_user_high' `
  --quality high --subject anime
```

测试文件（`v241/`、`v24/`）与用户样图只保留在研究目录，不入库。

### 2.4.1 实时状态

- 12 个改动文件（`.github/ISSUE_TEMPLATE/bug_report.yml`、`CHANGELOG.md`、`README.md`、`client.js`、`docs/THIRD_PARTY.md`、`docs/VERIFICATION.md`、`index.js`、`locale/*.json`、`package.json`、`scripts/pipeline.py`、`scripts/setup_runtime.ps1`）已同步到本地插件目录 `D:\deepseek harness\dsh-depth-wallpaper`，SHA-256 逐一与仓库一致；本地 `cordis.patch.yml` 的自定义 `outputDir` 保留不覆盖。
- `plugin_manager` 对 `include:depth-wallpaper` 做 disable → enable 各 1 次，两次均返回 `application: applied`；重载后未再改 `index.js` / `client.js` / `scripts/pipeline.py` 等运行代码，最终文档与本地插件目录保持同步。
- `cordis_inspect`（Host `Tool.listTools`）：`depth_wallpaper` 描述已为 **2.4.1**，含「2.4.1 的保守服饰/饰品补全只在候选区域整块以浅色低饱和为主时才纳入…避免把沙发靠垫、枝干等背景误带入人物层」与「请以『下载人物层 PNG』保存原始文件…不要用预览截图」。
- `cordis_inspect`（Client `Slots.listSubTree`，按根查询）：`conversation.composer.dock` 的 `depth-wallpaper-entry`（order 8）`active: true`；`shell.overlay` 的 `depth-wallpaper-dialog`（order 60）`active: true`。
- 用 2.4.1 对用户原图重新生成的端到端结果已复制到用户的输出目录 `景深壁纸输出/20261223-212834-a241f1/`（新记录，不覆盖 2.4.0 的旧结果），可在「最近生成」中直接打开并下载；旧结果仍保留供对照。
- 本轮仍未对 DSH 弹窗做界面截图级验收；界面逻辑由 UI probe（64 项）与实时 slot / 工具描述检查覆盖。

---

## 2.4 实测：二次元服饰 / 饰品补全 + 透明通道硬校验

> ⚠️ 本节是 **2.4.0** 的原始发布记录。其“服饰补全 +9.50pp / 人物覆盖率 42.71% / 右侧白纱全部进入前景”的结论已被真实用户反馈推翻：其中混入了大块沙发、靠垫、枝干背景。**2.4.1 已改为整块颜色审查的保守方案**（见上），本节保留用于追溯，不再代表当前版本。

2.4 只改 **二次元高清档的 alpha 后处理与输出校验**，不新增模型（完整运行时 10.93 GB，与 2.3 相同）；真人、快速档与背景重建流程与 2.3 相同。测试在 `_depth-wallpaper-research/v24` 完成，本轮没有操作真实的用户输出目录。

### 用户反馈的三件事与对应处理

| 反馈 | 核查 / 处理 |
| --- | --- |
| 仓库介绍跨多代对比 | README 重写：删除 2.0 / 2.1 / 2.2 对比表与旧体积对比，只保留「2.4 更新了什么（相对 2.3）」；`docs/preview.png` 换成新版 2.4 真人样图；历史细节移到 CHANGELOG / 本文件 |
| 人物图背景发白、不像透明 | 见下「透明通道核查」：用户 2.2 文件本身是 RGBA，白底来自查看器 / 转码；2.4 增加单文件 + ZIP 双重复核、透明占比显示、高对比棋盘格与手机端“文件传输 + 文件管理选择”说明 |
| 二次元衣带 / 饰品 / 头发没跟着抠出 | 见下「服饰补全」：高清档新增只加不擦的服饰 / 饰品补全；用户样图覆盖率 33.22% → 42.71%，右侧白纱、花饰与部分流苏并入前景 |

### 服饰 / 饰品补全（真实样图）

**样图 A**：用户提供的二次元插画（1280×2560，仅本机评测，不随仓库分发）。基线 = 从用户 2.2 输出重建的旧 alpha（人物覆盖率 33.22%）；ISNet 原始 alpha 覆盖率 42.87%。**2.4 高清档自动流程**（`quality=high`、`subject=anime`、未写背景描述）：

```text
anime refine done: coverage 0.2111->0.3322 gateD=90 extraMask=0.1091 355.3s
anime costume rescue: base=0.3322 +0.0950 gate=218 holePx=9421 0.47s
matteModel: BiRefNet HR Matting（2048 发丝级） + ISNet 主体过滤 + 局部二次抠图 / 等比构图复核 + 服饰 / 饰品补全
mask: coverage=0.5812 radius=32 person=0.4271 source=person-alpha+scene-cleanup
```

| 区域（原图像素坐标） | 2.3 基线 alpha>0.5 | 2.4 alpha>0.5 | 2.4 新增 |
| --- | ---: | ---: | ---: |
| 右侧白纱 / 花饰（x 840–1280, y 760–1900） | 51.8% | 70.1% | **+18.3pp** |
| 左侧浅色羽饰 / 花饰（x 0–380, y 1450–1900） | 45.5% | 84.9% | +39.4pp |
| 底部裙摆 / 流苏（x 0–1280, y 1900–2450） | 14.5% | 19.1% | +4.5pp |
| 顶部背景（y 0–500） | 1.3% | 1.4% | +0.1pp |
| 底部地面（y 2450–2560） | 0.0% | 0.0% | 0pp |

- 新增 9.50 个百分点全部来自紧邻人物的浅色区域；画面顶部背景 / 地面几乎不变；原 alpha 的实心像素没有任何一个变透明（`old_bin & (new_alpha<128)` = 0；`np.maximum(a, soft)` 保证只加不擦）。
- 实际输出见 `_depth-wallpaper-research/v24/e2e_user_high/`（研究目录，不入库）。**已知副作用**：部分紧贴人物的浅色道具（样图中的白色羽饰 / 浅色玩偶装饰、沙发上的橄榄色靠垫）随之进入前景；这正是 README 中写明的边界，可用 `--no-costume-rescue` 关闭。
- **算法自动测试** `test_costume_rescue.py`：**19 项通过**。合成用例：浅色低饱和衣料被补入、深色高饱和道具被排除、>20% 异常扩张回退、空 ISNet 不改动、原 alpha 无损失；样图 B（4096×2932 白发白衣角色，2.1 alpha 基线）：+0.25pp，天空区域未吞入；样图 C（4096×2546 海边角色）：+0.06pp，无损失。样图 B / C 的版权同 2.1 研究素材，仅本机评测。

### 透明通道核查（用户"白底"反馈）

**对用户 2.2 输出文件的实际检查**（`foreground.png`，1280×2560，桌面解压副本；只读）：

- `Pillow`：`mode=RGBA`、8-bit、color type 6、non-interlaced；PNG 只有 `IHDR / IDAT / IEND` 块（无异常的 ICC / 自定义块）。
- alpha：`min=0, max=255`；**全透明 66.30%**、半透明边缘 8.16%、不透明 25.54%；`alpha≤0.05` 的像素仅 0.03%（没有低 alpha 白雾）。
- 全透明区平均 RGB = `(146.3, 143.3, 142.3)`，是原图背景色而不是白色（该区近白像素仅 1.37%）。
- 结论：**文件本身是透明 PNG**。Windows 照片 / 部分相册、微信 / QQ 以“图片”发送、截图、相册另存等会把透明区垫成白色或转成 JPG（JPEG 无 alpha），这不是文件缺 alpha。2.4 的修复方向是让透明可核查、可看见、并在正确的手机入口使用。

**2.4 的硬校验与实际输出**（`e2e_user_high/foreground.png`）：

| 检查 | 2.4 结果 |
| --- | --- |
| `foreground.png` 模式 / 大小 | `RGBA` / 1280×2560 |
| alpha 范围 | 0..255 |
| `foregroundAlpha`（meta 与实际 PNG 一致） | 全透明 **56.6%**、半透明边缘 **1.3%**、不透明 **42.1%**、`verified=true` |
| 合成到任意底色 | `alpha=0` 区在洋红 / 绿 / 深色底上完全等于底色（无白色蒙层）；`alpha=0` 的 RGB 不参与合成 |
| ZIP 内 `foreground.png` | `RGBA`，与磁盘单文件 **字节完全一致**，alpha 逐像素一致 |
| ZIP 名称 / 说明 | `foreground.png`、`background.png`、`使用说明.txt`；说明含「透明通道说明（重要）」「不是白底图片」「文件管理」「alpha=0」「2.4 还会补全」 |
| 人物层 RGB / 遮罩外背景 | 最大差均为 **0**；遮罩外 1,372,186 像素零改动 |

- **自动契约测试** `test_alpha_contract.py`：**36 项通过**（含以上全部 + alpha 占比与 meta 一致、百分比和为 100、ZIP 哈希、原 alpha 实心像素零损失）。
- **输出说明**：2.4 自动流程的半透明边缘占比（1.3%）低于用户那份更早的 2.2 文件（8.16%）；两者不是同一次运行，来源差异（旧文件可能经过修复 alpha）未逐项复现，比较仅供参考。两者都保留了软 alpha 边缘，但 2.4 自动流程的边界更接近线稿硬边。若需要更柔的边缘，可在 `alpha.png` 基础上人工修。
- **测试辅助**：`test_alpha_contract.py` 的“无白色蒙层”断言第一版写成了对任意单通道 >240 的误判（会拒绝洋红 / 绿底），已修正为要求 RGB 三通道同时近白；修正后 36/36 通过。

### 端到端（1280×2560 二次元、高清档）

- 输入：`user_original_rgb.png`（从用户 2.2 `foreground.png` 的 RGB 还原的原图，仅本机）；`quality=high`、`subject=anime`；未写背景描述（自动场景标签：flower、cherry blossoms、tree、petals、branch、indoors、east asian architecture、window、architecture、couch、falling petals、pink flower、vase、white flower）。
- 输出：`meta.version=2.4.0`；`matteMs=472320`（含 refine 355.3s + 抠图等）；`totalMs=625887`（10 分 26 秒；测试同时跑研究任务，仅供记录）；SDXL 生成 79.0s / 峰值 3193 MB；ESRGAN 46.1s；`inpaintSize=[896,1792]`；`maskCoverage=0.58124`；`personCoverage=0.42713`；`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`；warnings 含「人物遮挡面积较大…建议检查场景层」。
- **背景观感**：新增白纱进入前景后，遮罩随之扩大；1280×2560 的自动场景重建在右侧白纱原位置生成了沙发与较亮的布料形状，画面顶部还出现较大的暗色轮廓（SDXL 自动流程的画风仍与用户原图不同）。这是遮罩变大后的背景推断限制，**不影响人物层的透明 / 服饰补全校验**；用户可在界面填写更具体的背景描述重试。这一端到端结果不作为背景质量提升的证据。
- `e2e_preview.jpg`（研究目录）记录了三联图：棋盘格人物层 / 场景层 / 合成。

### 界面、回归与实时状态

- `node --check index.js client.js`、`py_compile scripts/pipeline.py scripts/quantize_sdxl.py scripts/download_parallel.py scripts/fetch_sdxl.py` 通过。
- locale key parity：zh / en 各 **118** 个 key；静态 `t()` 使用 116 个 key 全部有定义（新增 `fgAlphaStats` / `fgAlphaHint`）；`client_smoke` 通过；CSS 类检查 **120** 个 `dw-` 类全部有样式。
- 扩展 `_depth-wallpaper-research/v23/reviewer_ui_probe.cjs`：在原有 2.3 历史管理探针上增加 3 条 2.4 断言（结果页显示 56.6 / 42.1 透明占比、显示文件管理白底提示、仍使用棋盘格预览），**64 项通过**（原 61 + 新 3）。
- 2.3 历史管理 API 回归 `_depth-wallpaper-research/v23/history_api_test.mjs`：**47 项通过**（修复 / 合并未触碰历史管理逻辑；测试运行在临时目录，只读真实输出）。
- `plugin_manager` 重载与 `cordis_inspect`：见下方「2.4 实时状态」。
- **限制**：CUA 对 DeepSeek Harness 应用的访问授权仍未完成（本轮未重新请求），所以仍未做界面截图级验收；界面显示由 hooks 探针（真实 `client.js` 组件树）、locale / CSS 检查与代码走查覆盖。

### 2.4 实时状态

- 把 14 个改动文件（`index.js`、`client.js`、`package.json`、`scripts/pipeline.py`、`scripts/setup_runtime.ps1`、`locale/*.json`、`README.md`、`CHANGELOG.md`、`SECURITY.md`、`docs/*`、`.github/ISSUE_TEMPLATE/bug_report.yml`）与 `assets/icon-180.png` 同步到本地插件目录 `D:\deepseek harness\dsh-depth-wallpaper`；本地 `cordis.patch.yml` 的自定义 `outputDir` 保留不覆盖；哈希逐一比对一致。
- 对 `include:depth-wallpaper` 做 disable → enable 各 1 次，两次都返回 `application: applied`；之后未再改代码或本地文件。
- `cordis_inspect`（Host `Tool.listTools`）：`depth_wallpaper` 描述已为 **2.4**，含「服饰/饰品补全」「人物层是真正的 RGBA PNG（透明区 alpha=0，单文件与 ZIP 内两份都会校验）」「若手机上看到白底，请用文件管理选择原始 PNG，不要经相册或微信图片压缩」。
- `cordis_inspect`（Client `Slots.listSubTree`）：`conversation.composer.dock` 的 `depth-wallpaper-entry` `active: true`；`shell.overlay` 的 `depth-wallpaper-dialog`（order 60）`active: true`。

### 2.4 复现

```powershell
# 服饰补全 / 透明契约（研究目录；需先有 v24 的测试样张与已安装运行时）
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v24\test_costume_rescue.py'
& 'runtime\venv\Scripts\python.exe' '_depth-wallpaper-research\v24\test_alpha_contract.py'

# 端到端（高清档，约 10 分钟）
& 'runtime\venv\Scripts\python.exe' 'scripts\pipeline.py' `
  --input '_depth-wallpaper-research\v24\user_original_rgb.png' `
  --output-dir '_depth-wallpaper-research\v24\e2e_user_high' `
  --quality high --subject anime
```

注意：`test_costume_rescue.py` / `test_alpha_contract.py` 依赖研究目录里的用户样张、旧 alpha 还原与 `e2e_user_high/`，这些文件不入库；仓库里可复现的是算法与契约本身。

## 2.3 实测：最近生成排序 / 加载更多 / 逐条删除

2.3 只改「最近生成」的历史管理与版本文案，**不重跑图像流水线**（抠图 / SDXL / ESRGAN 逻辑与 2.2 相同，运行时仍约 10.9 GB）。以下测试全部使用独立临时目录 `_depth-wallpaper-research/v23/history_test_output`，**没有触碰真实输出**（`景深壁纸输出` 仍为原 9 个任务目录）。

### Host API 自动化（47 项检查全部通过）

测试脚本 `_depth-wallpaper-research/v23/history_api_test.mjs` 直接 `import { apply } from '.../index.js'`，用假 ctx 捕获 `webServer` 路由并挂到一个随机端口的本地 HTTP 服务；数据是 6 个构造的任务目录（`meta.json` + 两层 PNG + ZIP + 输入 + 日志），另放 3 个非任务 / 不完整 / 非法命名目录与 1 个根文件作为安全边界。

| 分组 | 覆盖内容 | 结果 |
| --- | --- | --- |
| 默认兼容 | `GET /api/jobs`（无参数、`historyLimit=3`）→ 最新 3 条、`total=6`、`limit=3`、`offset=0`、`sort=newest`；响应含 `active` | 通过 |
| 排序 | `sort=oldest` 按 `meta.createdAt` 升序（其中 1 个目录名前缀时间与 `createdAt` 不一致，排序仍以 `createdAt` 为准）；两条同秒记录按 id 稳定排序 | 通过 |
| 分页 | `limit=4&offset=0/4/99`；`sort=oldest` 不传 `limit` 用默认 3；`limit=999999` 截到 2000 并返回全部 6 条；`limit=0` 回退默认 | 通过 |
| 非法参数 | `sort=bogus&limit=abc&offset=-5` 回退 `newest / 3 / 0`，不报错 | 通过 |
| 删除安全 | `DELETE not-a-job` / 不完整任务 → 404 且目录保留；`DELETE ..%2F..%2Fsecret` → 404；删除不存在的合法 id → 200 幂等，不误删其它目录 | 通过 |
| 正常删除 | 删除 1 条 → 200 `{deleted:true}`；**整个任务目录（含 input / pipeline.log / zip）消失**；列表 total 5；详情 404；资源 404；再次删除 200 幂等，total 不变；删后 `oldest` 列表顺序仍正确 | 通过 |
| 运行中保护 | 启动真实 fast 真人任务后立即 `DELETE` → **409**「任务正在运行中」（`code=job-active`）且目录仍在；随后取消成功，任务 404 → 取消后目录被清理、列表不含它 | 通过 |
| 服务接口 | `depthWallpaper` 服务暴露 `queryJobs` / `deleteJob`；旧 `listJobs(2)` 仍返回数组 | 通过 |

### 客户端与实时插件状态

- `node --check index.js client.js` 通过；`py_compile scripts/pipeline.py` 通过。
- locale key parity：zh / en 各 **116** 个 key；`client.js` 中静态 `t('...')` 使用 114 个 key，全部有定义（新增排序 / 删除 / 加载更多 / 确认 / 错误提示等中英文案）。
- `client_smoke.cjs` 与 `client_keys_check.cjs` 改为直接读取仓库源码后运行通过（模块 id、3 个 slot 注册、locale 注册正常）。
- 将改动文件同步到本地插件目录后，通过 `plugin_manager set_plugin` 先禁用再启用 `include:depth-wallpaper` 触发 HMR 重载（评审修复前后各一轮，均 `application: applied`）。随后 `cordis_inspect`：
  - Host `Tool.listTools` 中 `depth_wallpaper` 描述已为 **2.3** 文案（说明新 `index.js` 已生效）；
  - Client `Slots.listSubTree` 中 `shell.overlay` 的 `depth-wallpaper-dialog` 与 `conversation.composer.dock` 的 `depth-wallpaper-entry` 均为 `active: true`（最后一轮重载后确认的是后者）。
- **独立评审复核**：另一位评审 subagent 做只读审查，并在 `_depth-wallpaper-research/v23` 自建 `reviewer_ui_probe.cjs`（**61 项**）与 `reviewer_security_test.mjs`（**12 项**）；修复后全部通过。其指出的问题（删除中切换确认对象、首次加载失败叠加空状态、2000 条上限下加载更多卡死、409 两种含义、删除 active 时旧响应清空新选择、删除最后一条后焦点落到 body 等）均已修复并复测。
- **未完成**：CUA 对 DeepSeek Harness 应用的访问授权请求**超时未获批准**，本轮无法截图或点击实际弹窗，因此**没有完成界面截图级验收**，也没有在真实页面上点过排序 / 删除按钮。界面逻辑按代码走查覆盖：排序按钮 `aria-pressed` + `localStorage` 记忆；删除按钮与打开按钮为兄弟节点（不嵌套按钮）；删除前卡片内二次确认、标题带文件名并提示不可恢复；运行中 / 失败错误显示在确认卡片内；加载更多按 `historyLimit` 为批大小请求；新任务完成 / 删除成功后以 `historyTick` 重新读取当前排序与窗口。评审后修正（并经独立 UI probe 复核）：当前查看结果也纳入列表（`total` 与卡片数一致，可直接删除并回到选图页）；首次加载失败只显示错误条、不叠加「还没有生成记录」；删除进行中禁用其它卡片的打开 / 删除 / 排序 / 加载更多并加 `aria-busy`；服务端 409 带 `code`（`job-active` / `delete-busy`）由客户端分别提示；取消 / 删除后把焦点送回触发按钮（卡片已删除则回弹窗标题，列表重载期间也不会落到 body）；删除请求返回时以 `ui.activeJobId` 判断是否仍是当前结果，删除期间点「再做一张」并选新文件不会被旧响应清空。
- 说明：本轮共进行两轮 `plugin_manager` 禁用 / 启用（每轮各 1 次禁用 + 1 次启用），过程中没有运行中的 `depth_wallpaper` 任务；本地 9 个历史输出与 `runtime/` 均未改动。

## 2.2 实测：二次元轮廓精修 + 场景逻辑背景

**样图**：用户提供的二次元插画（1280×2560 竖图，**仅本机评测，不随仓库分发**）；`quality=high`、`subject=anime`、**未填写背景描述**，从原图端到端跑 v2.2 自动流程（未使用 `--alpha-file`）。
输出目录：`景深壁纸输出/20261221-184500-v22/`。基线：同一张图的 2.1 自动结果 `20261221-164536-6495ff`；上一轮手工局部重抠的 `20261221-175900-hairfix` 仅作参考。

### 人物蒙版（alpha > 0.5 像素数）

| 指标 | 2.1 自动 | 手工 hairfix（参考） | **2.2 自动精修** |
| --- | ---: | ---: | ---: |
| 人物覆盖率 | 21.11% | 23.91% | **33.22%** |
| 头发区（x 820–1280, y 430–1360） | 72,059 | 156,291 | **263,545** |
| 右上大袖摆（1080–1280, 420–1000） | 0 | 1,147 | **33,740** |
| 右侧下部衣物（900–1280, 1300–2000） | 0 | 32,213 | **43,213** |
| 底部拖地裙摆（0–500, 2000–2560） | 33,573 | 33,573 | **36,750** |

- **触发**：ISNet 主体 42.87% ÷ BiRefNet 21.11% = **2.031×**（阈值 1.30），漏识区域 22.33%（阈值 0.6%）→ 自动触发。
- **自动裁剪框**：hair `(499,382)-(1280,1163)`、sleeve `(640,1019)-(1280,1659)`；等比 letterbox 2048（1280×2560 → 1024×2048）；距离门控 `D=90px`（0.07×短边）；清理附加区 10.91%。
- **耗时**：基础抠图 105.06 s + 自动精修 **335.3 s**（3 次 2048² BiRefNet：发丝裁剪、袖摆裁剪、等比整图）+ ISNet ≈ 0.9 s ⇒ `matteMs` **440,357**（基础 105,057 + 精修 335,300；日志里 `animeRefine.seconds=335.3`）。
- **与手工版对比**：头发区 156,291 → 263,545（+68.7%），右上袖摆 1,147 → 33,740；不再依赖手工坐标。
- **残留（如实）**：左臂旁带入一条棕色枝干（~1 处）；右袖最上沿 / 右下轻纱仍有少量未进前景；背景侧仍能看到白纱、青色裙摆残片被延展。自动精修按面积 + 距离门控，不能完全区分「贴身衣服」与「贴身的树 / 家具」。

### 背景逻辑

- `backgroundPromptSource=auto-scene`，`scene.available=true`（WD ViT Tagger v3，阈值 0.24）。标签（概率）：flower .736、petals .669、branch .659、cherry blossoms .636、tree .609、indoors .483、umbrella .463、window .371、falling petals .354、east asian architecture .326、couch .311、leaf .280、white flower .264、pink flower .263。
- `maskSource=person-alpha+scene-cleanup`：人物 alpha 33.22% + 清理附加区 10.91% + 32px 膨胀 → `maskCoverage=51.36%`；遮罩外 1,593,962 像素与原图最大差 **0**。
- 结果：2.1 在头发/裙摆漏抠后把背景续成大片青绿色布料；2.2 变成连续的绿色沙发、木格窗、花瓣与樱枝（对比图 `preview_v22_compare.jpg`）。
- 试错记录：早期只用场景标签提示词（mask = 人物 alpha 不扩展）时 SDXL 曾在背景里画出人物 / 手臂；加入 `scenery, no humans` 正向词 + 人物/衣料负面词 + 背景清理区扩展后，人物基本消失，但仍有白纱、裙摆残片延续。说明仅靠负面词不能完全压住，仍需更完整的蒙版。
- **耗时**（meta）：`matteMs` 440,357；`guideMs` 221；SDXL 加载 10,798 + 生成 61,064（896×1792，28 步，int8，`sdxlPeakVramMb` 3,193）；ESRGAN 39,767；`harmonizeMs` 2,648；`inpaintMs` 114,498；`totalMs` **563,730 ≈ 9 分 24 秒**（2.1 同图约 5 分钟量级）。
- **输出校验**：1280×2560；foreground RGBA / background RGB / alpha L；alpha 0..255；`foregroundRgbMaxDiff=0`；`backgroundOutsideMaxDiff=0`；`layers.zip` `testzip=None`，成员 `foreground.png`、`background.png`、`使用说明.txt`，ZIP 内文件与输出文件字节一致。

### 非触发样本（回归）

- 2.1 的 4096×2932 二次元海景样图（`20261219-170955-6cbccb`）：ISNet 覆盖 0.4120 vs BiRefNet alpha 0.4106 → ratio **1.003**、漏识 0.04% ⇒ **不触发**自动精修，抠图与 2.1 相同；该样图填写了背景描述，`promptSource=user`，场景标签不会覆盖用户描述。
- 真人流程未改动；`--no-anime-refine` / `--no-scene-tags` 可强制退回 2.1 行为（便于对比）。
- 场景识别模型缺失时 `detect_scene_tags` 静默跳过（`scene.available=false`），退回 2.1 的通用动漫提示词，不影响出图。

## 测试环境

- Windows 11，AMD Ryzen 9 8940HX，16 GB RAM，NVIDIA GeForce RTX 5060 Laptop GPU 8 GB
- Python 3.10，PyTorch 2.7.1+cu128，diffusers 0.41.0，transformers 5.20.2，onnxruntime-gpu 1.23.2，optimum-quanto 0.2.7
- DSH Desktop 0.3.0-rc.4（profile `desktop`）
- 运行时：SDXL Inpainting 0.1（int8 UNet，由本机 `scripts/quantize_sdxl.py` 从 fp16 量化）、BiRefNet HR Matting / Portrait、ISNet Anime、anime_real_cls MobileNetV3、Real-ESRGAN ×2、LaMa dynamic（仅作回退，生成式主路径不调用）；2.2 新增 WD ViT Tagger v3（378,536,310 字节）
- 清理后的运行时：`runtime/venv` 5379 MB + `runtime/models` 5391 MB = **10.52 GB**（2.0 为 16.37 GB）；`runtime/models/sdxl-inpaint/unet` fp16 副本已删除，只保留 `unet-int8`（2453 MiB）。2.2 加入 WD ViT Tagger v3 后 `runtime/models` 约 5.77 GB，合计约 **10.9 GB**

## 测试样图

- **真人**：Pexels `cand_real_8908748`（白裙女子站在海滩，2400×3595，Pexels License；作者 Leeloo The First）。`docs/preview.png` 使用此图。
- **二次元**：Safebooru 公开同人图（绫波丽 / 朝霜，`rating: general`），**仅用于本地评测，不在仓库中再分发**。只用来验证蒙版、背景重建与动漫风格；公开仓库不含这些图片或衍生输出。

## 2.1 实际流水线运行

| 样图 / 档位 | 输出尺寸 | 生成尺寸 → ESRGAN 后 | 背景耗时 | 总用时 | int8 峰值显存 |
| --- | --- | --- | --- | ---: | ---: |
| 真人海景 · 高清（auto → real） | 2400×3595 | 1408×2112（2.97MP）→ 2816×4224（11.9MP）→ 缩回 2400×3595 | 178.7 s | **4 分 44 秒**（283.5 s） | 3611 MB |
| 二次元海边 · 高清（manual anime，带背景描述） | 4096×2932 | 2048×1472（3.01MP）→ 4096×2944（12.06MP）→ 缩回 4096×2932 | 184.5 s | **4 分 58 秒**（298.4 s） | 3625 MB |
| 真人海景 · 快速（HTTP API 端到端，带背景描述） | 2400×3595 | 1280×1920（2.46MP）→ 2560×3840（9.83MP）→ 缩回 2400×3595 | 118.5 s | **2 分 41 秒**（161 s，含上传 / 轮询） | 3451 MB |

二次元样图的背景描述：`蓝天、白云、海平线、平静的海面`，映射后的用户提示词为 `sea horizon, ocean surface, blue sky, white clouds`。

### 分阶段耗时（毫秒，来自 `meta.json`）

| 阶段 | 真人高清 | 二次元高清 | 真人快速（API） |
| --- | ---: | ---: | ---: |
| 人物蒙版 `matteMs` | 96,903 | 102,097 | 27,862 |
| 干净引导 `guideMs` | 680 | 640 | 576 |
| SDXL 加载 `sdxlLoadMs` | 11,138 | 11,468 | 约 11,000 |
| SDXL 生成 `sdxlGenMs` | 105,472 | 107,330 | 63,376 |
| Real-ESRGAN ×2 `upscaleMs` | 59,323 | 60,893 | 46,234 |
| 调和色调协调 `harmonizeMs` | 2,005 | 2,029 | 1,746 |
| 背景合计 `inpaintMs` | 178,675 | 184,539 | 118,506 |
| 总用时 `totalMs` | 283,467 | 298,369 | 157,959 |

> 真人高清的 `meta.json` 记录 `featherPx=33`（0.55×半径的中间参数）；最终代码把公式调到 0.72×半径、上限 48px，对该图为 43.2px。二次元高清最终重跑与快速档 HTTP 实测均已使用最终代码（`featherPx=48`）。已用同一张确定性生成图做羽化扫描（21 / 33 / 43 / 48 / 58px），43–48px 时 1:1 边界过渡最自然。

### 输出校验

对最终三组输出独立重算：

| 检查项 | 结果 |
| --- | --- |
| 人物层 / 场景层 / 输入尺寸一致 | 通过 |
| 人物层 RGBA、场景层 RGB | 通过 |
| alpha 最小值 / 最大值 | 0 / 255 |
| 人物层 RGB 与输入（EXIF 校正后）最大通道差 | **0**（全部三组） |
| 遮罩外像素数 & 与原图最大通道差 | 真人高清：6,760,780 / **0**；二次元高清：5,776,964 / **0**；真人快速：6,569,501 / **0** |
| 遮罩覆盖率（meta 与重算） | 真人高清 21.641%；二次元高清 51.897%；真人快速 23.858% |
| `layers.zip` CRC / 成员 | `testzip=None`；`foreground.png`、`background.png`、`使用说明.txt` |
| `meta.json` 版本 / 精度 | `version=2.1.0`，`inpaintPrecision=int8`，`upscaler` 含 Real-ESRGAN ×2（CUDA） |

## 清晰度与伪影修复

### 根因与修复

1. **生成像素不足**：2.0 高清只有约 1.05MP、快速 0.80MP，却要放大到 2400×3595 / 4096×2932。2.1 高清约 3MP、快速约 2.5MP，再用 Real-ESRGAN ×2（4 倍像素），12MP 以内图片达到原生级细节。
2. **初始 latent 残留人影**：2.0 把原图直接作为 SDXL `image`、`strength=0.99`；在 28 步下实际从 timestep 1 开始，约 6.8% 的原图 latent 被保留。动漫图因此出现与人物完全同姿态的深蓝暗影，真人 3MP 甚至被补成另一个人。2.1 改为行插值的干净低频引导（不含人物），彻底消除了人形轮廓；同时 `strength=1.0` 纯噪声在 2.5MP 上实测会生成棕灰色脏天空，因此保留 `strength=0.99` + 干净引导。
3. **LaMa 全低频替换**：2.0 的 `SDXL + (G(LaMa)-G(SDXL))` 让 SDXL 只保留高频，所有 12–48px 的结构交给低分辨率 LaMa，造成动漫灰黑竖条、真人海浪中尺度被抹平。2.1 删除该融合，由 SDXL 主导整块生成；LaMa 只在 classic / 回退路径使用。
4. **色差 / 接缝**：去掉 LaMa 后，生成天空整体比原图偏亮，若只做边界窄带校正会留下人形明暗轮廓。2.1 在 512px 上以边界色差为 Dirichlet 条件求解 Laplace 方程，把低频色差平滑外推到洞内，再加回生成图；只调整曝光 / 色温 / 渐变，不替换细节。合成权重用距离场 `smoothstep`，边界严格为 0（2.0 在边界从 0 跳到约 0.59）。
5. **VAE tiling / slicing 实际未生效**：diffusers 0.41 的 API 在 `pipe.vae` 上，2.0 调用的 `pipe.enable_vae_tiling()` 被静默跳过。2.1 已修复；关闭 tiling 在 2.5MP 上实测反而慢约 20%，且 reserved 显存更高，故保留 tiling。

### 客观指标（最终原图 1:1 像素）

| 指标 | 2.0 真人高清 | 2.1 真人高清 | 2.0 二次元高清 | 2.1 二次元高清 |
| --- | ---: | ---: | ---: | ---: |
| 遮罩核心区 Laplacian 方差 | 10.98 | **31.56**（2.87×） | 2.28 | **12.76**（5.60×） |
| 边界 1–12px 环带 RGB 平均差 | 0.68 | **0.10** | 0.33 | **0.24** |
| 1:1 目检 | 水面 / 天空整体发糊，动漫有明显灰黑涂抹与暗影 | 海浪、沙滩颗粒、云层清晰；无人形暗影 | 灰黑竖条 / 白色漩涡 | 干净天空、地平线连续、云层清晰；无灰黑竖条 |

- 二次元 2.1 的合成边界环带色差经调和插值后目检无明显色阶；核心区中尺度能量高于可见天空，是因为生成区包含清晰云朵（真实结构），不再用“越平越好”的阈值判断。
- 由于生成区通常比可见原图更锐，最终羽化宽度取外扩半径的 72%（上限 48px）；用同一张 2.0/2.1 确定性生成图做 21→58px 扫描，43–48px 时 1:1 边界最自然。
- 100% 目检区域：真人中央海水、海平线、白浪带、沙滩颗粒、右臂 / 裙摆边界；动漫中央天空、云底、海平线、海面。公开预览只使用 Pexels 真人样图。

### int8 与 fp16 对照（固定 seed，2.5MP 动漫，LaMa-init 阶段测试）

| 指标 | fp16 UNet | int8 UNet |
| --- | ---: | ---: |
| 生成耗时 | 88.1 s | 90.8 s（+3.1%） |
| UNet 磁盘 | 4897 MiB | **2453 MiB** |
| 峰值分配显存 | 5939 MB | **3463 MB** |
| 输出差异 | — | 平均绝对差 0.75/255，最大 28，PSNR **47.87 dB** |

另在 3MP 正式流水线中实测 int8 峰值显存 3611–3625 MB（PyTorch 已分配量；整卡 `nvidia-smi` 峰值见下文「资源占用实测」）；2.0 fp16 在 2.5MP 时峰值约 5.9 GB。肉眼对比相同 seed 的 fp16 / int8 输出几乎一致。

## 体积优化实测

| 步骤 | 2.0 | 2.1 | 说明 |
| --- | ---: | ---: | --- |
| `runtime/venv` | 8.72 GB | **约 5.3 GB** | 删除 7 个 `nvidia-*`（2.34 GB）、OpenCV（0.12 GB）、torch 的 `.lib`（836 MB）/ `include`（28 MB）/ `__pycache__`（约 155 MB） |
| `runtime/models` | 7.65 GB | **约 5.3 GB** | SDXL UNet fp16 4.78 GB → int8 2.40 GB，删除 fp16 副本；其余模型全部保留 |
| **合计** | **16.37 GB** | **10.52 GB** | −5.85 GB（−35.7%）；插件代码 / 文档 <1 MB |

- 清理后 `torch.testing` 曾因误删导致 `import torch` 失败；已从同版本 torch wheel 恢复并修正 `setup_runtime.ps1`（只删 `.lib` / 头文件，不删 `testing`）。之后 `import torch`、int8 UNet 加载、ONNX Runtime CUDA LaMa 冒烟均通过。
- `scripts/setup_runtime.ps1` 在本机 2.1 runtime 上完整重跑：exit 0，检测到 int8 已存在后跳过量化、模型全部命中缓存、清理完成并报告 10.52 GB；修复了 Windows PowerShell 5.1 下 `pip uninstall` 的 stderr 警告被当成终止错误的问题。
- 清理后首次加载 int8 UNet 约 28.5 s（冷盘）；正式运行中在 11.1–11.5 s 记录为 `sdxlLoadMs`（含 3MP 流水线加载）。
- 不在仓库内：`runtime/`、测试图片、输出目录；运行时由 `setup_runtime.ps1` 下载并本地量化。

## 资源占用实测（2026-12-21）

在一次完整的 **4096×2932 二次元插画 · 高清档（subject=anime）** 运行中，以 1 秒间隔采样 `GlobalMemoryStatusEx`（物理内存 / 提交内存）、`nvidia-smi`（GPU 利用率 / 显存 / 功耗）、磁盘可用空间，并用 `Get-Process` 观测 Python 进程内存。输入为 `_depth-wallpaper-research/v2/samples/cand_anime_7358718.jpg`（与此前 2.1 验证同一张样图）。输出校验 `foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`，运行成功。采样脚本与原始样本位于 `_depth-wallpaper-research/v21/resource_probe.py`、`probe_runs/anime_high_probe/`（本机研究目录，不在仓库内）。

| 指标 | 空闲基线 | 运行峰值 | 备注 |
| --- | ---: | ---: | --- |
| 系统物理内存已用 | 5.8 GB | **15.8 GB / 15.8 GB（100%）** | 最低可用物理内存约 7 MB；16 GB 机器可见 15.8 GB；≥90% 的样本占整次运行的 25.9% |
| 系统提交内存（commit charge） | 13.6 GB | **39.0 GB** | 贴近提交上限（约 39–41 GB）；超出物理内存的部分由页面文件承载 |
| Python 进程峰值工作集 | — | **约 11.8 GB** | `Get-Process PeakWorkingSet64`（BiRefNet 阶段）；进程私有提交最高约 17 GB |
| GPU 利用率（整次运行） | 12% | **平均 44.1%，最高 100%** | 316 个 1 秒样本；中位数 12%；利用率 ≥90% 的样本占 36.7% |
| 显存（`nvidia-smi` 整卡占用） | 948 MB | SDXL **5,464 MB**；ESRGAN **7,801 MB / 8,151 MB** | `meta.sdxlPeakVramMb=3625` 是 PyTorch 已分配量，不含 CUDA 上下文 / 驱动 / 桌面进程 |
| C 盘可用空间 | 145.59 GB | 145.24 GB（−0.35 GB） | 页面文件已分配 23.1 → 23.4 GB（WMI 23605 → 23967 MB）；系统记录的页面文件历史峰值使用约 18.8 GB |
| D 盘可用空间 | 266.11 GB | 266.09 GB（−0.02 GB） | 本次采样输出写到 D 盘（输出目录约 21 MB） |
| 总用时 | — | 344.5 s（5 分 44 秒） | 同图此前为 298.4 s（4 分 58 秒）；本次 SDXL 加载 26.5 s（此前 11.5 s）、生成 131.9 s（此前 107.3 s），属运行间波动 |

### 分阶段采样

| 阶段 | 时长 | GPU 平均 / 最大 | `nvidia-smi` 显存峰值 | 系统物理内存峰值 | 系统提交内存峰值 | 说明 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 启动 / 读图 / 类型判断 | ~7.5 s | 11.6% / 12% | 964 MB | 6.23 GB | 15.9 GB | 桌面基线约 12% GPU、0.95 GB 显存 |
| **BiRefNet HR 2048 抠图（CPU）** | 105.4 s | **10.7% / 12%** | 963 MB | **15.79 GB** | **39.0 GB** | **内存峰值来源**；GPU 基本空闲 |
| ISNet 主体过滤 | 1.2 s | 11.5% / 12% | 939 MB | 4.59 GB | 16.5 GB | 二次元高清专用 |
| 干净引导 | ~0.7 s | 12% / 12% | 936 MB | 4.27 GB | 16.1 GB | |
| SDXL 加载（含 int8 UNet） | 25.7 s | 15.2% / 25% | 950 MB | 6.03 GB | 19.8 GB | 本次加载 26.5 s（此前 11.5–13.6 s，受磁盘缓存 / 负载影响） |
| **SDXL 3MP / 28 步生成** | 130.9 s | **86.1% / 100%** | **5,464 MB** | 10.80 GB | 24.3 GB | 含约 29 s 提示词编码 / 初始准备（GPU 低）；去噪步大多 100% |
| **Real-ESRGAN ×2 → 12MP（CUDA）** | 66.7 s | 32.8% / 100% | **7,801 MB** | **15.78 GB** | **39.0 GB** | 前约 30 s 加载 ONNX session（GPU 低、显存先升到 7.5 GB）；随后推理 100%；系统内存与提交内存也接近上限 |
| 调和 / 合成 / 保存 / 校验 | 5.4 s | 14.0% / 14% | 487 MB | 8.36 GB | 23.8 GB | CPU 为主；写 PNG / ZIP |
| 任务结束后 | — | 14% | 405 MB | 5.5 GB（恢复） | 13.5 GB（恢复） | Python 进程退出，内存释放，无需重启 |

> 阶段时间来自流水线 stdout 进度事件，与 `meta.json` 一致：`matteMs=103184`、`sdxlLoadMs=26498`、`sdxlGenMs=131894`、`upscaleMs=67371`、`harmonizeMs=1875`、`totalMs=344481`。显存峰值是 `nvidia-smi memory.used` 的整卡值（含桌面 / DSH 约 0.95 GB），所以比 `sdxlPeakVramMb` 大；`sdxlPeakVramMb` 只覆盖 SDXL 生成阶段。该轮 4096×2932 大图是显存压力最大的情形；较小的图（如 1280×2560，生成 896×1792 → ESRGAN 1792×3584，约 6.4MP）显存 / 内存峰值会低一些，但未单独采样。

### 结论

- 内存峰值主要来自 **高清档 BiRefNet HR 2048 在 CPU 上的抠图**，不是 SDXL；该阶段 GPU 空闲，因此整次运行 GPU 平均利用率被拉低到 44%。
- SDXL 去噪阶段 GPU 持续 100%；ESRGAN 推理阶段也达到 100%。GPU “占用率不高”通常是因为看到的是抠图阶段，或任务管理器默认显示的是 3D 引擎而非 CUDA 引擎，并不表示 GPU 没参与。
- 8 GB 显存是本机实测最低配置：SDXL 阶段整卡约 5.5 GB，但 4096×2932 的 ESRGAN 阶段达到 **7.8 / 8.15 GB**，接近占满但正常完成。此前文档只记录 SDXL 的 3.6 GB，现已在 README 与插件文案中同时写明两个阶段。
- 物理内存 15.8 / 15.8 GB、提交内存 39 GB，说明 16 GB 内存虽然“能跑”，但已没有余量；页面文件被大量使用，C 盘占用上涨主要来自 `C:\pagefile.sys`（测试前已分配 23.1 GB，测试后 23.4 GB；系统历史峰值使用约 18.8 GB）。**32 GB 内存 / 12 GB 以上显存**用于大图或多任务会更从容（未实测）。
- 任务结束后物理内存由 15.8 GB 回落到 5.5 GB，未发现内存泄漏；页面文件已分配空间可能延后回收，这是 Windows 自动管理虚拟内存的行为。

## 接口与界面验证

- **HTTP API 端到端**（`http_api_test_v21.mjs`，将插件 handler 挂到本地随机端口）：
  - `GET /api/health` → 200，`ok=true`、`capabilities.generative=true`、`models.sdxl=true`、`models.sdxlUnetInt8=true`、`models.sdxlUnetFp16=false`；
  - `POST /api/jobs?filename=api-test.jpg&quality=fast&subject=auto&prompt=海边、蓝天、海浪` → 202；
  - 轮询至完成（161 s），结果 `version=2.1.0`、`subject=real`、`backgroundEngine=generative`、`inpaintPrecision=int8`、`upscaler=Real-ESRGAN x2（CUDA）`、`guide.method=row-interpolation`、`harmonize.method=harmonic-laplace`；
  - `GET /api/jobs`、三个 `asset/*`、`download/zip`、`download/foreground` 均 200；ZIP 头 `PK`；
  - 第二个任务 `POST /api/jobs/:id/cancel` → 200 `cancelled=true`，最终任务 404 / cancelled 并清理；
  - **PASSED**。
- **health 修正回归**：2.0 的 health 用“>50MB”判断 classifier（16MB）与 esrgan（35MB），始终为 false；2.1 改为 `existsFile` 后实测 `classifier=true`、`esrgan=true`。
- **Client 非视觉 smoke test**：模块可加载；注册 `conversation.composer.dock`、`shell.overlay`、`settings.section` 与 locale；**PASSED**。
- **Host 工具**：`depth_wallpaper` 注册成功；参数与 2.0 完全兼容（新增无必填项）。2.1 的本轮运行使用与工具相同的 `startJob` / Python 流水线经 HTTP 端到端验证；2.0 阶段已实际调用过 `depth_wallpaper` 工具。
- **UI 截图级验收**：**未完成**。执行环境禁用了审批，Computer Use 访问 DSH 窗口的申请超时，因此没有自动截图来验证像素布局、深 / 浅主题对比度和触屏手感。若界面有显示问题，请先刷新页面 / 重开 DSH，并提交截图或 issue。

## 安全设置核查（2026-12-21）

通过 GitHub REST API（维护者账号 `Alan839618`）检查仓库 `Alan839618/dsh-depth-wallpaper` 的安全与反馈配置：

| 项目 | 检查前 | 处理后 |
| --- | --- | --- |
| Secret Scanning | ✅ enabled | ✅ enabled |
| Secret Scanning Push Protection | ✅ enabled | ✅ enabled |
| Dependabot alerts | ❌ disabled（`/vulnerability-alerts` 404） | ✅ enabled（PUT 204；`/dependabot/alerts` 200，当前 0 条） |
| Dependabot security updates | ❌ disabled | ✅ enabled |
| Secret Scanning non-provider patterns | ❌ disabled | ⚠️ 仍为 disabled：PATCH 返回 200 但状态未变，当前账号 / 仓库类型无法通过 API 开启 |
| Secret Scanning validity checks | ❌ disabled | ⚠️ 仍为 disabled：同上 |
| Code Scanning（CodeQL 默认配置） | ❌ not-configured | ✅ configured（自动识别 javascript / typescript / python，weekly；首次 **CodeQL Setup** 运行成功，JS/TS 与 Python 分析均 0 条告警，见 [run 50760741765](https://github.com/Alan839618/dsh-depth-wallpaper/actions/runs/50760741765)） |
| Private Vulnerability Reporting | ❌ disabled | ✅ enabled（PUT 204；GET `enabled=true`） |
| Discussions | ❌ disabled | ✅ enabled |
| `main` 分支保护 | ❌ 无 ruleset / protection（404） | ✅ 规则集 `Protect main branch`（id 30102351）：block deletion、non-fast-forward、required linear history |
| Release tags 保护 | ❌ 无 | ✅ 规则集 `Protect release tags`（id 30102357）：`refs/tags/v*` block deletion、non-fast-forward |
| Actions 默认 `GITHUB_TOKEN` 权限 | ✅ read（已最小权限） | ✅ read；未授予创建 / 批准 PR 权限 |
| 协作者 / Deploy keys / Webhooks | 仅 `Alan839618`；无 deploy key | 保持 |

- **反馈路径**：README 顶部与「反馈与安全」章节、插件弹窗 / 设置页底部「反馈问题」链接、GitHub Issue Forms（Bug / Feature）与 Discussions、Security 私密报告入口；新增 `SECURITY.md` 说明支持版本、报告范围与隐私要求。
- **未能在仓库级开启 / 需账号级确认**：Secret Scanning 的 non-provider patterns 与 validity checks（见上）；账号双因素认证（2FA）属于账号设置，仓库 API 无法检查，建议维护者在 GitHub 账号 Settings → Password and authentication 中确认已开启。
- **后续可加强的代码 / 供应链项**：模型下载当前为 HTTPS + 文件大小阈值，没有固定 SHA-256 清单校验；如需要可加 `models.sha256` 清单并在 `setup_runtime.ps1` 下载后校验（7GB 级哈希约需数十秒）。Dependabot version updates 需要依赖清单（当前 Python 依赖由 setup 脚本直接安装、无 requirements.txt），未额外引入。
- 本次仅开启上述仓库设置与文档 / 反馈入口，没有修改模型权重、运行时依赖版本或用户数据。

## 复现方式

1. 按 `README.md` 安装并完成 `scripts/setup_runtime.ps1`；确认 `runtime/models/sdxl-inpaint/unet-int8/diffusion_pytorch_model.safetensors` 存在，`unet/` 已删除。
2. 用任意含人物的照片 / 二次元插画：
   ```powershell
   dsh-depth-wallpaper  # 在 DSH 中使用入口，或
   depth_wallpaper(image="D:\你的图片.jpg", quality="high")
   ```
3. 检查 `meta.json` 中的 `version`、`inpaintPrecision`、`inpaintSize`、`upscaler`、`guide`、`harmonize`、`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0` 与 `outsidePixelsUnchanged`。
4. 重新运行 2.1 的测试脚本（本机研究目录，不在仓库内）：`http_api_test_v21.mjs`、`client_smoke.cjs`；语法检查：`node --check index.js client.js`、`python -m py_compile scripts/pipeline.py scripts/quantize_sdxl.py scripts/download_parallel.py scripts/fetch_sdxl.py`。

## 已知限制

- 背景始终是生成式推断，不是真实找回；2.1 显著提高了清晰度并去除了 2.0 的主要伪影，但不能保证每个场景都“像原图”。
- 2.1 的 12MP 原生级细节覆盖上限约 12MP；更大的图会先得到约 10–12MP 细节再放大。
- 二次元使用通用 SDXL Inpainting 0.1，不是动漫专用模型；可能生成与手绘笔触不同的云 / 浪，但已无 2.0 的灰黑竖条和人形暗影。
- 8 GB 显存与 16 GB 内存是本机实测的最低配置：8 GB 显存能跑，但 12MP 级大图的 ESRGAN 上采样会接近占满；16 GB 内存可运行但会接近占满并大量使用页面文件。更小显存 / 更低内存 / 更大配置均未系统验证。CPU-only 仅支持 LaMa 兼容模式。
- 未做自动 UI 截图验收；请结合 `docs/preview.png`、100% 裁剪与实际界面检查。

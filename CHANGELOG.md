# Changelog

## 2.5.0 — 2026-12-28

### Changed

- **运行内存优化（不新增功能 / 模型，输出与 2.4.2 逐字节一致）**：2.5.0 只做资源优化。
  - **BiRefNet 低内存 ONNX Runtime 会话**：高清 / 快速 BiRefNet 的 CPU 会话关闭 `enable_cpu_mem_arena`、`enable_mem_pattern`、`enable_mem_reuse`，并启用 `ExecutionMode.ORT_PARALLEL`。2048×2048 隔离测试：峰值 RSS **11,854.8 → 8,303.2 MB**、峰值提交 **24,185.3 → 9,373.7 MB**，单次推理 106.5 → 95.0 秒；8-bit alpha 逐字节一致。
  - **延迟加载 torch / CUDA**：模块 import 时不再 `ort.preload_dlls`；`_torch_ready` 只用 `find_spec`，`_cuda_ready` 改用 NVIDIA 驱动（`nvcuda.dll`）轻量探测。CPU 抠图阶段不再常驻 torch / CUDA DLL；只在 SDXL 加载或 ONNX CUDA session 真正需要时加载。
  - **Real-ESRGAN CUDA 分配策略收紧**：provider 改用 `arena_extend_strategy=kSameAsRequested`、`cudnn_conv_algo_search=HEURISTIC`、`cudnn_conv_use_max_workspace=0`（与 LaMa 一致）。隔离测试：峰值 RSS **2,976.0 → 1,769.6 MB**、提交 **10,997.5 → 8,060.3 MB**，上采样像素逐字节一致。
  - **立即释放 session**：`run_birefnet` / `run_isnet_anime` 在 `sess.run()` 后立刻 `del sess; gc.collect()`，不与会话后的全分辨率数组重叠。
- **完整高清二次元 E2E（1280×2560 用户样图，`quality=high`、`subject=anime`、无背景描述；本轮同机同图重跑 2.4.2 作为对照）**：
  - worker 峰值工作集 **12,069.9 → 8,923.9 MB（−26.1%）**；峰值提交 **43,021.9 → 15,586.7 MB（−63.8%）**；峰值阶段从 matte 变为 detail（ESRGAN）；
  - `totalMs` **854,277 → 637,854**（14 分 14 秒 → **10 分 38 秒**）；wall 859.7 → 640.4 秒（14 分 20 秒 → **10 分 40 秒**）；`matteMs` 672,083 → 498,278；
  - `foreground.png` / `background.png` 与 2.4.2 **SHA-256 逐字节相同**；`personCoverage=0.48092`、`maskCoverage=0.62946`、`foregroundAlpha=51.4 / 0.9 / 47.7`、`sdxlPeakVramMb=3193`、`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`、`outsidePixelsUnchanged=1214189` 全部不变。
- **存储优化（保留全部模型与功能）**：
  - 运行时逻辑大小 **10.93 → 10.54 GiB**（−0.39 GiB）：清理 `__pycache__`、scipy / sympy / networkx 等测试目录（**保留 torch/testing 与整个 numpy**；numpy.testing 依赖 `numpy._core.tests._natype`，初版误删已修复）、`torch/bin`、`torch/share`、numpy 构建头文件、onnxruntime 未使用的工具 / TensorRT 组件、未使用的 sentencepiece、torch/lib 中 4 个无引用 DLL（`cusolverMg64_11.dll`、`curand64_10.dll`、`nvrtc64_120_0.alt.dll`、`cufftw64_11.dll`）与模型示例 / Hub 元数据；
  - 对 `runtime\venv` 内 DLL / EXE / PYD 启用 **NTFS WOF/LZX 透明压缩**（`compact /c /exe`，约 1.44 GiB）：本机实际磁盘占用 **10.93 → 9.09 GiB**（−1.84 GiB，−16.8%；venv 实际 5.31 → 3.48 GiB，models 5.62 GiB 不变）；
  - `scripts/setup_runtime.ps1` 新增 `-NoCompress`（关闭压缩）与 `-MaintenanceOnly`（只清理 / 压缩，不联网）；
  - 修正 `-ForceModelDownload`：已有 int8 UNet 时不再重拉约 4.9 GB fp16 UNet；`download_parallel.py` 失败清理 `.part`，`quantize_sdxl.py` 失败清理 `unet-int8.tmp`，`fetch_sdxl.py` 首次安装跳过示例文件；
  - setup 脚本加 UTF-8 BOM，Windows PowerShell 5.1 可直接 `-File` 运行；pip 安装加 `--no-compile`。
- **版本、兼容性与文案**：`package.json`、`index.js`、`client.js`、`locale/{zh,en}.json`、`meta.version`、ZIP `使用说明.txt`、Bug 模板与 README / CHANGELOG / VERIFICATION / THIRD_PARTY 同步到 2.5.0；界面资源提示改为新的内存 / 磁盘数字，二次元精修预计耗时改为约 10–12 分钟。
  - **兼容 DSH 0.4.0-rc.1**：`package.json` 的 `engines.dsh` 从 `^0.3.0-rc.4` 改为 `^0.3.0-rc.4 || ^0.4.0-rc.1`。本机 DSH 已升级到 0.4.0-rc.1；2.4.2 原 engines 会被判定 `incompatible-version` 而无法加载（重载时先暴露了该问题），修正后 bundle 正常启用，`depth_wallpaper` 工具与两个客户端 slot 均 active。

### Verification

- 单元 / 回归：`test_anime_enhancements.py` **68 项**、`test_costume_rescue.py` **24 项**、`test_alpha_contract.py`（2.5.0 版本）**58 项**通过；`node --check index.js client.js`、locale key parity、`client_smoke`、CSS 检查、UI probe **64 项**、历史管理 API **47 项**通过。
- 清理 / 压缩后的运行时：`import torch / diffusers / transformers / accelerate / optimum.quanto`、`pip check`、CUDA conv / matmul、pipeline `--help` 均通过；快速档真人 E2E（2048×1365）峰值 5,726.9 MB WS / 14,853.8 MB 提交，输出与清理前逐字节一致；classic LaMa CUDA 路径通过。
- 存储实测：NTFS 实际 10.93 → **9.09 GiB**（逻辑 10.54 GiB）；清理后无 `.part` / `.tmp` / `__pycache__` 残留（正常运行时设 `PYTHONDONTWRITEBYTECODE=1`）。

### Known limits

- 2.5.0 不改变任何抠图 / 背景算法与模型精度；BiRefNet 的 2048² CPU 推理仍需要约 8.72 GB 工作集，16 GB 机器上同时运行其他重负载程序仍可能吃紧。
- 高清二次元仍需约 10–12 分钟（本轮 10 分 38 秒）；快速档约 2.5–4 分钟；大图 ESRGAN 的整卡显存仍可能接近 8 GB。
- NTFS 压缩只对 `runtime\venv` 内 DLL / EXE / PYD 生效；非 NTFS 卷或文件被占用时脚本会跳过压缩并继续。压缩后文件带只读属性；如需手动升级依赖，先 `compact /u /s:runtime\venv` 或使用 `-NoCompress` 重装。
- 未采用删除 NVRTC 三件套（约 89 MB，保留 cuDNN / cuBLAS 运行时编译能力）；未对模型权重做额外有损量化或压缩。
- 未新增界面截图级验收；重载后以工具描述 / slot 状态、UI probe 与历史 API 测试为准。

## 2.4.2 — 2026-12-26

### Added

- **二次元头发 / 衣角 / 服饰 / 饰品增强（高清档）**：在 2.4.1 的整块颜色审查之后新增三步只加不擦的后处理（真人 / 快速档不受影响，不新增模型）：
  - **发丝裁框（`_plan_anime_hair_crop` + `_plan_anime_hair_crop_legacy` + `_plan_anime_hair_center_guard_x`）**：旧版只有贴着主体 bbox 最右侧取 0.61×短边（上限 1024）的框，在宽图 / 横图上会偏到一侧；2.4.2 **保留旧右对齐框**，再加一个按主体顶部 22% 区域中位 x 居中、放大到 0.66×短边（上限 1536）的新框，两框都跑 BiRefNet HR 后取并集。实测在 1280×2560 样图上只替换成居中框会把右侧头发 / 发饰裁掉（refine 覆盖率 33.22% → 32.61%，右侧头发区域少 18,005px），因此改为双框并行保留旧覆盖；又因居中框会看到左肩旁的枝干 / 沙发（实测多出 4,375px 背景，x 254–372, y 797–1195），用 `hairCenterGuardX`（头发冠部 15% bbox ±0.15×短边）限制居中框的贡献，旧框不受限制。
  - **同色衣摆 / 拖尾延展（`extend_anime_hem`）**：从人物下半身已抠区域学习主色 hue（只取出现最多的 1–2 个色相区间），只吸纳下半身（质心在主体高度 78% 以下）、与当前 alpha 2px 内相接、中位饱和度 ≥0.30、中位 Luma 0.08–0.82、面积 1000px~7% 画面的同色块；预检 >10% / 补洞后 >11% 放弃，填 ≤3000px 小孔，1px 高斯后与原 alpha 取 max。用于深色长裙拖尾、铺地衣摆等 2.4.1 浅色补全覆盖不到的区域。
  - **下摆流苏 / 珠串 / 细长挂饰回收（`rescue_anime_ornaments`）**：针对 ISNet 对白色流苏接近 0 响应的情况，取下半身竖直细长（高≥40px、高宽比≥1.8、面积 500–20000px、离主体 ≤ `clamp(7%短边,48,160)px`）、中位亮度 ≥0.65 / 中位饱和度 ≤0.18 的亮块；再串上 12px 内 80–600px 的珠子 / 连接件，局部闭运算桥接细缝；总新增 ≤2%。
- **开关与诊断**：`--no-hem-extension`、`--no-ornament-rescue`；`meta.json` 新增 `animeHemExtension`（`hueBins`、`acceptedComponents`、`acceptedBoxes`、`addedCoverage`、`filledHolePixels` 等）与 `animeOrnamentRescue`（`seeds`、`seedCount`、`keptPixels`、`addedCoverage` 等）；`matteModel` 会追加 `同色衣摆延展`、`流苏 / 垂饰回收`。

### Changed

- **版本与文案升至 2.4.2**：`package.json`、`/api`、`meta.json`、ZIP 说明、弹窗 / 徽标文案、插件管理器 locale 描述、`depth_wallpaper` 工具说明、README / CHANGELOG / VERIFICATION / THIRD_PARTY / issue 模板与 setup 注释同步；不新增模型，运行时仍约 10.93 GB。
- **研究评估（未采用）**：试用了动漫特化的 ToonOut（BiRefNet 微调 ONNX，470MB）；在用户 1280×2560 复杂插图上 raw square 覆盖率 84.65%、letterbox 98.88%，局部裁剪同样明显过检，因此不纳入、不改安装脚本 / 第三方模型清单。

### Verification

- `_depth-wallpaper-research/v242/test_anime_enhancements.py`：**68 项通过**。合成用例：下半身同色衣摆延展并拒绝暖色 / 上半身同色靠垫、超大背景触发面积保护、灰度图无主色不改动、色相跨 0°/360°（350°→10°）仍命中；竖直流苏 + 80–600px 珠子链回收，横向 / 上半身 / 大亮块拒绝；发丝裁框（新居中框 + 2.4.1 右对齐 legacy 框 + 居中框保护带 + 极小画布越界夹取）精确断言；真实用户样图（缓存 2.4.1 refine 输出）：`hueBins=[180–200,200–220]`、候选 233 / 接受 3、+8.09pp、填洞 3,953；流苏 3 seeds / kept 5,400px / +0.20pp；总覆盖率 **39.74% → 48.03%**；右上窗帘 / 花枝 0 新增；样图 B / C 均不触发、alpha 字节不变。
- `_depth-wallpaper-research/v241/test_costume_rescue.py`：**24 项通过**（`rescue_anime_costume` 未改动，回归保持；样图 A +6.52pp、B +0.15pp、C 不触发）。
- `_depth-wallpaper-research/v242/test_alpha_contract.py`：**58 项通过**——2.4.2 输出为 RGBA PNG、alpha 0..255；`foregroundAlpha` 全透明 51.4% / 半透明 0.9% / 不透明 47.7% 与 PNG 实测一致；单文件与 ZIP 内 `foreground.png` 字节一致；透明区合成到洋红 / 绿 / 深色底不产生白色蒙层；2.4.1 stage2 / stage3 实心像素零损失；人物层 RGB / 遮罩外背景（1,214,189 像素）最大差均为 0；`meta.version=2.4.2`、新诊断字段与 ZIP 2.4.2 使用说明齐备。
- **2.4.2 高清端到端**（用户 1280×2560，`quality=high`、`subject=anime`、未写背景描述）：`meta.version=2.4.2`；**12 分 30 秒**（`totalMs=749755`；`matteMs=595187`，refine 478.6s，多了一趟居中发丝框）；人物覆盖率 **39.74% → 48.09%**（`personCoverage=0.48092`，+8.35pp）；`maskCoverage=0.62946`（2.4.1 为 0.54215）；`foregroundAlpha` 51.4 / 0.9 / 47.7；`sdxlGenMs=78975`、`upscaleMs=49180`、`harmonizeMs=3666`、`inpaintMs=144611`、`inpaintSize=[896,1792]`、`sdxlPeakVramMb=3193`；`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`、`outsidePixelsUnchanged=1214189`。E2E 长裙拖尾 ROI 0→82.8%、右侧流苏 0→62.2%、珠子 0→61.1%、右上窗帘 / 花枝 0 新增；顶部枝干区仅 +22px、左上靠垫 +534px（保护带后少量门控残留）；发丝区域 lost=0。`e2e_preview.jpg` 四联图已保存；背景仍由 SDXL 推断，不作质量提升声明。
- 客户端 / 回归：`node --check index.js client.js`、`py_compile`、JSON 解析通过；locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）通过；UI probe **64 项通过**；2.3 历史管理 API **47 项通过**。

### Known limits

- 三项增强仍是启发式后处理，不是新模型：同色衣摆若与背景大件同色且相连可能带入同色背景；垂饰回收只针对**下半身**的竖直浅色细长块（有意排除上半身窗帘 / 花枝的细长亮块），不是所有头饰 / 手持饰品都能补全；发丝裁框只改变局部重抠范围，仍依赖 BiRefNet 识别。极细的透明飘带 / 发丝 / 长刀仍可能漏抠；与人物同色、低饱和的浅色道具仍可能被带入。需要严格边界时可用 `--no-costume-rescue`、`--no-hem-extension`、`--no-ornament-rescue` 分别关闭。
- 手机端透明 PNG 仍必须保持原始 `.png`；经相册二次保存、微信 / QQ 以“图片”发送或转 JPG 后变成白底属于转码问题，插件无法从已丢失的 alpha 恢复。

## 2.4.1 — 2026-12-23

### Fixed

- **2.4.0 的二次元服饰 / 饰品补全误吞背景（用户实测反馈）**：2.4.0 的 `rescue_anime_costume()` 只用像素级规则（ISNet > 0.45、距离 ≤ 0.17×短边、Luma ≥ 150 或 Saturation ≤ 0.30），在用户 1280×2560 二次元插画上把与人物相接的沙发靠垫、枝干、青绿色器皿也并入人物层。人物覆盖率从 33.22% 膨胀到 42.71%，新增的 9.50 个百分点中大半是背景块，导致用户仍要拿人物层去第三方工具去背景 / 转格式。
- **改为候选连通块级整块颜色审查**：先按原像素规则找候选块，再要求：块面积 ≥ 150px、中位 Luma ≥ 145、中位饱和度 ≤ 0.17，且位于主体 2px 内，整块才纳入；黄褐枝干、绿色沙发靠垫、青绿色器皿等被整块拒绝（不保留边缘碎屑）。用户样图 331 个候选块中只保留 6 个、拒绝 325 个（97,317 候选像素），覆盖率 **33.22% → 39.74%**（+6.52pp），不再是 42.71%；顶部枝干区域、底部地面均未新增。补全上限由画面 20% 收紧到 **8%**。
- **“下载原始 PNG，别用截图”提示补强**：界面人物层卡片、插件描述、README / locale 文案明确：请点「下载人物层 PNG」，不要把预览截图或相册另存图拿来用；继续保留单文件与 ZIP 内 `foreground.png` 的 RGBA / alpha 硬校验与透明占比显示。文件本身是 RGBA 透明 PNG，2.4.1 修复的是蒙版把背景并入前景的问题。

### Changed

- **版本与文案升至 2.4.1**：`package.json`、`/api`（`version: "2.4.1"`）、`meta.json`（`version: "2.4.1"`）、ZIP 说明、弹窗 / 徽标文案、插件管理器 locale 描述、`depth_wallpaper` 工具说明、README / CHANGELOG / VERIFICATION / THIRD_PARTY / issue 模板同步；不新增模型，运行时仍约 10.93 GB。
- **`scripts/pipeline.py`**：`rescue_anime_costume()` 增加整块颜色过滤与诊断字段 `candidateComponents` / `keptComponents` / `rejectedComponents` / `rejectedCandidatePixels` / `componentMinPixels` / `componentMedianLumaMin` / `componentMedianSatMax` / `maxAddedCoverage`；`meta.json` 的 `animeCostumeRescue` 会记录这些值。
- **README / 验证记录**：把 2.4.0 的“42.7% / 白色纱摆全部补全”结论更正为 2.4.1 的保守结果，并保留 2.4.0 的问题记录供追溯。

### Verification

- `_depth-wallpaper-research/v241/test_costume_rescue.py`：**24 项通过**。合成用例：浅色衣料加入、浅色但高饱和道具整块拒绝、>8% 异常扩张回退、空 ISNet 不改动、原 alpha 无损失；真实用户样图 A：+6.52pp、右侧白纱 51.8%→70.0%、顶部枝干与地面不新增、原实心像素零损失；样图 B：+0.15pp、天空未吞；样图 C：+0.05pp（低于阈值，未应用），无 alpha 损失。
- `_depth-wallpaper-research/v241/test_alpha_contract.py`：**39 项通过**——2.4.1 端到端输出为 RGBA；alpha 0..255；`foregroundAlpha` 全透明 59.7% / 半透明 0.9% / 不透明 39.4% 与 PNG 实测一致；单文件与 ZIP 内 `foreground.png` 字节一致；透明区合成到洋红 / 绿 / 深色底不产生白色蒙层；2.3 基线实心像素零损失；人物层 RGB 与遮罩外背景最大差 0；ZIP 使用说明包含 2.4.1 文案。
- **2.4.1 高清端到端**（1280×2560 用户样图，`quality=high`、`subject=anime`、未写背景描述）：`meta.version=2.4.1`；人物覆盖率 **33.22% → 39.74%**；`maskCoverage=0.54215`（2.4.0 为 0.58124）；`foregroundAlpha` 59.7 / 0.9 / 39.4；`matteMs=448155`；`totalMs=610006`（10 分 10 秒）；`sdxlGenMs=69455`、`upscaleMs=45336`、`inpaintSize=[896,1792]`、`sdxlPeakVramMb=3193`；`foregroundRgbMaxDiff=0`、`backgroundOutsideMaxDiff=0`、`outsidePixelsUnchanged=1500288`。
- 客户端 / 回归：`node --check index.js client.js`、`py_compile`、JSON 解析通过；locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）通过；UI probe **64 项通过**；2.3 历史管理 API **47 项通过**。`docs/VERIFICATION.md` 记录了 2.4.0 问题记录与 2.4.1 修复后的分区数据。

### Known limits

- 仍是启发式后处理，不是新模型；与人物同色、低饱和的浅色道具仍可能被整块带入；极细的透明飘带、发丝、长刀仍可能漏抠。需要严格边界时用 `--no-costume-rescue` 关闭（回到 2.3 的抠图结果）。
- 手机端透明 PNG 必须保持原始 `.png`；经相册二次保存、微信 / QQ 以“图片”发送或转 JPG 后变成白底属于转码问题，插件无法从已丢失的 alpha 恢复。

## 2.4.0 — 2026-12-22

> ⚠️ 2.4.0 的【服饰 / 饰品补全】在用户实际样图上误吞沙发靠垫、枝干等背景，已被 **2.4.1** 的整块颜色审查方案取代；以下保留 2.4.0 的原始发布记录。

### Added

- **二次元服饰 / 饰品补全（高清档）**：在 2.2 / 2.3 的局部二次抠图之后新增 `rescue_anime_costume()` 后处理：把紧贴人物、ISNet 置信度 > 0.45、距当前 alpha ≤ 0.17×短边（上限 320px）、且颜色偏浅（Luma ≥ 150）或低饱和（Saturation ≤ 0.30）的漏抠区域并入 alpha（白色衣带、纱摆、花饰、流苏等）；只填内部小孔（≤ 2500px），1px 高斯柔化后与原 alpha 取最大值，**只加不擦**；总扩张超过画面 20% 时放弃。1280×2560 二次元样图上人物覆盖率 **33.22% → 42.71%**（+9.5 个百分点）；新增 `--no-costume-rescue` 可关闭；`meta.json` 记录 `animeCostumeRescue`。
- **透明通道双层校验**：输出校验要求人物层必须是 `RGBA`；保存后重新打开 `foreground.png` 与 **ZIP 内的 `foreground.png`** 再验透明通道（RGBA、alpha 0..255 且含全透明像素）；`meta.json` 新增 `foregroundAlpha`（`mode`、`transparentPct`、`semiPct`、`opaquePct`、`verified`）。
- **界面透明展示**：人物层卡片显示「透明通道已校验：全透明 x% · 半透明边缘 y% · 不透明 z%」与白底说明；棋盘格改为固定的高对比中性色 `#e6e9ef` / `#c3c9d4`，避免主题色过浅时看起来像白底；中英文案同步。
- **ZIP《使用说明》**：新增「透明通道说明（重要）」：`alpha=0`、不是白底、查看器垫白底、ZIP 作为文件传输、文件管理解压、主题「插入壁纸 → 上层 / 前景壁纸」用文件管理选择 PNG，以及相册二次保存 / 微信图片压缩 / JPG 会丢 alpha 的提醒。

### Changed

- **版本与文案升至 2.4**：`package.json`、`/api` 根（`version: "2.4.0"`）、`meta.json`、ZIP 说明、弹窗副标题 / 介绍 / 徽标、插件管理器 locale 描述、`depth_wallpaper` 工具说明、README / CHANGELOG / VERIFICATION / THIRD_PARTY / SECURITY / setup 脚本 / bug 模板同步。2.4 不新增模型，完整运行时约 10.93 GB（本机实测 `venv` 约 5.3 GB、`models` 约 5.62 GB）。
- **`scripts/pipeline.py`**：新增 `rescue_anime_costume()` 与 `--no-costume-rescue`；`matteModel` 追加「+ 服饰 / 饰品补全」；`meta` 增加 `animeCostumeRescue` / `foregroundAlpha`；ZIP 说明与版本号更新。
- **README 重写**：介绍只对比 **2.4 与上一版 2.3**；删除 2.0 / 2.1 / 2.2 多代升级对比表与旧运行时体积对比，改为一节当前功能 + 一张 2.4 更新表；`docs/preview.png` 换为 2.4 真人样图（原图 / 棋盘格人物层 / 场景层 / 合成）；历史细节保留在 CHANGELOG / VERIFICATION。
- **`client.js`**：人物层结果卡片增加透明占比与白底提示；棋盘格高对比化；新增 `/` 更新 2.4 文案（新增 `fgAlphaStats` / `fgAlphaHint` 两个中英 key）。

### Fixed

- **二次元服饰 / 饰品随人物一起抠出**：针对白色纱摆、花饰、流苏、衣带被漏在背景层的问题，新增服饰 / 饰品补全；在用户 1280×2560 二次元样图上，右侧大面积白纱、其上的花饰与部分流苏进入前景层，背景清理遮罩随之扩大（`maskCoverage` 约 0.51 → 0.58），SDXL 会重画这些位置。
- **人物层"白底"问题**：核查用户 2.2 输出的 `foreground.png` 本身为 RGBA（全透明 66.3% / 半透明边缘 8.2% / 不透明 25.5%），alpha=0 区平均 RGB 为原图背景色而非白色；手机上看到白底 / 覆盖背景来自查看器垫底或传输 / 相册 / 微信图片把 PNG 转成 JPG。2.4 仍对单文件与 ZIP 内副本做硬校验，并在界面、ZIP 说明与 README 明确可见的透明占比、棋盘格预览和正确的手机端传输 / 选择方式；同时把界面棋盘格改成不随主题变白的固定高对比色。

### Verification

- `test_costume_rescue.py`：**19 项通过**（合成用例：浅色衣料被加入、深色饱和道具被排除、>20% 异常扩张回退、空 ISNet 不改动；真实样图 A：+9.50pp、右纱摆新增 18.3pp、无 alpha 损失、顶部背景 / 地面未增加；样图 B：仅 +0.25pp、天空未吞入；样图 C：+0.06pp）。
- **2.4 端到端（1280×2560 二次元、高清档）**：`matteModel` 含「局部二次抠图 / 等比构图复核 + 服饰 / 饰品补全」；人物覆盖率 33.22% → 42.71%；`foregroundAlpha` 与 PNG 实际占比一致；单文件与 ZIP 内 `foreground.png` 均为 RGBA 且字节一致；合成到任意底色时 alpha=0 处完全透出底色；旧 alpha 无任何实心像素变透明；人物层 RGB 与遮罩外背景最大差 0。
- 客户端：`node --check`、locale key parity（zh/en 各 118 key、静态 `t()` 116 key 全部有定义）、`client_smoke`、CSS 类检查（120 个 `dw-` 类全部有样式）通过；2.3 历史管理 API（47 项）与 UI probe 回归见 `docs/VERIFICATION.md`。
- **限制**：极细的透明飘带 / 发丝 / 长刀仍可能漏抠；浅色道具（玩偶 / 靠垫 / 花瓣）可能被一并带入；可用 `--no-costume-rescue` 关闭。CUA 界面截图级验收仍未完成（权限限制），界面逻辑由客户端探针与代码检查覆盖。

### Known limits

- 服饰 / 饰品补全是启发式后处理，不是新模型；对浅色、低饱和、紧贴人物的衣料 / 饰品更有效；深色 / 高饱和的衣物、极细的透明飘带可能仍漏。
- 总扩张超过画面 20% 会自动放弃（避免吞背景），此时不会产生 2.4 的补全效果。
- 手机端透明 PNG 必须保持原始 `.png`；经相册二次保存、微信 / QQ 以“图片”发送或转 JPG 后变成白底属于转码问题，插件无法从已丢失的 alpha 恢复。

## 2.3.0 — 2026-12-21

### Added

- **最近生成 · 按时间排序**：列表标题右侧新增「最新在前 / 最早在前」分段按钮，按任务 `createdAt` 排序（同一时间按任务 id 稳定排序）；选择保存在本机 `localStorage`（key `depth-wallpaper.history-sort`）。
- **最近生成 · 加载更多与总数**：`GET /api/jobs` 新增 `sort=newest|oldest`、`limit`、`offset` 参数，返回 `{ jobs, total, offset, limit, sort, active }`；无参数调用保持 2.2 的默认行为（最新在前、`historyLimit` 条）。`historyLimit`（默认 12，1–50）成为首屏条数，标题旁显示总条数，可点「加载更多」按批继续读取；单次最多返回 2000 条。
- **最近生成 · 逐条删除**：每张结果卡右上角新增删除按钮（`TrashIcon`）；卡片内显示「删除「文件名」？」二次确认与不可恢复提示；确认后调用 `DELETE /api/jobs/:id`，删除该次任务目录及其中全部文件（`foreground.png`、`background.png`、`layers.zip`、`alpha.png`、输入副本、`pipeline.log`、`meta.json`），随后自动刷新列表与总数。结果页下方的「最近生成」也包含当前正在查看的结果（可直接删除；删除后回到选图页），总数与卡片数一致。
- **删除安全边界**：运行中 / 排队中的任务返回 `409`（不删除）；仅允许删除输出根目录内、名称合法、带可读 `meta.json` 与两层 PNG 的已完成历史任务；路径穿越、非任务目录、不完整目录返回 `404` 且不删除；不跟随符号链接；重复删除同一 id 幂等成功。
- **`depthWallpaper` 服务**：新增 `queryJobs({ sort, limit, offset })` 与 `deleteJob(id)`；原 `listJobs(limit)` 保持返回数组，兼容已有调用方。
- **界面状态**：删除错误（如 409）显示在确认卡片内部，不覆盖列表加载错误；列表加载失败时显示错误条与「重试」（无数据时不再同时显示空状态）；排序加载期间禁用列表交互并显示忙碌状态；删除进行中禁用其它卡片的打开 / 删除 / 排序 / 加载更多，避免切换确认对象或重复删除；确认卡片标题带文件名，删除中卡片 `aria-busy`；409 区分「运行中」与「正在删除中」（服务端返回 `code=job-active` / `delete-busy`）；取消或删除完成后焦点回到触发按钮（卡片已删除则回弹窗标题）。
- **删除当前结果的并发保护**：删除请求返回时以 `ui.activeJobId === job.id` 判断是否仍是当前结果；若删除期间已点「再做一张」并选了新文件，旧响应不会清空新选择。

### Changed

- **版本与文案升至 2.3**：`package.json`、`/api` 根（`version: "2.3.0"`）、`meta.json` / ZIP 说明（`2.3.0`）、弹窗副标题 / 介绍 / 徽标、插件管理器 locale 描述、`depth_wallpaper` 工具说明与 README / CHANGELOG 同步；资源提示改为「历史输出不会自动删除，可在『最近生成』里排序、逐条删除」。
- **`client.js`**：历史加载拆为独立 effect（按 `historySort` / `historyWindow` / `historyTick` 重新读取），新任务完成时改为刷新历史而非本地 `slice(0, 12)`；`RecentJobs` 改为 `article > button.dw-history-open + button.dw-history-del` 结构，避免按钮嵌套；新增 `.dw-recent-*` / `.dw-history-confirm-*` / `.dw-seg-*` 等样式与无障碍属性（`aria-pressed`、`aria-busy`、`aria-label`、`role="alert"`）。
- **文档**：README 新增「2.3 新增」速览表与使用步骤；`docs/VERIFICATION.md` 新增 2.3 历史管理测试记录；`cordis.patch.yml` 的 `historyLimit` 注释更新。

### Verification

- 独立临时输出目录上的历史 API 测试（`_depth-wallpaper-research/v23/history_api_test.mjs`）**47 项检查通过**：默认行为兼容、按 `createdAt` 排序（含 id 前缀与时间不一致、并列时间）、`limit` / `offset` 分页与 2000 上限、非法参数回退、非历史目录 / 不完整目录 / 路径穿越拒绝、整目录删除、幂等删除、运行中任务 409（含 `code=job-active`）、`plugin_manager` 热重载后 Host 工具描述读到 2.3。
- 客户端 `node --check`、locale key parity（zh/en 各 116 key，`t()` 使用 114 key 全部有定义）、模块 smoke test 均通过；`shell.overlay` 的 `depth-wallpaper-dialog` 在重载后仍为 active。
- 独立评审复核：一位评审 subagent 做只读审查，并自建 UI probe（**61 项**）与安全 probe（**12 项**），修复后全部通过；其指出的 8 个交互 / 可访问性边界问题（删除中切换确认对象、2000 条上限下加载更多卡死、当前结果被排除导致计数不一致、首次加载失败叠加空状态、409 两种含义、焦点归还、删除 active 时旧响应清空新选择、删除最后一条后焦点落到 body）均已修复并复测。
- **限制**：本轮 CUA 的 DSH 应用授权请求超时，未获得窗口操作权限，因此**未完成界面截图级验收**；界面逻辑由代码审查、模块注册检查与 API 测试覆盖，详见 `docs/VERIFICATION.md`。

### Known limits

- 删除不可恢复（不进回收站），确认前请看清卡片与文件名；删除正在查看的结果后会回到选图页。
- 排序按字符串记录的 ISO 时间解析排序；极旧的自定义 `meta.json` 若 `createdAt` 缺失，会退回到目录名里的时间戳。
- 界面最多加载 2000 条历史（与 `GET /api/jobs` 的单次上限一致，排序决定取最新或最早的一端）；超过 2000 条的极旧目录不会在界面里继续加载，需在资源管理器处理。
- 多窗口同时操作同一条历史时，另一窗口需刷新 / 重新打开后才能看到删除结果。

## 2.2.0 — 2026-12-21

### Added

- **二次元自动局部精修（仅高清档、仅在明显漏抠时触发）**：当 ISNet 主体面积 ≥ BiRefNet × 1.30 且漏识区域 ≥ 0.6% 画面时，按人物 bbox 自动裁出「头部/发丝」与「袖摆/上身」两块局部正方形图，用 BiRefNet HR 2048 再抠一次（裁剪边羽化，不留平直切边）；触发条件之外完全走 2.1 流程，真人 / 快速档不受影响。
- **等比构图复核**：对触发的二次元图再跑一次保持长宽比的 letterbox BiRefNet（长边 2048、短边 edge 填充），补回被 2048² 压扁后漏掉的长发、大袖摆与裙摆；随后用 ISNet / BiRefNet 高置信区做距离门控（≤ 0.07×短边）的并集补充与连通域清理。实测用户 1280×2560 竖图：主体覆盖率 21.11% → 34.97%，头发区域落入人物层的像素由 72,059 增至 156,291（手工版）级别。
- **场景感知的背景提示词（WD ViT Tagger v3，约 360 MB）**：对「原图 + 人物涂灰图」自动打标，只保留场景白名单里的词（cherry blossoms、petals、branch、tree、window、east asian architecture、couch…）；用户未填写背景描述时作为 SDXL 提示词，并加 `scenery, no humans` 正向词与人物 / 衣料负面词。填写了描述仍以用户描述为准；模型缺失时静默退回 2.1 通用提示词。
- **背景清理区可略大于人物 alpha**：触发精修时把紧贴人物的高置信“疑似衣物残片”也纳入 SDXL 重画范围（`maskSource=person-alpha+scene-cleanup`），避免 SDXL 把残片当参考、把背景继续补成衣服。
- **调试开关**：`scripts/pipeline.py` 新增 `--no-anime-refine`、`--no-scene-tags`，便于对比 / 回退 2.1 行为；`meta.json` 新增 `animeRefine`、`scene`、`sceneTags`、`backgroundPromptSource`、`maskSource`。

- **反馈路径**：插件弹窗 / 设置页底部「反馈问题」链接；GitHub Issue Forms（Bug report / Feature request）、Discussions 与 `SECURITY.md` 私密漏洞报告流程。
- **仓库安全设置**：开启 Dependabot alerts / security updates、CodeQL 默认配置、Private Vulnerability Reporting，并新增 `main` 分支与 release tag 保护规则集（记录见 `docs/VERIFICATION.md`）。
- **资源占用实测**：在 4096×2932 二次元高清运行中以 1 秒间隔采样内存、提交内存、GPU、显存、页面文件与磁盘空间，记录在 `docs/VERIFICATION.md`。
- **人工修复入口**：`scripts/pipeline.py` 新增 `--alpha-file` 参数，可复用同尺寸灰度 alpha 重新生成背景与合成结果（用于局部重抠后的修复；不影响默认流程）。

### Changed

- **版本与界面文案升至 2.2**：`/api` 根返回 `version: "2.2.0"`；弹窗副标题、介绍、档位耗时（二次元触发精修约 9–11 分钟）、资源提示（完整运行时约 10.9 GB，多约 0.36 GB 场景识别模型）、插件描述与工具说明同步。
- **`scripts/setup_runtime.ps1`**：新增下载 `wd-vit-tagger-v3.onnx` 与 `wd-vit-tagger-v3.tags.csv`（Apache-2.0）；缺失时场景识别自动跳过，不影响出图。
- **`scripts/pipeline.py`**：`build_prompts()` 增加可选 `scene_tags` 参数并返回 `promptSource`；`run_sdxl_inpaint()` 增加 `scene_tags` 参数；`meta.version` = `2.2.0`。
- **插件介绍、弹窗提示与 README 新增「资源占用与注意事项」**：说明高清档抠图阶段的 CPU / 内存峰值、GPU 利用率偏低的原因、SDXL 与 Real-ESRGAN 两个阶段的显存峰值、页面文件与硬盘占用、输出不会自动清理，并给出使用建议；插件管理器描述与 `depth_wallpaper` 工具说明同步补充提示。

### Known limits

- 自动精修对极复杂的轻纱 / 拖地裙摆仍可能留下少量残片或柔边；场景标签只描述可见背景里能识别出的元素，不保证与原图逐像素一致。
- 触发精修的二次元高清会多跑 3 次 2048² BiRefNet（约多 4–6 分钟），耗时从约 5–8 分钟变为约 9–11 分钟。
- 逐像素约定不变：人物层 RGB 与原图一致、遮罩外背景像素不变。

## 2.1.0 — 2026-12-21

### Fixed

- **背景发糊 / 只有 1MP 细节**：生成分辨率从约 0.8–1.05MP 提升到高清档约 **3MP**（2048×1472 / 1408×2112）、快速档约 **2.5MP**；Real-ESRGAN ×2 在 CUDA 上运行，两档都把生成背景提升约 4 倍像素后再缩回原图。2400×3595 的真人图得到约 11.9MP、4096×2932 的动漫图得到约 12.1MP 的原生级细节。
- **人形阴影 / 3MP 幻觉人像**：不再把原图直接当 SDXL 初始图像（`strength=0.99` 会残留约 6.8% 原图 latent）。改用由可见背景行插值得到的干净低频引导图，初始信号中不含人物轮廓。
- **动漫天空灰黑竖条、白色漩涡，真人海浪中尺度被抹平**：删除 LaMa 全遮罩低频替换与频率分离混合；SDXL 主导整块重建，保留完整频段。
- **人形明暗轮廓 / 接缝**：在遮罩边界比较原图可见区与生成图的低频差，以 Laplace 调和插值把色差平滑外推到洞内（只校色调、不换结构）；合成权重改为距离场 `smoothstep`，边界严格为 0，修复 2.0 在边界从 0 跳到约 0.59 的问题。
- **大遮挡无背景描述时只跑 LaMa**：移除保守跳过逻辑；2.1 一律运行高分辨率 SDXL，只给出检查提示。
- **VAE tiling / slicing 实际未生效**：diffusers 0.41 的接口在 `pipe.vae` 上；修复后可稳定生成 3MP，且不需关闭 tiling（关闭会慢约 20%）。

### Changed

- **SDXL UNet int8 量化**：默认用 optimum-quanto 对所有 Linear + Conv2d 权重做 per-channel int8 weight-only 量化。UNet 从 4.9GB → 2.45GB；固定种子 2.5MP 输出与 fp16 平均像素差 0.75/255、PSNR 47.9dB；生成耗时约 +3%，显存峰值约 5.9GB → 3.5GB。`-NoQuantize` 可保留 fp16。
- **运行时瘦身**：ONNX Runtime 改用 PyTorch 自带的 CUDA / cuDNN 库，不再安装约 2.4GB 的重复 `nvidia-*` 包；移除未使用的 OpenCV、torch 的 `.lib` / 头文件 / `__pycache__`。完整生成式运行时由约 16.4GB 降到约 10.5GB（实测 10.52GB），插件代码仍小于 1MB。
- **两档都启用 Real-ESRGAN ×2**：快速档也使用 2.5MP 生成 + ESRGAN，不再用 Lanczos 放大；高档与快速档的区别主要是 28 步 / 16 步与抠图模型。
- **提示词与界面文案**：更新为 2.1 的尺寸、耗时与能力说明；`/api` 根返回 `version: "2.1.0"`，health 增加 `sdxlUnetInt8` / `sdxlUnetFp16`。
- 启动 Python 时设置 `PYTHONDONTWRITEBYTECODE=1`，避免清理后的 `__pycache__` 重新长回来。

### Compatibility

- 保留旧 2.0 fp16 UNet 加载路径；未运行新 setup 的旧安装仍可工作。
- `engine=classic` 与自动回退仍使用 LaMa 兼容模式；LaMa 不再是生成式主路径必需依赖（但安装脚本仍保留约 100MB 的 LaMa 作为回退）。
- 人物层 RGB 零改动、遮罩外背景零改动的校验保持不变；旧输出仍可读取。

## 2.0.0 — 2026-12-19

### Added

- **生成式背景重建**：LaMa 提供结构与色调锚点，SDXL Inpainting 0.1 生成清晰的场景纹理；用频率分离融合保持整体曝光 / 色温与周围一致。
- **Real-ESRGAN ×2 高清细节增强**：高清档将融合后的生成背景提升约 2 倍细节后再缩放到原图分辨率。
- **二次元人物支持**：
  - `isnet_anime.onnx`（ISNet Anime）用于快速档抠图与高清档主体支持域过滤；
  - 高清档 BiRefNet HR 2048 + ISNet 主体过滤，保留发丝并去掉背景花丛等误识别块；
  - `anime_real_mobilenet.onnx`（deepghs/anime_real_cls MobileNetV3）自动识别真人 / 二次元；
  - 动漫风格提示词与角色 / 写实负面提示。
- **`subject` / `prompt` 参数**：界面增加“人物类型”和“背景描述（可选）”；Host 工具、HTTP API 同步支持；中文常见场景词自动映射为英文提示词。
- **大遮挡安全策略**：遮罩 > 48% 且无背景描述时跳过 SDXL，使用 LaMa 保守结构补全并给出警告；有背景描述时启用 2.0 细节重建。
- **宽羽化合成**：遮罩内侧羽化宽度约为外扩半径的 1/4，消除轻微轮廓接缝。
- **文档与验证**：`docs/preview.png`、`docs/VERIFICATION.md`、`docs/THIRD_PARTY.md`；独立输出校验与 HTTP API 端到端测试。

### Changed

- 2.0 版本的背景遮罩外扩比例调整为 2.5%（高清）/ 3.5%（快速）；兼容模式仍使用 1.0 的 3% / 4.5%。
- 蒙版膨胀改用距离变换的 O(N) 实现，大尺寸图片的遮罩构建明显加快。
- 版本号升级到 `2.0.0`；README 重写。

### Compatibility

- 保留 1.0 的 LaMa 兼容模式；无 CUDA / PyTorch / SDXL 时自动回退并在界面提示。
- 旧的 1.0 结果仍可显示在“最近生成”里；旧任务没有 `subject` / `backgroundEngine` 字段时界面按真人 / 兼容模式展示。
- 人物层 RGB 与遮罩外背景像素的零改动保证保持不变。

## 1.0.0

- 初始版本：BiRefNet 抠图 + LaMa 背景补全，输出人物层 RGBA PNG、场景层 RGB PNG 与 ZIP；DSH 入口、设置页、`depth_wallpaper` 工具和同源 HTTP API。

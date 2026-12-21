# 验证记录 · 景深壁纸 2.1

本文件记录 2.1 在开发机上的实测结果，便于复现与判断适用边界。数据来自单次或少量运行，耗时随硬件 / 负载变化，不是跨设备的性能基准。

## 测试环境

- Windows 11，AMD Ryzen 9 8940HX，16 GB RAM，NVIDIA GeForce RTX 5060 Laptop GPU 8 GB
- Python 3.10，PyTorch 2.7.1+cu128，diffusers 0.41.0，transformers 5.20.2，onnxruntime-gpu 1.23.2，optimum-quanto 0.2.7
- DSH Desktop 0.3.0-rc.4（profile `desktop`）
- 运行时：SDXL Inpainting 0.1（int8 UNet，由本机 `scripts/quantize_sdxl.py` 从 fp16 量化）、BiRefNet HR Matting / Portrait、ISNet Anime、anime_real_cls MobileNetV3、Real-ESRGAN ×2、LaMa dynamic（仅作回退，生成式主路径不调用）
- 清理后的运行时：`runtime/venv` 5379 MB + `runtime/models` 5391 MB = **10.52 GB**（2.0 为 16.37 GB）；`runtime/models/sdxl-inpaint/unet` fp16 副本已删除，只保留 `unet-int8`（2453 MiB）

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

# Changelog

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

# 第三方组件与模型许可（2.5.0）

本插件的 Host / Client 代码采用 MIT 许可（见插件根目录的 `LICENSE`）。`runtime/` 中随附的 Python 包与模型保留它们各自的许可证；下面列出直接使用的模型及其来源，供再分发时核对。

> 2.5.0 没有新增或更换模型：只优化现有 ONNX Runtime / PyTorch 的会话内存规划与加载顺序，并由安装脚本清理未使用的测试 / 构建文件与对 venv 内 DLL/EXE/PYD 做 NTFS 透明压缩。2.4 / 2.4.1 / 2.4.2 的模型清单与许可不变；二次元服饰补全、同色衣摆 / 拖尾延展与下摆流苏 / 垂饰回收，只复用下表中的 BiRefNet HR 与 ISNet Anime 输出（以及原图颜色）做后处理；透明通道校验也只读取已保存的 PNG / ZIP。

> 研究备注：2.4.2 开发时评估过动漫特化的 ToonOut（BiRefNet 微调版，MIT）ONNX 模型，但在用户 1280×2560 复杂插图上原始覆盖率 84.65%、局部裁剪也明显过检，因此**未纳入插件、未加入安装脚本、未随附权重**；本项目仍只使用下表模型。

## 模型

### BiRefNet HR Matting（2048×2048）

- 文件：`runtime/models/birefnet_hr_matting_fp16.onnx`
- 用途：高清档真人 / 二次元人物软蒙版与发丝级抠图
- 上游模型：ZhengPeng7/BiRefNet_HR-matting（MIT）— <https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting>
- ONNX 导出：PinkPixel/birefnet-hr-matting-onnx（MIT）— <https://huggingface.co/PinkPixel/birefnet-hr-matting-onnx>
- 本插件实际下载镜像：ModelScope `dragonsoar/imging-background-removal` 中的 `birefnet-hr-matting-fp16.onnx`
- 原论文：Zheng et al., *Bilateral Reference for High-Resolution Dichotomous Image Segmentation*, CAAI AIR 2024. <https://arxiv.org/abs/2401.03407>

### BiRefNet Portrait（1024×1024）

- 文件：`runtime/models/birefnet_portrait_fp16.onnx`
- 用途：快速档真人人物抠图
- 上游：onnx-community/BiRefNet-portrait-ONNX（基于 ZhengPeng7/BiRefNet-portrait-epoch_150，MIT）— <https://huggingface.co/onnx-community/BiRefNet-portrait-ONNX>
- 本插件实际下载镜像：ModelScope `onnx-community/BiRefNet-portrait-ONNX` 的 `onnx/model_fp16.onnx`

### ISNet Anime（1024×1024）

- 文件：`runtime/models/isnet_anime.onnx`（上游文件名 `isnetis.onnx`，176,069,933 字节）
- 用途：二次元人物分割；快速档直接使用；高清档作为主体支持域，过滤 BiRefNet 在插画中误认的背景花丛等孤立块
- 上游项目：skytnt/anime-seg（IS-Net Anime，Apache-2.0）— <https://github.com/SkyTNT/anime-segmentation>、<https://huggingface.co/skytnt/anime-seg>
- 本插件实际下载：`https://hf-mirror.com/skytnt/anime-seg/resolve/main/isnetis.onnx`
- 预处理：RGB /255、长边等比缩到 1024、居中零填充到 1024²；输出 0–1 的 mask。

### 二次元 / 真人自动识别（MobileNetV3）

- 文件：`runtime/models/anime_real_mobilenet.onnx`（16,821,153 字节）与 `runtime/models/anime_real_meta.json`
- 用途：`subject=auto` 时判断图片是二次元插画还是真人照片；输出两类概率 `[anime, real]`，界面允许手动覆盖
- 上游：deepghs/anime_real_cls（`mobilenetv3_v1.4_dist/model.onnx`，license: openrail）— <https://huggingface.co/deepghs/anime_real_cls>
- 本插件实际下载：`https://hf-mirror.com/deepghs/anime_real_cls/resolve/main/mobilenetv3_v1.4_dist/model.onnx` 及同目录 `meta.json`
- 预处理：RGB 整图 resize 到模型输入 384×384、`/255` 后 `(x-0.5)/0.5`；输出为两类概率。

### SDXL Inpainting 0.1

- 目录：`runtime/models/sdxl-inpaint/`（diffusers 格式）。文本编码器 234.7 + 1,325.0 MiB、VAE 159.6 MiB；UNet 原始 fp16 为 4,897.3 MiB（fp16 合计约 6.46 GiB）。默认由本机 `scripts/quantize_sdxl.py` 用 optimum-quanto 对原权重做 int8 weight-only 量化，生成 `unet-int8/`（约 2.45GB），不改变上游许可；`-NoQuantize` 时保留 fp16。
- 用途：2.1 生成式背景重建的核心。以人物周围可见背景行插值得到的干净低频图为弱初始信号，在约 3MP（高清）/ 2.5MP（快速）直接生成清晰、连贯的场景细节（海面浪花、天空、海岸线、山林、街道等）；不再由 LaMa 替换整块低频。
- 上游：`diffusers/stable-diffusion-xl-1.0-inpainting-0.1`（基于 Stability AI SDXL 1.0；CreativeML Open RAIL++-M）— <https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1>
- 本插件实际下载镜像：ModelScope `AI-ModelScope/stable-diffusion-xl-1.0-inpainting-0.1`（仅 fp16 权重与配置）
- 使用限制：OpenRAIL++-M 允许研究与商业使用，但附有使用限制条款（不得用于违法、伤害、误导等用途）；再分发时须保留许可文本。本插件只做背景补全，不上传或训练数据。

### WD ViT Tagger v3（448×448，2.2 新增）

- 文件：`runtime/models/wd-vit-tagger-v3.onnx`（378,536,310 字节）与 `runtime/models/wd-vit-tagger-v3.tags.csv`（标签表）
- 用途（2.2）：二次元图未填写背景描述时，对「原图 + 人物涂灰图」打标，只保留场景白名单标签（樱花、树枝、窗、沙发、东方建筑、花瓣…）作为 SDXL 背景提示词；模型缺失时静默跳过，退回 2.1 通用动漫提示词，不影响出图
- 上游：SmilingWolf/wd-vit-tagger-v3（Apache-2.0）— <https://huggingface.co/SmilingWolf/wd-vit-tagger-v3>
- 本插件实际下载：`https://hf-mirror.com/SmilingWolf/wd-vit-tagger-v3/resolve/main/model.onnx` 与同目录 `selected_tags.csv`
- 预处理：白底补成正方形 → BICUBIC 缩到 448 → RGB 转 BGR，0–1 float32；输出 10,861 个标签的 sigmoid 概率。仅在本机推理，不上传图片。

### Real-ESRGAN x2（FP16 ONNX）

- 文件：`runtime/models/real_esrgan_x2_fp16.onnx`（36,146,329 字节）
- 用途：2.1 高清档与快速档都把生成背景提升 2 倍细节（约 4 倍像素，例如 3MP → 约 12MP），再缩放到精确的原图分辨率；只在遮罩内参与最终合成。优先在 CUDA 上推理，失败回退 CPU
- 上游算法/权重：xinntao/Real-ESRGAN（BSD-3-Clause）— <https://github.com/xinntao/Real-ESRGAN>
- 本插件实际下载的 ONNX 转换：FaceFusion `models-3.0.0` 的 `real_esrgan_x2_fp16.onnx` — <https://huggingface.co/facefusion/models-3.0.0>
- 预处理：RGB、0–1 float32、NCHW 动态输入；输出 2× 尺寸 RGB 0–1。

### LaMa / big-lama 动态输入 ONNX

- 文件：`runtime/models/biglama_dynamic.onnx`
- 用途（2.1）：
  1. 兼容模式（无 CUDA / SDXL 不可用 / 用户选择 classic）下的完整背景补全；
  2. 生成式 SDXL 阶段失败时的自动回退结果；
  3. 2.1 生成式主路径不再调用 LaMa（低频引导改为轻量的行插值，色调协调改为 Laplace 调和插值）。
- 原始项目：advimman/lama（Apache-2.0）— <https://github.com/advimman/lama>
- 动态 FP16 ONNX 来源：Wszelkiebro/reliquary-biglama-inpainting（Apache-2.0）— <https://huggingface.co/Wszelkiebro/reliquary-biglama-inpainting>
- 上游导数仓库：vagenralexx/lama-onnx-fp16-dyn — <https://github.com/vagenralexx/lama-onnx-fp16-dyn>
- 本插件实际下载镜像：ModelScope `leiouliya/big-lama-onnx-dynamic` 的 `big-lama-dyn.onnx`

> 注：动态模型的 README 写输入 image 为 0–255，但实测该权重按 0–1 输入效果正常；本插件的 `scripts/pipeline.py` 以 0–1 送入并按照实测输出 0–255 解释。模型文件由下载镜像原样提供，本插件不修改权重。

## Python 运行时包（`runtime/venv`）

主要包及许可：

- `torch 2.7.1+cu128`（BSD-3-Clause）— PyTorch，CUDA 12.8 wheel，用于 RTX 50 系 / Blackwell；由 `download.pytorch.org` 官方 wheel 安装
- `diffusers 0.41.0`、`transformers 5.20.2`、`accelerate 1.15.0`、`safetensors`、`tokenizers`、`huggingface_hub`（Apache-2.0）
- `optimum-quanto 0.2.7`（Apache-2.0）— 仅用于把 SDXL UNet 转为 int8 weight-only，以及加载量化权重
- `onnxruntime-gpu 1.23.2`（MIT）及依赖；2.1 复用 PyTorch 自带的 CUDA 12.8 / cuDNN 9.x 运行库（NVIDIA 许可），不再安装重复的 `nvidia-*` pip 包
- `Pillow`、`NumPy`、`SciPy`（BSD 系许可）；2.1 起不再安装未使用的 OpenCV
- `sentencepiece`、`protobuf` 等传递依赖（各自许可）

没有 NVIDIA 显卡时，`scripts/setup_runtime.ps1 -CpuOnly` 只安装 CPU 版 `onnxruntime` 与基础依赖；生成式背景不可用时自动回退到 LaMa 兼容模式。

## 测试图片

- `docs/preview.png` 中的真人样图来自 Pexels（Pexels License，允许免费使用与修改；不包含在 npm `files` 的运行时中）。
- 二次元素材只在本机研究目录中用于评测与验证，不随插件发布，也不包含在预览图或运行时中；版权归原画师 / 原作方所有。
- 正式输出不会附带任何示例图。

## 注意

- 本插件不会下载或使用任何需登录、付费的模型；所有推理在本机离线完成。
- 若再分发本目录（尤其是 `runtime/models` 与 `runtime/venv`），请保留本文件与相关许可证文本，并遵守对应项目的署名 / 许可要求。
- 背景补全是生成式推断，不代表照片里被遮挡的真实内容；详细限制见 `README.md`。

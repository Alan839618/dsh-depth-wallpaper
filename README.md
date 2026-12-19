# 景深壁纸 2.0 · DSH 插件

把一张含人物的 **真人照片或二次元插画** 拆成用于 **小米手机景深壁纸** 的两张同尺寸图片：

- **人物层 `foreground.png`**：RGBA PNG，只有人物与发丝 / 衣摆，背景透明；RGB 像素直接来自原图。
- **场景层 `background.png`**：RGB PNG，**完整背景**；被人物挡住的区域由本地生成式 AI 依据周围可见画面重建，而不是简单涂抹或虚化。

所有推理都在本机离线完成，图片不会上传到网络。适用于 **DeepSeek Harness (DSH) 0.3.0-rc.4+**，Windows 10/11。

![景深壁纸 2.0：原图、1.0 平滑补全、人物层、2.0 场景层](docs/preview.png)

> 上图：同一张真人海景样图，对比 1.0 兼容模式（LaMa，较平滑）与 2.0 生成式重建（LaMa 结构 + SDXL 纹理 + Real-ESRGAN）。样图：Pexels / Leeloo The First。

## 2.0 能做什么

- **背景不再只是平滑补全**：先用 LaMa 推断与周围色调一致的结构和明暗（海平线、天空 / 海面 / 沙滩的色带等），再由 SDXL Inpainting 依据可见背景生成清晰的海浪、云层、山林、街道等细节，做频率融合后再合成。
- **高清档细节增强**：Real-ESRGAN ×2 把融合后的生成背景提升约 2 倍细节，再缩放到原图分辨率。仅作用于生成背景，人物层和遮罩外背景不受影响。
- **支持二次元**：自动识别真人 / 二次元；二次元快速档用 ISNet Anime 分割，高清档用 BiRefNet HR 2048 保住细发丝并再用 ISNet 过滤花丛等误识别块；背景提示词自动切换为动漫风格。可手动指定类型覆盖自动判断。
- **可选背景描述**：填写“海边、蓝天、白色浪花”“白云、海平线、平静的海面”等中文场景词（内置常见词映射），或直接写英文提示词。留空则依据周围画面自动延展。
- **大遮挡安全策略**：人物及边缘遮罩 > 48% 且没有背景描述时，跳过 SDXL、只用 LaMa 做保守结构补全并提示；填写具体背景描述后会启用 2.0 细节重建。
- **宽羽化合成**：在遮罩内侧做约外扩半径 1/4 的羽化，消除生成区域与真实背景之间细微的轮廓接缝；遮罩外逐像素保持原图。
- **兼容回退**：无 CUDA / PyTorch / SDXL 时自动回到 1.0 的 LaMa 兼容模式（较平滑），界面会显示“生成式场景重建模型未就绪”。

## 安装

### 环境要求

| 项目 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11 |
| DSH | Desktop 0.3.0-rc.4 或更高 |
| Python | 3.10（`py -3.10` 可在 PATH 中调用，或通过 `-Python` 指定 `python.exe`） |
| 显卡 | NVIDIA GPU，建议 8 GB 显存（RTX 5060 Laptop 8 GB 实测可跑 SDXL + LaMa）；也可 `-CpuOnly` 兼容模式 |
| 磁盘 | 约 17 GB（venv 约 8.7 GB + 模型约 7.65 GB + 仓库） |
| 网络 | 首次安装下载运行时与模型需要联网；之后推理完全离线 |

### 步骤

1. **克隆仓库**（把 `<your-github-user>` 换成你的 GitHub 用户名）：

   ```powershell
   git clone https://github.com/<your-github-user>/dsh-depth-wallpaper.git
   cd dsh-depth-wallpaper
   ```

2. **安装本机运行时并下载模型**（首次约 15–30 分钟，取决于网络；可重复运行，已存在的模型会跳过）：

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_runtime.ps1
   ```

   - 脚本会创建 `runtime\venv`，安装 PyTorch 2.7.1+cu128、diffusers、ONNX Runtime 等；从 ModelScope / hf-mirror 下载 SDXL Inpainting 0.1（约 6.5 GB）和抠图 / 增强模型（约 1.2 GB）。
   - 没有 NVIDIA 显卡可加 `-CpuOnly`：不安装 PyTorch / SDXL（约 1.2 GB 模型），插件自动使用 LaMa 兼容模式。
   - Python 不在 PATH 时可加 `-Python "C:\path\to\python.exe"`。
   - 国内网络下载慢时，脚本使用并行 Range 下载器并自动重试；中断后重新运行会跳过已完成文件。

3. **在 DSH 中安装插件**：

   打开 DSH 的插件管理界面，选择 **添加插件 / Add plugin**，选中刚克隆的 `dsh-depth-wallpaper` 目录。安装后刷新页面或重开应用。

   - 如果 DSH 中已有旧版本，请先在插件管理里移除旧目录或重新添加新目录，再重新启用。
   - 入口：任意对话输入框下方的 **景深壁纸** 按钮，或 **设置 → 景深壁纸**。
   - 若没有看到入口，先完全退出并重开 DSH，确认插件管理里 `depth-wallpaper` 处于启用状态。

4. **生成**：

   - 界面：拖入 / 选择图片 → 选“高清重建”或“快速重建” → 选人物类型（自动 / 真人照片 / 二次元）→ 可选填写背景描述 → 开始生成 → 下载人物层 PNG、场景层 PNG 或两层 ZIP。
   - 也可以让助手调用 `depth_wallpaper` 工具，见下。

> 本仓库**不包含** `runtime/`（约 16 GB 运行时、模型）和任何示例输出；首次使用必须完成第 2 步。模型权重不随代码再分发，而是由安装脚本从原项目 / 公开镜像下载。

### 默认输出位置

- **界面 / 设置页任务**：用户主目录下的 `景深壁纸输出\`（如 `C:\Users\<你>\景深壁纸输出\`），每个任务一个时间戳目录。
- **`depth_wallpaper` 工具任务**：当前会话工作目录下的 `景深壁纸输出\`。

可以在 `cordis.patch.yml` 的 `config.outputDir` 里指定固定目录，然后重新启用插件；示例：

```yaml
- insert:
    - id: depth-wallpaper
      name: '@local/dsh-depth-wallpaper'
      config:
        outputDir: 'D:/壁纸输出'
        maxUploadMb: 60
        historyLimit: 12
```

每个任务目录包含：

| 文件 | 说明 |
| --- | --- |
| `foreground.png` | 人物层，RGBA，透明背景，原图分辨率 |
| `background.png` | 场景层，RGB，人物区域已重建，遮罩外与原图逐像素一致 |
| `layers.zip` | 两张 PNG + `使用说明.txt` |
| `alpha.png` | 灰度蒙版（诊断用） |
| `meta.json` | 尺寸、档位、人物类型、模型、耗时、提示词、覆盖率、校验结果 |
| `pipeline.log` | 本次推理日志（诊断用） |

## 使用

### 界面

1. 点击输入框下方 **景深壁纸**，或 **设置 → 景深壁纸**。
2. 选 **重建档位**：高清重建（约 4–8 分钟）/ 快速重建（约 2–4 分钟）。
3. 选 **人物类型**：自动识别（默认）/ 真人照片 / 二次元。
4. 可选 **背景描述**：只写背景，不要写人物。例如：
   - 中文：`海边、蓝天、白色浪花`、`森林、树影、落叶`、`城市街道、建筑、路灯`、`教室、窗户、樱花`
   - 英文：`sunny beach, turquoise ocean waves, blue sky, sea foam`、`ancient forest, tall trees, moss, soft sunlight`
5. 点击 **开始生成两层图片**；生成期间可以关闭窗口，任务会继续在后台运行，重新打开即可看进度 / 结果。
6. 在结果卡片里分别下载，或直接下载 ZIP。

### `depth_wallpaper` 工具（供助手调用）

| 参数 | 说明 |
| --- | --- |
| `image` | 必填；含人物的照片 / 二次元插画路径，绝对路径或相对于当前会话工作目录 |
| `quality` | `high`（默认）或 `fast` |
| `subject` | `auto`（默认）/ `real` / `anime` |
| `prompt` | 可选，背景描述，最多 400 字符；中文常见场景词会映射为英文提示词 |
| `output_dir` | 可选，输出根目录 |

示例：

```text
depth_wallpaper(image="D:\\图片\\我.jpg", quality="high")
depth_wallpaper(image="D:\\图片\\动漫.png", quality="fast", subject="anime", prompt="蓝天、白云、海平线")
depth_wallpaper(image="D:\\图片\\我.jpg", quality="high", prompt="sunny beach, turquoise ocean waves")
```

工具与界面共用同一条 Python 流水线和同一套 Host 任务管理；返回人物层、场景层、ZIP 的绝对路径。

### 两个档位

| 档位 | 人物抠图 | 背景重建 | 本机实测耗时 |
| --- | --- | --- | --- |
| **高清重建（推荐）** | 真人：BiRefNet HR Matting 2048；二次元：BiRefNet HR 2048 + ISNet 主体过滤 | LaMa 结构（最高 1365）→ SDXL Inpainting 28 步 / 约 105 万像素 → 频率融合 → Real-ESRGAN ×2 | 真人 2400×3595：**4 分 13 秒**；二次元 4096×2932：**4 分 05 秒** |
| **快速重建** | 真人：BiRefNet Portrait 1024；二次元：ISNet Anime 1024 | LaMa 结构（最高 1024）→ SDXL Inpainting 16 步 / 约 80 万像素 → 频率融合 → Lanczos + 轻锐化 | 真人 2400×3595：约 **2 分 09 秒**（HTTP 端到端实测）；二次元 4096×2932：**1 分 37 秒** |

- 8 GB 显存可运行；SDXL 使用 CPU offload。人物蒙版 CPU 推理（本机实测比 CUDA EP 更快，2048 HR 在 8 GB 上会 OOM）。
- 耗时随 CPU / GPU 负载波动。大遮挡 + 无背景描述时只跑 LaMa，通常 1–3 分钟。
- 详细测试数据和复现说明见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

## 背景是怎么重建的

1. **人物软蒙版**：BiRefNet / ISNet 输出软 alpha；保留发丝与半透明边缘。二次元高清档用 ISNet 的主体支持域过滤 BiRefNet 在插画中误认的孤立背景块（如花丛）。
2. **遮罩**：人物轮廓向外扩约 2.5%（高清）/ 3.5%（快速）并做圆盘膨胀；使用距离变换实现 O(N) 半径膨胀。
3. **结构 / 色调锚点（LaMa）**：在低分辨率级补出与周围光照、色温、地平线一致的平滑背景。
4. **清晰纹理 / 场景（SDXL Inpainting 0.1）**：遮罩内依据周围可见场景生成细节；真人用写实提示词与人物负面提示，二次元用动漫背景提示词与角色 / 写实负面提示。用户 `prompt` 会加到正向提示词中。
5. **频率分离融合**：`结果 = SDXL 细节 − 低频(SDXL) + 低频(LaMa)`（σ 为生成图短边 × 0.8%–0.9%）。低频 / 曝光来自 LaMa，清晰高频来自 SDXL，解决直接把 SDXL 结果贴回来时的“补全区暗一个色阶 / 人形色块”问题。
6. **细节增强**：高清档 Real-ESRGAN ×2 后 Lanczos 到原图尺寸；快速档 Lanczos + 轻度 UnsharpMask。
7. **合成**：只替换遮罩内像素并宽羽化；遮罩外 100% 原图。PNG 无损保存，保留原 ICC。

### 提示词建议

- **只描述背景，不要写人物**。
- 留空会继续人物周围已有内容；大遮挡或背景较独特时，写几个具体场景词会明显更可控。
- 中文内置约 60 个常见场景词（海边、蓝天、白云、海平线、海浪、沙滩、森林、山、湖、城市、街道、教室、樱花、晚霞等）；更精细的纹理 / 光线 / 风格描述建议用英文。
- 自动识别人物类型对厚涂、水彩、3D、写实系插画可能判断错误，请手动选「二次元」覆盖。

## 质量保证

- **保持原始分辨率**：两张 PNG 与原图同尺寸（EXIF 方向已校正）。
- **人物 RGB 零改动**：人物层 RGB 直接来自原图（自动校验最大差 0），只加 alpha 通道。
- **遮罩外背景逐像素不变**：场景层只在蒙版内部替换；每次任务自动校验遮罩外最大通道差为 0。
- **真实软 alpha**：不做硬阈值切边；二次元高清档保留更细的发丝。
- **大遮挡安全**：遮罩覆盖率 > 48% 且无背景描述 → LaMa 保守补全并提示；> 72% 给检查提示；> 94% 直接报错。
- **自动回退**：生成式引擎不可用时回退 LaMa 兼容模式；SDXL 意外失败时保留 LaMa 已补好的结构，不丢任务。

### 已知限制（请先读）

- **背景是 AI 推断，不是真实找回**。2.0 能依据可见的同类场景生成清晰、色调一致的纹理，但不能还原照片里本来不存在的真实内容；人物占画面越大 / 背景越独特，越需要背景描述并人工检查。
- **大遮挡下 2.0 的稳定性有限**：人物遮罩 > 48% 且没有背景描述时默认只做 LaMa 保守补全（较平滑）；填写描述后可启用 SDXL，但复杂背景下仍有概率生成不满意的结构。同一张二次元大遮挡测试图：快速档 +“蓝天、白云、海平线” 得到干净天空；高清档出现过较淡的雾状痕迹——大遮挡建议优先快速档并检查结果。
- **自动类型识别**：MobileNetV3 轻量分类器；厚涂、写实系插画、3D 渲染、黑白稿可能被误判为真人。可手动覆盖。
- **细长道具容易漏抠**：角色手持的长刀、法杖、飘带等若不在 alpha 内，会留在背景层，并在重建时被连接成一条线。可先用图像工具把道具纳入蒙版，或在背景描述里避开该区域。
- 自动抠图针对“显著人物”；多人合影通常保留所有被识别到的人物；宠物、玩偶、雕像也可能被当主体；人物被严重遮挡、与背景颜色几乎一致或处于超广角边缘时蒙版可能不完整。
- 本插件不是小米官方工具，不直接写入系统壁纸。把两张 PNG 用于手机「景深壁纸 / 双层壁纸」时，请保持同尺寸、不要单独缩放或裁剪；不同 MIUI / HyperOS 版本入口名称与支持情况不同。
- 输入上限 4500 万像素、单文件 60 MB（可配置）。

## 模型与许可

本仓库的插件代码采用 **MIT**（见 [`LICENSE`](LICENSE)）。模型权重不随仓库提交，由 `scripts/setup_runtime.ps1` 从公开来源下载，各自保留原项目许可：

| 用途 | 模型 | 来源 | 许可 |
| --- | --- | --- | --- |
| 真人高清抠图 | BiRefNet HR Matting 2048 | [PinkPixel/birefnet-hr-matting-onnx](https://huggingface.co/PinkPixel/birefnet-hr-matting-onnx) / ModelScope 镜像 | MIT |
| 真人快速抠图 | BiRefNet Portrait 1024 | [onnx-community/BiRefNet-portrait-ONNX](https://huggingface.co/onnx-community/BiRefNet-portrait-ONNX) | MIT |
| 二次元抠图 | ISNet Anime 1024 | [skytnt/anime-seg](https://huggingface.co/skytnt/anime-seg) | Apache-2.0 |
| 真人 / 二次元识别 | anime_real_cls MobileNetV3 | [deepghs/anime_real_cls](https://huggingface.co/deepghs/anime_real_cls) | openrail |
| 背景结构与色调 | LaMa / big-lama dynamic ONNX | [advimman/lama](https://github.com/advimman/lama)（Apache-2.0）；ONNX 来源见文档 | Apache-2.0 |
| 背景纹理重建 | SDXL Inpainting 0.1（diffusers fp16） | [diffusers/stable-diffusion-xl-1.0-inpainting-0.1](https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1) | CreativeML Open RAIL++-M |
| 高清细节增强 | Real-ESRGAN ×2 FP16 ONNX | [xinntao/Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)（BSD-3-Clause）；ONNX 转换来自 [FaceFusion models-3.0.0](https://huggingface.co/facefusion/models-3.0.0) | BSD-3-Clause（权重） |

- **SDXL 模型使用限制**：CreativeML Open RAIL++-M 允许研究 / 商业使用，但附有使用限制条款；再分发或部署时请阅读原许可。本插件只用于本地背景补全，不上传图片、不训练模型。
- **Real-ESRGAN ONNX 的 FaceFusion 模型卡未声明单独 license**；如果你计划再分发包含该权重的包，请先确认来源。本仓库安装脚本只是从上游下载，不随代码分发权重。
- 中文 / 英文完整第三方说明见 [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md)。

## 隐私

- 安装时需要联网下载依赖与模型；运行时（推理、API、工具）**全部在本机离线完成**，不向任何外部服务发送图片或提示词。
- 输出文件保存在本机输出目录；卸载或删除插件目录即可清除运行时与模型。

## 验证摘要

详细数据、硬件环境、校验命令和失败 / 限制记录见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

- 实际 `depth_wallpaper` 工具调用通过：真人高清（2400×3595，4 分 13 秒）、二次元快速（4096×2932，1 分 37 秒，带背景描述）与二次元高清（4 分 05 秒）。
- 独立校验通过：两张 PNG 同尺寸、RGBA/RGB 模式正确、alpha 含 0 与 255、人物层 RGB 与原图最大差 0、遮罩外像素与原图最大差 0、ZIP 完整性通过。
- 真实 HTTP API 端到端测试通过：health → 上传带 `subject/prompt` 的 fast 任务 → 轮询完成（约 2 分 09 秒）→ 列表 → 3 个预览资源 → ZIP / 人物层附件下载 → 取消第二个任务并清理。
- 手动在 Windows 上检查了预览图与 100% 裁剪；二次元大遮挡样例见“已知限制”。
- **未自动截图验收 UI 布局 / 深浅主题 / 触屏手感**：本机执行环境无法访问 DSH 窗口截图；已通过槽位注册、Client 模块 smoke test、HTTP API E2E 与实际工具调用。欢迎提交界面截图或 issue。

## 开发 / 文件结构

```text
dsh-depth-wallpaper/
├─ index.js                  Host：工具 + Web API + 任务管理
├─ client.js                 Client：入口 / 弹窗 / 设置页
├─ cordis.patch.yml          bundle 补丁
├─ package.json
├─ locale/{zh,en}.json       插件管理器文案
├─ icon.svg                  插件图标
├─ scripts/
│  ├─ pipeline.py            推理流水线（LaMa + SDXL + Real-ESRGAN）
│  ├─ setup_runtime.ps1      安装 / 修复运行时与模型
│  ├─ download_parallel.py   并行 Range 下载器
│  └─ fetch_sdxl.py          下载 SDXL Inpainting fp16
├─ docs/
│  ├─ preview.png            功能预览（Pexels 样图，Pexels License）
│  ├─ THIRD_PARTY.md         第三方许可
│  └─ VERIFICATION.md        验证记录
├─ CHANGELOG.md
├─ README.md
└─ LICENSE
```

- `runtime/`、`景深壁纸输出/`、测试图片/输出、`.env` 等已在 `.gitignore` 中排除。
- 语法检查：`node --check index.js client.js`；`python -m py_compile scripts/pipeline.py scripts/download_parallel.py scripts/fetch_sdxl.py`。
- 本仓库不包含测试用二次元插画（版权归原画师 / 原作方）；公开预览图只使用 Pexels 允许免费使用的真人样图。

## English overview

**Depth Wallpaper 2.0** is a local-first DeepSeek Harness plugin for Windows that turns a portrait photo or anime illustration into two aligned layers for Xiaomi depth wallpapers: a transparent RGBA character layer and a fully reconstructed RGB background layer. It uses BiRefNet / ISNet Anime for matting, LaMa as a structure and tone anchor, SDXL Inpainting for crisp scene texture, frequency-separation blending, and Real-ESRGAN ×2 for the high-quality path. No image or prompt leaves the computer after the initial one-time setup download. Requires Windows, Python 3.10, DSH 0.3.0-rc.4+, and preferably an NVIDIA GPU with 8 GB VRAM. Run `scripts/setup_runtime.ps1`, then add this folder as a DSH plugin. See Chinese sections above for details and limitations.

## 贡献者 / Contributors

- **Alan839618** — 项目作者、维护者
- **DeepSeek Harness AI 助手（lead）** — 2.0 版实现、样图验证、文档与发布准备（AI 编程助手）

> GitHub 的 Contributors 列表按已关联 GitHub 账号的提交作者自动统计；AI 助手没有 GitHub 账号，因此在这里署名致谢。

## 许可

代码：[MIT](LICENSE)。模型与第三方依赖：[docs/THIRD_PARTY.md](docs/THIRD_PARTY.md)。

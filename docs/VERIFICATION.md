# 验证记录 · 景深壁纸 2.0

本文件记录 2.0 在开发机上的实际验证结果，便于复现与判断适用边界。数据来自单次或少量运行，耗时随硬件 / 负载变化，不是跨设备的性能基准。

## 测试环境

- Windows 11，AMD Ryzen 9 8940HX，16 GB RAM，NVIDIA GeForce RTX 5060 Laptop GPU 8 GB
- Python 3.10，PyTorch 2.7.1+cu128，diffusers 0.41.0，transformers 5.20.2，onnxruntime-gpu 1.23.2
- DSH Desktop 0.3.0-rc.4（profile `desktop`）
- 模型：`setup_runtime.ps1` 下载的 SDXL Inpainting 0.1 fp16、BiRefNet HR Matting / Portrait、ISNet Anime、anime_real_cls MobileNetV3、Real-ESRGAN ×2、LaMa dynamic

## 测试样图

- **真人**：Pexels `cand_real_8908748`（白裙女子站在海滩，2400×3595，Pexels License；作者 Leeloo The First）。预览图 `docs/preview.png` 包含此图。
- **二次元**：Safebooru 公开同人图（绫波丽 / 朝霜，`rating: general`），**仅用于本地评测，不在仓库中再分发**。它们只用来验证蒙版、背景重建与动漫风格；公开仓库不含这些图片或衍生输出。

## 实际工具调用（`depth_wallpaper`）

| 样图 / 档位 | 输出尺寸 | 总用时 | 人物类型 | 背景引擎 | 关键耗时 |
| --- | --- | --- | --- | --- | --- |
| 真人海景 · 高清 | 2400×3595 | **4 分 13 秒**（253.0 s） | 真人（自动识别，anime 概率 0.0165） | LaMa 结构 + SDXL 纹理 + Real-ESRGAN ×2 | 抠图 109.4 s；LaMa 48.6 s；SDXL 加载 10.0 s + 生成 46.5 s；ESRGAN 28.9 s |
| 二次元海边 · 快速 + 背景描述 | 4096×2932 | **1 分 37 秒**（96.6 s） | 二次元（手动指定 `subject=anime`；分类器对该图也给 0.987） | LaMa 结构 + SDXL 纹理 + Lanczos | 抠图 1.0 s；LaMa 49.8 s；SDXL 加载 9.7 s + 生成 26.5 s；Lanczos 0.4 s |
| 二次元海边 · 高清 + 背景描述 | 4096×2932 | **4 分 05 秒**（244.8 s） | 二次元（手动指定） | LaMa 结构 + SDXL 纹理 + Real-ESRGAN ×2 | 抠图 104.0 s（BiRefNet HR + ISNet 过滤）；LaMa 47.8 s；SDXL 加载 9.9 s + 生成 42.9 s；ESRGAN 27.4 s |
| 真人海景 · 快速（HTTP API 端到端） | 2400×3595 | **约 2 分 09 秒**（129 s，含上传 / 轮询开销） | 真人（自动识别） | LaMa 结构 + SDXL 纹理 + Lanczos | 此轮使用 `subject=auto&prompt=海边、蓝天、海浪`；接口步骤见下方“接口与界面验证” |

第 2 个二次元样图的背景描述：`蓝天、白云、海平线、平静的海面`，映射后的用户提示词为 `sea horizon, ocean surface, blue sky, white clouds`。

### 输出校验

对最终三组输出（真人高清、二次元快速、二次元高清）独立重算：

| 检查项 | 结果 |
| --- | --- |
| 人物层 / 场景层 / 输入尺寸一致 | 通过 |
| 人物层 RGBA、场景层 RGB | 通过 |
| alpha 最小值 / 最大值 | 0 / 255 |
| 人物层 RGB 与输入（EXIF 校正后）最大通道差 | **0** |
| 遮罩外像素数 & 与原图最大通道差 | 真人高清：6,760,780 / **0**；二次元快速：5,494,742 / **0**；二次元高清：5,776,964 / **0** |
| 遮罩覆盖率（meta 与重算） | 真人高清 21.641%；二次元快速 54.247%；二次元高清 51.897% |
| `layers.zip` CRC / 成员 | `testzip=None`；`foreground.png`、`background.png`、`使用说明.txt` |
| 大遮挡保守模式 | 绫波丽、快速档、无背景描述（遮罩 54.25%）→ `backgroundEngine=conservative`、`warnings` 有提示；只跑 LaMa，输出干净平滑的蓝天 / 海面，无伪影 |

> 真人高清主图的边缘 / 梯度强度与同图 LaMa 兼容模式接近；2.0 的差异主要是**补全区域的纹理结构与色块连续性**（没有明显的平滑蓝块或人形色块），并非简单把整体锐度数值提高。视觉检查以 `docs/preview.png` 和 100% 裁剪为准。

## 视觉检查记录

- **真人海景高清**：预览与 100% 裁剪中，人物背后的天空、海平线、青绿海浪、白浪带和沙滩连续；没有明显人形色块或发丝残影。宽羽化（σ=15 px）后遮罩边界轻微色差消失。
- **二次元快速 + 背景描述**：发丝、衣摆、抬起的手臂抠出；背景补出蓝天、积云、海平线与平静海面，无明显阴影 / 伪影。
- **二次元高清 + 背景描述**：整体可用，但天空出现较淡的雾状痕迹；记录为“大遮挡二次元建议优先快速档并检查结果”的限制。
- **朝霜（二次元海边，研究阶段快速档）**：海面、天空、花丛重建正常；角色手持的细长道具未被蒙版覆盖，残留在背景中并被连接成线——作为“细长道具”限制的记录，不作为推荐示例。

## 接口与界面验证

- **HTTP API 端到端**（无浏览器，将插件注册的 handler 挂到本地随机端口）：
  - `GET /api/health` → 200，`ok=true`、`capabilities.generative=true`、`models.sdxl=true`；
  - `POST /api/jobs?filename=api-test.jpg&quality=fast&subject=auto&prompt=海边、蓝天、海浪` → 202；
  - 轮询至完成（129 s），结果 `version=2.0.0`、`subject=real`、`backgroundEngine=generative`；
  - `GET /api/jobs` 列表、三个 `asset/*`、`download/zip`、`download/foreground` 均 200，ZIP 头 `PK`；
  - 第二个任务 `POST /api/jobs/:id/cancel` → 200 `cancelled=true`，最终任务 404 / cancelled 并清理；
  - **PASSED**。
- **Host 工具**：`depth_wallpaper` 实际调用返回三层文件路径（见上表），支持 `subject` / `prompt` 参数；重载后仍可用。
- **Client 非视觉 smoke test**：模块可加载；注册 `conversation.composer.dock`（`depth-wallpaper-entry`）、`shell.overlay`（`depth-wallpaper-dialog`）、`settings.section`（`depth-wallpaper`）与 locale；**PASSED**。
- **UI 截图级验收**：**未完成**。执行环境禁用了审批弹窗，Computer Use 访问 DSH 窗口的申请超时，因此没有自动截图来验证像素布局、深 / 浅主题对比度和触屏手感。若界面有显示问题，请先刷新页面 / 重开 DSH，并提交截图或 issue。

## 运行测试时可能遇到的现象

- **首次启动很慢**：PyTorch / SDXL 权重需从磁盘加载；SDXL 首次生成也有 CUDA / cuDNN 初始化开销。后续任务同一进程外仍会重新加载（每任务独立 Python 进程）。
- **快速档在高清人像上仍可能偏柔**：快速档用 Lanczos 放大；需要更清晰的背景请选高清档（Real-ESRGAN ×2）。
- **大遮挡**：遮罩 > 48% 且无背景描述会跳过 SDXL；这是有意的保守策略，不是 bug。填写背景描述可启用 2.0 细节重建。
- **重复运行得到同一结果**：SDXL 使用固定 seed（20261219）以保证可复现；当前界面不提供随机种子 / 重抽按钮。
- **SDXL 阶段失败**：`engine=auto` 时会保留 LaMa 已补好的结构回退；`warnings` 会记录原因。

## 复现方式

1. 按 `README.md` 安装并完成 `scripts/setup_runtime.ps1`。
2. 用任意含人物的照片 / 二次元插画：
   ```powershell
   dsh-depth-wallpaper  # 在 DSH 中使用入口，或
   depth_wallpaper(image="D:\你的图片.jpg", quality="high")
   ```
3. 检查 `meta.json` 中的 `foregroundRgbMaxDiff`、`backgroundOutsideMaxDiff`、`outsidePixelsUnchanged`，或自行用 alpha 重算遮罩外像素差异。

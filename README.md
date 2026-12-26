# 景深壁纸 2.4.2 · DSH 插件

把一张含人物的 **真人照片或二次元插画** 拆成用于 **小米手机景深壁纸** 的两张同尺寸图片：

- **人物层 `foreground.png`**：真正的 **RGBA 透明 PNG**（背景区 `alpha=0`），包含人物、发丝、衣摆以及紧贴人物的衣带 / 饰品；RGB 来自原图。
- **场景层 `background.png`**：RGB PNG，**完整背景**；被人物挡住的区域由本地生成式 AI 依据周围可见画面重建，而不是简单涂抹或虚化。

所有推理都在本机离线完成，图片不会上传到网络。适用于 **DeepSeek Harness (DSH) 0.3.0-rc.4+**，Windows 10/11。

> **反馈与安全**：遇到 Bug、兼容性问题或想提新功能，请到 [GitHub Issues](https://github.com/Alan839618/dsh-depth-wallpaper/issues/new/choose)（插件弹窗底部也有「反馈问题」入口）；使用问题、心得与作品可以发到 [Discussions](https://github.com/Alan839618/dsh-depth-wallpaper/discussions)。**发现安全漏洞请不要公开提交 Issue**，请使用 [私密漏洞报告](https://github.com/Alan839618/dsh-depth-wallpaper/security/advisories/new)，详见 [SECURITY.md](SECURITY.md)。

> **⚠️ 手机端白底提示（2.4.2 仍适用）**：`foreground.png` 是带 alpha 的 **RGBA PNG**，不是白底图。请点结果页的「下载人物层 PNG」保存原始文件，**不要把预览截图或相册另存的图当作人物层**。Windows 照片 / 部分相册 / 部分看图软件会用白色或黑色垫着显示透明区，这只是预览效果。手机端请把 `layers.zip` **作为文件**传到手机后解压，在支持双层壁纸的小米主题里用 **文件管理** 选择 `foreground.png` 作为上层 / 前景壁纸；经过相册二次保存、微信 / QQ 以“图片”发送或转成 JPG，都会丢失透明通道并变成白底。详见下文[手机端使用说明](#手机端使用说明)。

> **⚠️ 资源占用提示（先看，避免惊慌）**：生成时 **内存和 CPU 占用会明显升高**——16 GB 内存的机器实测物理内存会接近占满，Windows 会大量使用页面文件（虚拟内存，`C:\pagefile.sys`），所以**硬盘占用也会临时上涨**；**GPU 利用率偏低是正常的**（高清抠图在 CPU 上跑，SDXL 用 CPU offload 按需把模型搬上显卡），**显存峰值：SDXL 约 3.2–3.6 GB，大图上采样阶段可达约 7.8 GB（8 GB 卡接近占满但能完成）**。完整运行时约 **10.9 GB** 硬盘（2.4.2 不新增模型）；历史输出不会自动清理（可在「最近生成」里按时间排序、逐条删除）。这不是卡死或泄漏，任务结束后内存会释放。详见 [资源占用与注意事项](#资源占用与注意事项)。

## 2.4.2 更新了什么（相对 2.4.1）

2.4.2 是一次**二次元人物抠图增强**的小更新：不新增模型，完整运行时仍约 10.9 GB，真人流程 / 快速档 / 背景生成流程不变。它针对 2.4.1 在真实插图上仍会漏掉的三类内容：**深色长裙拖尾 / 铺地衣摆、垂挂流苏 / 珠串 / 细长挂饰、宽图里的另一侧头发与发饰**。

| 方面 | 2.4.1 | 2.4.2 |
| --- | --- | --- |
| **头发 / 发饰** | 发丝裁剪只有贴主体 bbox 最右边取 0.61×短边（上限 1024）的框；宽图 / 横图会偏到一侧 | **保留旧右对齐框**，再加一个按主体顶部 22% 区域中位 x 居中的新框（放大到 0.66×短边、上限 1536）；两框都跑 BiRefNet HR 后取并集，保留旧覆盖并补发丝 / 发饰。实测只换居中框会让右侧头发少了 18,005px，所以改为并行；又因居中框会多看到左肩旁的枝干 / 沙发（多出 4,375px 背景），只允许它在头发冠部 ±0.15×短边 的横向范围内贡献 |
| **衣角 / 服饰** | 浅色补全只回收 ISNet 有响应、整块浅色低饱和的小块；深青色长裙拖尾、铺地衣摆整个漏掉 | 新增 **同色衣摆延展**：从人物**下半身已抠区域**学习主色 hue，只把下半身相接的同色块补回 alpha（质心须在主体高度 78% 以下；单块 1000px~7% 画面；总 cap 10%） |
| **装饰品** | 浅色补全要求 ISNet>0.45；白色流苏 / 珠串常被 ISNet 判成背景，补不回 | 新增 **下摆垂饰回收**：专门找下半身竖直细长（高≥40px、高宽比≥1.8）、浅色低饱和、离主体 `clamp(7%短边, 48, 160)px` 内的挂饰，并串上 12px 内的珠子 / 连接件；总 cap 2% |
| **用户样图（1280×2560）** | 2.3 基线的 33.22% → **39.74%** | 隔离蒙版 39.74% → **48.03%**；完整 E2E **48.09%**：长裙拖尾 ROI 0→82.8%、右侧流苏 ROI 0→62.2%、流苏上两颗珠子 0→61.1%；右上窗帘 / 花枝 0 新增；顶部枝干区仅 +22px、左上靠垫 +534px（保护带后少量门控残留） |
| **开关 / 诊断** | `--no-costume-rescue` | 新增 `--no-hem-extension`、`--no-ornament-rescue`；`meta.json` 新增 `animeHemExtension`、`animeOrnamentRescue` |

> **2.4.1 的修复仍然保留**：2.4.0 的补全曾把沙发靠垫、枝干、青绿色器皿并入人物层；2.4.1 改为**先找候选连通块、再审查整块颜色**（整块中位 Luma ≥145、中位饱和度 ≤0.17；331 个候选块只保留 6 个、拒绝 325 个；总扩张上限 8%），2.4.2 继续沿用。新加的两步同样**只加不擦**：新 alpha 与原 alpha 取最大值，不会擦掉 2.4.1 已抠好的发丝 / 半透明边缘。

**已知边界（如实说明）**：2.4.2 的三项增强都是启发式：同色衣摆只看「下半身主色 + 相交 + 下半身带 + 面积 / 饱和度门控」，如果下装主色与背景大件同色且相连，仍可能带入同色背景；垂饰回收只针对**下半身**的竖直浅色细长块（上半身窗帘 / 花枝上的细长亮块被有意排除），不是所有头饰 / 手持饰品都会自动补全；发丝裁框只改变局部重抠的范围，仍需 BiRefNet 在裁框里识别得到。极细的透明飘带 / 发丝 / 长刀仍可能漏抠；与人物同色、低饱和的浅色道具仍可能被带入；不能保证绝对干净。可用 `--no-hem-extension` / `--no-ornament-rescue` / `--no-costume-rescue` 分别关闭。场景标签只描述可见背景里能识别出的元素；若对背景有明确想法，仍建议填写「背景描述」。逐像素约定不变：人物层 RGB 与原图一致、遮罩外背景像素不变。实测数据见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

## 功能细节

- **真正透明的 RGBA 人物层（2.4.1 起）**：`foreground.png` 固定为 RGBA PNG，背景区 `alpha=0`；单文件与 ZIP 内副本都会重新打开校验，`meta.json` 的 `foregroundAlpha` 记录透明 / 半透明 / 不透明占比。界面在人物层卡片上显示这些占比，并用高对比棋盘格预览。
- **保守的二次元服饰 / 饰品补全（2.4.1 起）**：高清档在局部二次抠图之后，先按「ISNet 置信度 > 0.45、距离当前 alpha ≤ 0.17×短边（上限 320px）、颜色偏浅（Luma ≥ 150）或低饱和（Saturation ≤ 0.30）」找候选像素；再把候选像素分连通块，**整块**中位 Luma ≥ 145、中位饱和度 ≤ 0.17、至少 150px 且离主体 2px 以内才纳入。只填内部小孔（≤ 2500px），保留手臂 / 发丝之间透出背景的大孔洞；1px 高斯柔化后与原 alpha 取最大值，**不会擦掉任何已抠好的发丝 / 半透明边缘**；总扩张超过画面 8% 时自动放弃。2.4.0 曾因只做像素级筛选而误吞沙发 / 枝干背景，2.4.1 的整块审查即为修复。
- **同色衣摆 / 拖尾延展（2.4.2）**：从人物下半身已抠区域统计主色 hue（只取出现最多的 1–2 个色相区间，按 0°/360° 环形距离匹配，避免肤色 / 花瓣 / 木质暖色混入），只吸纳下半身（质心在主体高度 78% 以下）、与当前 alpha 2px 内相接、中位饱和度 ≥0.30、中位 Luma 0.08–0.82、面积 `max(1000px, 0.035% 画面)` ~ 7% 画面的同色块；预检总新增 >10% 或补洞后 >10% 放弃；填 ≤3000px 小孔。`--no-hem-extension` 关闭。
- **下摆流苏 / 珠串 / 细长挂饰回收（2.4.2）**：针对 ISNet 无响应的浅色垂饰，取下半身竖直细长（高≥40px、高宽比≥1.8、面积 500–20000px、离主体 ≤ `clamp(7%短边,48,160)px`）、中位亮度 ≥0.65 / 中位饱和度 ≤0.18 的亮块；再串上 12px 内 80–600px 的珠子 / 连接件，做局部闭运算桥接细缝。总新增 ≤2%。`--no-ornament-rescue` 关闭；**只在二次元高清档生效**。
- **二次元自动局部精修**：ISNet 主体面积 ≥ BiRefNet ×1.30 且漏识区域 ≥0.6% 画面时，自动按人物位置裁出「头部 / 发丝」「袖摆 / 上身」等局部图重跑 BiRefNet HR 2048，再用等比 letterbox 整图复核，补回被 2048² 压扁漏掉的长发、大袖摆与裙摆；ISNet / BiRefNet 高置信区做距离门控补充与连通域清理，裁剪边羽化。2.4.2 起在旧右对齐发丝框之外，再按主体顶部 22% 区域的中位 x 加一个居中放大的发丝框（0.66×短边，上限 1536），两框取并集；居中框的贡献限制在头发冠部 ±0.15×短边 的横向范围内，避免带入左肩旁的枝干 / 沙发边缘。真人 / 未触发的图不受影响；`--no-anime-refine` 可关闭。
- **场景感知的背景补全**：本地 WD ViT Tagger v3 对「原图 + 人物涂灰图」做场景标签识别，只用白名单里的场景词（樱花、树枝、窗、沙发、东方建筑、花瓣…）作为 SDXL 提示词，并加「no humans / scenery」与人物、衣料负面词；背景清理区还会把紧贴人物的高置信衣物残片一起纳入重画，避免背景被补成衣服。留空背景描述时自动启用；填写了描述仍以用户描述为准；`--no-scene-tags` 可关闭。
- **高清背景重建**：高清档约 **3MP**（真人 1408×2112、二次元 2048×1472）直接重建，再经 Real-ESRGAN ×2 得到约 **12MP** 细节，缩回原图分辨率；快速档约 **2.5MP** + Real-ESRGAN ×2。背景以「干净低频引导」为弱初始信号（`strength=0.99`），引导中不含人影，避免人形阴影 / 幻觉。
- **色调自然、接缝柔和**：在遮罩边界比较「原图可见区低频」与「生成图低频」的色差，用 **Laplace 调和插值**把色差平滑外推到整块洞内（只校色调、不换结构）；再用距离场 `smoothstep` 做宽羽化，边界权重严格为 0。
- **历史管理**：「最近生成」支持按时间（最新 / 最早在前）排序、显示总数并「加载更多」（`historyLimit` 只是首屏条数）；每张卡片可二次确认后逐条删除，删除会连同磁盘上的整个任务目录（两层 PNG、ZIP、alpha、输入副本、日志、meta）一起移除；运行中的任务不可删除，不是历史结果的目录不会被误删。排序、加载更多不会删除任何文件。
- **可选背景描述**：填写“海边、蓝天、白色浪花”“白云、海平线、平静的海面”等中文场景词（内置常见词映射），或直接写英文提示词。留空则依据周围画面自动延展。
- **兼容回退**：无 CUDA / PyTorch / SDXL 时自动回到 LaMa 兼容模式（较平滑）；`engine=classic` 可强制兼容模式。

## 安装

### 环境要求

| 项目 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11 |
| DSH | Desktop 0.3.0-rc.4 或更高 |
| Python | 3.10（`py -3.10` 可在 PATH 中调用，或通过 `-Python` 指定 `python.exe`） |
| 内存 | **建议 16 GB 及以上**。16 GB 实测可完成 4096×2932 高清，但生成时物理内存会接近占满（见[资源占用](#资源占用与注意事项)）；更高内存更从容，更低内存未验证 |
| 显卡 | NVIDIA GPU，**8 GB 显存起步**（RTX 5060 Laptop 8 GB 实测 int8 SDXL 峰值约 3.2–3.6 GB；4096×2932 大图的 Real-ESRGAN ×2 上采样阶段 `nvidia-smi` 峰值约 7.8 GB，接近占满但能完成）；更大显存更从容（未实测）；也可 `-CpuOnly` 兼容模式 |
| 磁盘 | **约 10.93 GB** 完整生成式运行时（本机实测：`venv` 约 5.3 GB、`models` 约 5.62 GB；2.4.2 不新增模型）；首次安装 / 量化还需数 GB 临时空间与可能的页面文件增长，**建议预留 25–30 GB 可用空间**；历史输出不会自动清理，可在「最近生成」里逐条删除 |
| 网络 | 首次安装下载运行时与模型需要联网；之后推理完全离线 |

### 步骤

1. **克隆仓库**：

   ```powershell
   git clone https://github.com/Alan839618/dsh-depth-wallpaper.git
   cd dsh-depth-wallpaper
   ```

2. **安装本机运行时并下载模型**（首次约 15–30 分钟，取决于网络；可重复运行，已存在的模型会跳过）：

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_runtime.ps1
   ```

   - 脚本会创建 `runtime\venv`，安装 PyTorch 2.7.1+cu128、diffusers、optimum-quanto、ONNX Runtime 等；从 ModelScope / hf-mirror 下载 SDXL Inpainting 0.1（约 6.6 GB）和抠图 / 增强 / 场景识别模型（约 1.6 GB）。
   - 下载完 SDXL 后，默认自动把 UNet 量化为 int8（约 4.9 GB → 2.45 GB）并删除 fp16 副本；加 `-NoQuantize` 可保留完整 fp16。脚本会自动清理旧版本重复的 `nvidia-*` 包、torch 的 `.lib` / 头文件 / `__pycache__` 等。
   - 没有 NVIDIA 显卡可加 `-CpuOnly`：不安装 PyTorch / SDXL，插件自动使用 LaMa 兼容模式。
   - Python 不在 PATH 时可加 `-Python "C:\path\to\python.exe"`。
   - 国内网络下载慢时，脚本使用并行 Range 下载器并自动重试；中断后重新运行会跳过已完成文件。
   - 场景识别模型 WD ViT Tagger v3（约 360 MB）用于留空背景描述时识别二次元原图的场景元素；缺失时会自动跳过，不影响出图。
   - 安装 / 量化期间同样会占用大量内存（16 GB 机器可能接近占满），并产生 pip 临时文件、量化中间权重等临时占用；装好后约 10.93 GB。详情见[资源占用与注意事项](#资源占用与注意事项)。

3. **在 DSH 中安装插件**：

   打开 DSH 的插件管理界面，选择 **添加插件 / Add plugin**，选中刚克隆的 `dsh-depth-wallpaper` 目录。安装后刷新页面或重开应用。

   - 如果 DSH 中已有旧版本，请先在插件管理里移除旧目录或重新添加新目录，再重新启用。
   - 入口：任意对话输入框下方的 **景深壁纸** 按钮，或 **设置 → 景深壁纸**。
   - 若没有看到入口，先完全退出并重开 DSH，确认插件管理里 `depth-wallpaper` 处于启用状态。

4. **生成**：

   - 界面：拖入 / 选择图片 → 选“高清重建”或“快速重建” → 选人物类型（自动 / 真人照片 / 二次元）→ 可选填写背景描述 → 开始生成 → 下载人物层 PNG、场景层 PNG 或两层 ZIP。
   - 也可以让助手调用 `depth_wallpaper` 工具，见下。
   - 二次元高清档会自动做局部精修、保守服饰补全、同色衣摆延展与下摆流苏回收；2.4.2 不新增模型、不额外下载权重。

> 本仓库**不包含** `runtime/`（约 10.9 GB 运行时与模型）和任何示例输出；首次使用必须完成第 2 步。模型权重不随代码再分发，而是由安装脚本从原项目 / 公开镜像下载；int8 权重由本机脚本从原 fp16 权重量化为本地派生副本。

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

`historyLimit`（默认 12，可设 1–50）是「最近生成」**首屏**显示的条数：可以切换排序或点「加载更多」继续查看；`GET /api/jobs` 单次最多返回 2000 条，界面加载到 2000 条后不再显示「加载更多」（极旧、超出 2000 条的任务目录需在资源管理器里处理）。**排序和加载更多不会删除任何文件**；只有点击删除并确认，才会移除该次任务目录。

每个任务目录包含：

| 文件 | 说明 |
| --- | --- |
| `foreground.png` | 人物层，**RGBA 透明 PNG**，背景区 `alpha=0`，原图分辨率；含人物、发丝、服饰与饰品 |
| `background.png` | 场景层，RGB，人物区域已重建，遮罩外与原图逐像素一致 |
| `layers.zip` | 两张 PNG + `使用说明.txt`（含透明通道与手机端设置说明） |
| `alpha.png` | 灰度蒙版（诊断用） |
| `meta.json` | 尺寸、档位、人物类型、模型、精度、生成分辨率、耗时、提示词、覆盖率、`foregroundAlpha` 透明占比、`animeCostumeRescue` 诊断、校验结果 |
| `pipeline.log` | 本次推理日志（诊断用） |

## 使用

### 界面

1. 点击输入框下方 **景深壁纸**，或 **设置 → 景深壁纸**。
2. 选 **重建档位**：高清重建（约 5–8 分钟）/ 快速重建（约 2.5–4 分钟）。
3. 选 **人物类型**：自动识别（默认）/ 真人照片 / 二次元。
4. 可选 **背景描述**：只写背景，不要写人物。例如：
   - 中文：`海边、蓝天、白色浪花`、`森林、树影、落叶`、`城市街道、建筑、路灯`、`教室、窗户、樱花`
   - 英文：`sunny beach, turquoise ocean waves, blue sky, sea foam`、`ancient forest, tall trees, moss, soft sunlight`
5. 点击 **开始生成两层图片**；生成期间可以关闭窗口，任务会继续在后台运行，重新打开即可看进度 / 结果。
6. 在结果卡片里分别下载，或直接下载 ZIP。人物层卡片会显示「透明通道已校验：全透明 x% · 半透明边缘 y% · 不透明 z%」，并用棋盘格预览透明区。
7. 「最近生成」里可以切换 **最新在前 / 最早在前**、点 **加载更多** 查看更早的结果；点卡片右上角的删除按钮并确认，可把这次输出连同磁盘文件一起删除。当前正在查看的结果也会出现在下方列表里，可以直接删除（删除后会回到选图页）。

### 手机端使用说明

> **一句话：`foreground.png` 本来就是透明 PNG；手机上看到白底，几乎都是查看器 / 相册 / 图片压缩把 alpha 弄丢了。用“文件”传输、用“文件管理”选择。**

1. **传文件，不要传图片**：电脑上把 `layers.zip` 通过数据线、网盘或微信 / QQ 的 **「文件」** 发到手机；不要以“图片”发送，也不要在相册里重新保存或截图。
2. **用文件管理解压**：在手机自带「文件管理」里解压 `layers.zip`，得到 `foreground.png`、`background.png`。两文件必须保持同尺寸、同目录；不要单独缩放或裁剪。
3. **在双层壁纸主题里选择**：打开支持双层 / 景深壁纸的小米主题（例如「AP14 超级景深」「AP26 超级景深」等，以你手机已安装的主题为准），进入锁屏自定义的 **「插入壁纸 → 上层壁纸 / 前景壁纸」**，在系统文件选择器里切到 **文件管理**，选择解压出的 `foreground.png`；「下层 / 背景壁纸」选择 `background.png`。
4. **验证透明**：选好后主题预览里，人物应叠在 `background.png` 上，背景不是整片白。如果仍看到白底：
   - 先确认你选的是解压后的 `foreground.png`，不是相册里被转成 JPG 的副本，也不是 `background.png`；
   - 换用系统「文件管理」而不是「相册 / 图片」入口；
   - 在电脑浏览器里打开 `foreground.png` 或把它拖到棋盘格预览里：背景应透出棋盘格 / 后面的图案。
5. **已知会被转成白底的情况**：微信 / QQ 以“图片”发送（会被压缩成 JPEG）、相册编辑后另存、截图、部分主题直接按普通壁纸处理的入口。它们都会丢失 alpha 通道，与 PNG 文件本身无关。
6. 本插件不直接写入系统壁纸；不同 MIUI / HyperOS 版本的入口名称与支持情况不同。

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

工具与界面共用同一条 Python 流水线和同一套 Host 任务管理；返回人物层、场景层、ZIP 的绝对路径；`meta.json` 与返回值会附带 `inpaintPrecision`、`inpaintSize`、`guide`、`harmonize`、`sdxlPeakVramMb`、`featherPx`、`foregroundAlpha`、`animeCostumeRescue` 等诊断字段。

### 两个档位

| 档位 | 人物抠图 | 背景重建 | 本机实测耗时 |
| --- | --- | --- | --- |
| **高清重建（推荐）** | 真人：BiRefNet HR Matting 2048；二次元：BiRefNet HR 2048 + ISNet 支持域 + 局部二次抠图 + **服饰 / 饰品补全 + 同色衣摆延展 + 流苏回收** | 干净行插值引导 → SDXL Inpainting 28 步 / 约 3MP（1408×2112 或 2048×1472）→ Real-ESRGAN ×2（约 12MP）→ 缩回原图 → 调和色调协调 | 真人 2400×3595：**4 分 44 秒**；二次元 4096×2932：**4 分 58 秒**；二次元触发精修（含服饰补全、衣摆 / 流苏后处理）：约 10–13 分钟 |
| **快速重建** | 真人：BiRefNet Portrait 1024；二次元：ISNet Anime 1024 | 干净行插值引导 → SDXL Inpainting 16 步 / 约 2.5MP → Real-ESRGAN ×2 → 缩回原图 → 调和色调协调 | 真人 2400×3595：**2 分 41 秒**（HTTP 端到端实测；流水线 2 分 38 秒）；二次元 4096×2932：同一条 2.5MP 路径 |

- **资源占用（重要）**：8 GB 显存可以运行，但大图会接近占满——SDXL 使用 CPU offload + VAE tiling/slicing，3MP int8 生成时 PyTorch 报告的峰值约 **3.6 GB**（`nvidia-smi` 总占用约 5.5 GB）；**4096×2932 大图的 Real-ESRGAN ×2 阶段 `nvidia-smi` 峰值约 7.8 GB**。人物蒙版用 CPU 推理（本机实测比 CUDA EP 更快，2048 HR 在 8 GB 上会 OOM），所以**高清档抠图阶段 GPU 基本空闲、内存接近占满**——这是正常的。详见[资源占用与注意事项](#资源占用与注意事项)。
- 耗时随 CPU / GPU 负载波动；高清档里人物抠图约 1.6–1.8 分钟、SDXL 生成约 1.8 分钟、ESRGAN 约 1 分钟。**内存 / 显存紧张时优先用快速档**（抠图分辨率 1024，内存压力低于高清档的 2048）；显存紧张时也可以用更小的原图（降低输出分辨率）；不要同时运行两个任务。
- 快速档不做二次元局部二次抠图与服饰 / 饰品补全（保持速度），需要更完整的衣摆 / 饰品时请用高清档。
- 详细测试数据和复现说明见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

## 背景是怎么重建的

1. **人物软蒙版**：BiRefNet / ISNet 输出软 alpha，保留发丝与半透明边缘。二次元高清档用 ISNet 的主体支持域过滤 BiRefNet 在插画中误认的孤立背景块（如花丛），再在明显漏抠时做局部二次抠图 / 等比构图复核；2.4.1 起使用保守的服饰 / 饰品补全，2.4.2 再按人物下装主色延展同色衣摆 / 拖尾，并定向回收下摆的流苏 / 珠串（见上）。
2. **遮罩**：人物轮廓向外扩约 2.5%（高清）/ 3.5%（快速）；使用距离变换实现 O(N) 圆盘膨胀。人物 + 边缘遮罩 > 94% 时报错。
3. **干净低频引导**：把原图与遮罩缩到 768px，逐行在左右可见像素之间做颜色插值并做平滑，得到一张不含人物的低频背景引导图。它只用于 SDXL 的弱初始信号（`strength=0.99`），不直接喂原图（避免人形 latent 残留），也不跑 LaMa。
4. **高分辨率 SDXL**：`StableDiffusionXLInpaintPipeline` 从干净引导开始，在 3MP（高清）/ 2.5MP（快速）整块重建。UNet 是 int8 weight-only；VAE 开启 tiling/slicing。提示词：真人写实、二次元动漫；用户 `prompt` 映射后加到正向提示词。
5. **原生级细节**：两档都用 Real-ESRGAN ×2（优先 CUDA，失败回退 CPU）把生成图放大 4 倍像素；高清档 3MP → 约 12MP，再 Lanczos 缩到精确原图尺寸，并做极轻的 UnsharpMask（真人 8%，动漫 6%）。
6. **调和色调协调**：在 512px 小图上比较原图可见区与生成图的低频差，以边界色差为 Dirichlet 条件在遮罩内求解 Laplace 方程，得到平滑的 RGB 校正场；把它加回原分辨率生成图。只调整曝光 / 色温 / 渐变，不替换 SDXL 的结构与高频细节。
7. **合成**：只替换遮罩内像素，用距离场 `smoothstep` 从边界 0 渐变到内部 1（宽度约外扩半径的 72%，上限 48px，至少留 8px 安全边距）；遮罩外 100% 原图。PNG 无损保存，保留原 ICC。

### 提示词建议

- **只描述背景，不要写人物**。
- 留空会继续人物周围已有内容；大遮挡或背景较独特时，写几个具体场景词会明显更可控。
- 中文内置约 60 个常见场景词（海边、蓝天、白云、海平线、海浪、沙滩、森林、山、湖、城市、街道、教室、樱花、晚霞等）；更精细的纹理 / 光线 / 风格描述建议用英文。
- 自动识别人物类型对厚涂、水彩、3D、写实系插画可能判断错误，请手动选「二次元」覆盖。

## 资源占用与注意事项

> **一句话结论**：生成时**内存、CPU 和硬盘（页面文件）占用都很高，GPU 利用率偏低，这是当前设计的正常表现，不是卡死或内存泄漏**；任务结束后内存会释放（本机实测从 15.8 GB 回落到 5.5 GB，无需重启）。

以下是在本机（**16 GB 内存 + RTX 5060 Laptop 8 GB 显存**）上对一次完整 **4096×2932 二次元插画 · 高清档** 运行的 1 秒间隔采样（2.4.2 的背景流程与模型和 2.3 相同，仍是同一量级；同一次运行输出校验通过——人物层 RGB 最大差 0、遮罩外背景最大差 0）。

| 项目 | 空闲基线 | 运行峰值 | 说明 |
| --- | ---: | ---: | --- |
| 物理内存（系统已用） | 5.8 GB | **15.8 GB / 15.8 GB（100%，可用最低仅约 7 MB）** | 高清档人物抠图阶段最明显；16 GB 机器会接近占满，Windows 开始大量换页 |
| 提交内存（commit） | 13.6 GB | **39.0 GB** | 超出物理内存的部分由页面文件（虚拟内存）承载；峰值贴近系统提交上限（约 39–41 GB） |
| Python 推理进程峰值工作集 | — | **约 11.8 GB** | `Get-Process` 的 `PeakWorkingSet64`；进程私有提交最高约 17 GB |
| GPU 利用率（整次运行） | 约 12%（桌面） | **平均 44%，最高 100%** | 抠图 ~1.7 分钟里 GPU 基本空闲；SDXL 去噪阶段基本持续 100%；Real-ESRGAN 加载权重时 GPU 低、推理时 100% |
| 显存（`nvidia-smi` 整卡占用，含桌面约 0.95 GB） | 0.95 GB | **SDXL 阶段 5.46 GB；ESRGAN 阶段 7.80 GB / 8.15 GB** | `meta.json` 的 `sdxlPeakVramMb` 是 PyTorch 已分配量（本次 3625 MB），不含 CUDA 上下文 / 驱动 / 其他进程 |
| C 盘可用空间 | 145.59 GB | 145.24 GB（−0.35 GB） | 页面文件已分配 23.1 → 23.4 GB（WMI 23605 → 23967 MB）；系统记录的历史峰值使用约 18.8 GB |
| 本次总用时 | — | 5 分 44 秒（344.5 s） | 耗时随系统负载与缓存状态波动 |
| 输出文件 | — | 约 21 MB | 场景 5.2 + 人物 5.0 + ZIP 10.2 + alpha 0.4 MB；每个任务还保留一份输入副本（约 0.6 MB）；历史任务不会自动删除，可在「最近生成」里逐条删除（删除整次任务目录、无法恢复） |

### 为什么会这样？

- **高清档的人物抠图是最大的内存来源**：BiRefNet HR Matting 以 **2048×2048** 在 **CPU** 上推理，中间激活值很大。实测这一阶段进程峰值工作集约 11.8 GB、系统提交内存最高 39 GB；同时 GPU 基本空闲。16 GB 内存因此被吃满，Windows 只能把不活跃页面换到 `C:\pagefile.sys`——这就是“**硬盘也快满了**”的主要来源（页面文件是系统虚拟内存，不是插件额外写出的模型文件）。
- **SDXL 使用 CPU offload**：`enable_model_cpu_offload()` 让 UNet / 文本编码器 / VAE 常驻系统内存，按子模块搬到显卡。这样 8 GB 显存能跑 3MP 生成，但内存占用仍高、模块切换时 GPU 要等 CPU。真正去噪时 GPU 可以跑满 100%。
- **Real-ESRGAN ×2 是显存峰值**：在 CUDA 上把生成背景放大到约 12MP 时，`nvidia-smi` 看到接近 8 GB（7.8 / 8.15 GB）；加载 ONNX session 的前约 30 秒 GPU 也接近空闲，随后推理阶段才跑满。处理较小的图时这部分会低很多。
- **GPU 利用率低 ≠ 显卡没干活**：一次高清任务里，约 1.6–2.4 分钟是 CPU 抠图（GPU 空闲），随后 SDXL 生成约 2 分钟（其中提示词编码 / 初始准备阶段 GPU 也不忙），最后 ESRGAN 约 1 分钟（前约 30 秒在加载）。整次运行平均 GPU 利用率约 44%；**在 SDXL 去噪或 ESRGAN 推理时打开任务管理器 / `nvidia-smi` 会看到 100%**。任务管理器的默认 GPU 图表可能显示 3D 引擎，CUDA 计算可切换到 Cuda / Compute 引擎查看。
- **磁盘不是模型“越用越大”**：完整运行时约 10.93 GB 是固定的；运行期间主要增长的是页面文件；输出每个任务约 15–22 MB（取决于分辨率与图片内容），且**不会自动清理**（`historyLimit` 只控制「最近生成」首屏显示几条，不删除旧目录；可在「最近生成」里按时间排序、加载更多并逐条删除，删除会移除整个任务目录）。
- **任务结束后会恢复**：Python 推理进程退出后物理内存立即回落；页面文件已分配空间可能暂时保持较大，由 Windows 自行回收（历史峰值使用约 18.8 GB，本机当前已分配约 23.4 GB），这不是插件持续占用。

### 使用建议

- 生成前保存手头工作，尽量关闭浏览器、游戏、剪辑等占内存的程序；**一次只运行一个任务**（两个高清任务并行很可能直接内存不足）。生成期间可以关闭弹窗（任务继续在后台），但不要退出 DSH。
- **内存 / 显存紧张时优先选快速档**（抠图分辨率 1024，内存压力明显低于高清档的 2048）或先缩小原图再处理（会降低输出分辨率）。大尺寸图的 Real-ESRGAN 上采样阶段对显存要求最高，8 GB 卡上尽量不要再开其他占显存的程序。
- 如果 C 盘空间紧张，可在 Windows「系统属性 → 高级 → 性能设置 → 高级 → 虚拟内存」把页面文件交给系统自动管理或放到空间更充足的盘；定期在「最近生成」里删除不再需要的旧结果（或清理输出目录和临时文件）。**不要**在任务运行时删除 `C:\pagefile.sys` 或任务目录。
- 若经常处理 4096×2932 这类大图或希望同时做别的事，**32 GB 内存 + 12 GB 以上显存**会更从容（更大配置未实测）；16 GB 内存 + 8 GB 显存可以跑完，但已接近当前流程的上限。

### 运行时体积

完整运行时约 **10.93 GB**（本机实测：`runtime/venv` 约 5.3 GB，`runtime/models` 约 5.62 GB；插件代码 / 文档本身不到 1 MB）。2.4.2 与 2.3 相同，没有新增模型。

- **SDXL UNet int8**：2.45 GB（由 fp16 4.9 GB 量化为 weight-only，并删除 fp16 副本）；同一固定种子、同一 2.5MP 生成输入下，int8 与 fp16 输出平均通道差 0.75/255、PSNR 47.9 dB；SDXL 显存峰值 5.9 GB → 3.6 GB（PyTorch 已分配量）。`scripts/quantize_sdxl.py` 可重新量化，`-NoQuantize` 保留 fp16。
- 其余模型（BiRefNet HR / Portrait、ISNet Anime、LaMa 回退、Real-ESRGAN、WD ViT Tagger v3、分类器）全部保留；运行时内 `venv` 与 `models` 各约一半。
- 升级脚本会自动完成清理；想手动重做可重新运行 `scripts/setup_runtime.ps1`。

## 质量保证

- **保持原始分辨率**：两张 PNG 与原图同尺寸（EXIF 方向已校正）。
- **人物 RGB 零改动**：人物层 RGB 直接来自原图（自动校验最大差 0），只加 alpha 通道。
- **遮罩外背景逐像素不变**：场景层只在蒙版内部替换；每次任务自动校验遮罩外最大通道差为 0。
- **真正透明的人物层（2.4.1 起）**：输出前校验 `foreground.png` 为 `RGBA`、alpha 覆盖 0..255 且含全透明像素；保存后重新打开单文件与 **ZIP 内的 `foreground.png`** 再验一次；`meta.json` 记录透明 / 半透明 / 不透明占比；界面显示并给出手机端白底提示。
- **只加不擦的保守服饰补全（2.4.1 起）**：新 alpha 与原 alpha 取最大值，不会擦掉已抠好的发丝 / 半透明边缘；连通块必须整体以浅色低饱和为主才纳入；总扩张超过画面 8% 时自动放弃；`--no-costume-rescue` 可关闭。2.4.0 曾因只做像素级筛选而把沙发 / 枝干并入，2.4.1 已修复。
- **只加不擦的同色衣摆 / 流苏增强（2.4.2）**：`extend_anime_hem` 只延展下半身主色相接块（总 cap 10%）；`rescue_anime_ornaments` 只回收下半身竖直浅色垂饰（总 cap 2%）；两者都与原 alpha 取最大值，并各有独立关闭开关。快速档不启用。
- **真实软 alpha**：不做硬阈值切边；二次元高清档保留更细的发丝。
- **大遮挡**：> 48% 且无背景描述会提示检查结果，> 72% 给更明显提示，> 94% 直接报错。
- **自动回退**：生成式引擎不可用时回退 LaMa 兼容模式；SDXL 意外失败时自动跑 LaMa 回退；`engine=classic` 可强制兼容模式。
- **可复现**：固定 seed `20261219`；`meta.json` 记录 int8 / fp16 精度、生成尺寸、色差协调、羽化参数、服饰补全与透明通道诊断。

### 注意事项与已知限制（请先读）

- **资源占用很高（正常现象）**：生成时 16 GB 内存会接近占满、GPU 利用率偏低、大图显存接近 8 GB；硬盘也可能因 Windows 页面文件 / 输出累积而吃紧。**这不是卡死或内存泄漏**，任务结束后会释放。详见[资源占用与注意事项](#资源占用与注意事项)。
- **背景是 AI 推断，不是真实找回**。能依据可见的同类场景生成清晰、色调一致的纹理，但不能还原照片里本来不存在的真实内容；人物占画面越大 / 背景越独特，越需要背景描述并人工检查。
- **不保证每个场景都“像原图”**：SDXL 仍可能生成与可见背景风格略有差异的云层、浪型或建筑细节；二次元通用底座不等于原画师的笔触，提示词越具体越可控。
- **极大遮挡仍更难**：> 48% 且无背景描述时，模型需要凭空决定大块内容；建议填写场景描述并检查结果。
- **原生级分辨率覆盖到约 12MP**：3MP 生成 + ESRGAN ×2 得到约 12MP 细节；对 4096×2932 / 2400×3595 这类常见样图是 1:1 级细节。更大的图（最多 4500 万像素）会先得到约 10–12MP 细节再 Lanczos 放大，不是逐像素原生生成。
- **自动类型识别**：MobileNetV3 轻量分类器；厚涂、写实系插画、3D 渲染、黑白稿可能被误判为真人。可手动覆盖。
- **二次元增强的边界（2.4.2）**：只在高清档生效。2.4.1 的浅色补全依赖 ISNet 置信度、距离门控、浅色 / 低饱和粗筛与**连通块级整块颜色审查**；2.4.2 的同色衣摆延展依赖「下装主色 + 下半身带 + 面积 / 饱和度门控」，若下装主色与背景大件同色且相连仍可能带入同色背景；垂饰回收只针对**下半身**的竖直浅色细长块（上半身窗帘 / 花枝被有意排除），不是所有头饰 / 手持饰品都能补全。极细的透明飘带、发丝、长刀等仍可能漏抠；与人物同色、低饱和的浅色道具仍可能被带入，不能保证绝对干净。需要严格边界时用 `--no-costume-rescue`、`--no-hem-extension`、`--no-ornament-rescue` 分别关闭。快速档不做这些补全。
- **自动抠图针对“显著人物”**；多人合影通常保留所有被识别到的人物；宠物、玩偶、雕像也可能被当主体；人物被严重遮挡、与背景颜色几乎一致或处于超广角边缘时蒙版可能不完整。
- **删除历史结果不可恢复**：删除会直接移除该次任务目录（人物层、场景层、ZIP、alpha、输入副本、日志、meta），**不进入回收站**；运行中的任务不能删除。正在查看的结果也会显示在下方列表里，可直接删除；删除后回到选图页。
- **透明 PNG 的显示 / 转码**：`foreground.png` 文件本身是 RGBA；用 Windows 照片、部分相册、微信图片、截图查看时白底 / 黑底只是查看器垫底或被转成 JPG。手机端请按上文[手机端使用说明](#手机端使用说明)用文件管理选择原始 PNG；如果按该方式仍出现白底，请反馈具体的手机主题名、入口和操作步骤。
- 本插件不是小米官方工具，不直接写入系统壁纸。把两张 PNG 用于手机「景深壁纸 / 双层壁纸」时，请保持同尺寸、不要单独缩放或裁剪；不同 MIUI / HyperOS 版本入口名称与支持情况不同。
- 输入上限 4500 万像素、单文件 60 MB（可配置）。依赖 NVIDIA CUDA 12.x 与 8 GB 级显存；CPU-only 只能走较平滑的 LaMa 兼容模式。

## 模型与许可

本仓库的插件代码采用 **MIT**（见 [`LICENSE`](LICENSE)）。模型权重不随仓库提交，由 `scripts/setup_runtime.ps1` 从公开来源下载，各自保留原项目许可：

| 用途 | 模型 | 来源 | 许可 |
| --- | --- | --- | --- |
| 真人高清抠图 | BiRefNet HR Matting 2048 | [PinkPixel/birefnet-hr-matting-onnx](https://huggingface.co/PinkPixel/birefnet-hr-matting-onnx) / ModelScope 镜像 | MIT |
| 真人快速抠图 | BiRefNet Portrait 1024 | [onnx-community/BiRefNet-portrait-ONNX](https://huggingface.co/onnx-community/BiRefNet-portrait-ONNX) | MIT |
| 二次元抠图 | ISNet Anime 1024 | [skytnt/anime-seg](https://huggingface.co/skytnt/anime-seg) | Apache-2.0 |
| 真人 / 二次元识别 | anime_real_cls MobileNetV3 | [deepghs/anime_real_cls](https://huggingface.co/deepghs/anime_real_cls) | openrail |
| 兼容回退 / 兼容模式 | LaMa / big-lama dynamic ONNX | [advimman/lama](https://github.com/advimman/lama)（Apache-2.0）；ONNX 来源见文档 | Apache-2.0 |
| 背景重建 | SDXL Inpainting 0.1（diffusers fp16；本机脚本转为 int8） | [diffusers/stable-diffusion-xl-1.0-inpainting-0.1](https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1) | CreativeML Open RAIL++-M |
| 细节增强 | Real-ESRGAN ×2 FP16 ONNX | [xinntao/Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)（BSD-3-Clause）；ONNX 转换来自 [FaceFusion models-3.0.0](https://huggingface.co/facefusion/models-3.0.0) | BSD-3-Clause（权重） |
| 场景识别 | WD ViT Tagger v3 ONNX | [SmilingWolf/wd-vit-tagger-v3](https://huggingface.co/SmilingWolf/wd-vit-tagger-v3) | Apache-2.0 |
| int8 量化 | optimum-quanto 0.2.7 | [huggingface/optimum-quanto](https://github.com/huggingface/optimum-quanto) | Apache-2.0 |

- **SDXL 模型使用限制**：CreativeML Open RAIL++-M 允许研究 / 商业使用，但附有使用限制条款；再分发或部署时请阅读原许可。本插件只用于本地背景补全，不上传图片、不训练模型。
- **Real-ESRGAN ONNX 的 FaceFusion 模型卡未声明单独 license**；如果你计划再分发包含该权重的包，请先确认来源。本仓库安装脚本只是从上游下载，不随代码分发权重。
- 2.4.2 没有新增模型；服饰补全、同色衣摆延展与垂饰回收都是现有 BiRefNet + ISNet 输出（以及原图颜色）的后处理。中文 / 英文完整第三方说明见 [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md)。

## 隐私

- 安装时需要联网下载依赖与模型；运行时（推理、API、工具）**全部在本机离线完成**，不向任何外部服务发送图片或提示词。
- 输出文件保存在本机输出目录；卸载或删除插件目录即可清除运行时与模型。

## 反馈与安全

### 反馈路径

| 你想做什么 | 去哪里 |
| --- | --- |
| 报告 Bug / 安装失败 / 兼容性问题 | [新建 Bug Issue](https://github.com/Alan839618/dsh-depth-wallpaper/issues/new/choose)（选择「🐞 问题反馈 / Bug report」模板）；插件弹窗底部也有「反馈问题」链接 |
| 提功能建议 / 性能或算法改进 | [新建 Feature Issue](https://github.com/Alan839618/dsh-depth-wallpaper/issues/new/choose)（「✨ 功能建议 / Feature request」模板） |
| 安装求助、使用交流、作品展示 | [GitHub Discussions](https://github.com/Alan839618/dsh-depth-wallpaper/discussions) |
| **报告安全漏洞** | [Private Vulnerability Reporting](https://github.com/Alan839618/dsh-depth-wallpaper/security/advisories/new)（仓库 **Security → Report a vulnerability**），**不要公开提交 Issue** |
| 查看已知安全问题 / 支持范围 | [SECURITY.md](SECURITY.md) 与仓库的 **Security → Advisories** |

### 安全与漏洞报告

- 详细报告范围、隐私要求和处理说明见 [`SECURITY.md`](SECURITY.md)。
- 请不要在公开 Issue 中粘贴真实私人照片、GitHub / API 访问令牌、密码或未脱敏的个人路径；诊断日志（`meta.json` / `pipeline.log`）请先脱敏。
- 仓库已开启：**Secret Scanning + Push Protection、Dependabot alerts 与安全更新、CodeQL Code Scanning（默认配置）、Private Vulnerability Reporting、main 分支保护与 release tag 保护规则集**；Actions 默认 `GITHUB_TOKEN` 权限为只读。核查记录见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md) 的「安全设置核查」。
- 这是一个个人维护项目，不提供固定 SLA；安全问题会优先确认。

## 验证摘要

详细数据、硬件环境、校验命令和失败 / 限制记录见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

- **2.4.2 二次元增强（算法）**：`test_anime_enhancements.py` **68 项通过**；在 2.4.1 缓存 refine+rescue 蒙版上，同色衣摆延展（候选 233 / 接受 3，+8.09pp、填洞 3,953）与下摆流苏 / 珠串回收（3 seeds / 5,400px，+0.20pp）把覆盖率从 **39.74% → 48.03%**：长裙拖尾 ROI 0→81%、右侧流苏 ROI 2%→62%、流苏上两颗珠子 0→61%；右上窗帘 / 花枝 0 新增；样图 B / C 不触发、alpha 字节不变。`test_costume_rescue.py` **24 项通过**（2.4.1 算法回归）。
- **2.4.2 透明通道 / 端到端**：`test_alpha_contract.py` **58 项通过**——2.4.2 端到端输出为 RGBA PNG；alpha 0..255；`foregroundAlpha` 全透明 **51.4%** / 半透明 **0.9%** / 不透明 **47.7%** 与 PNG 实测一致；单文件与 ZIP 内 `foreground.png` 字节一致；透明区合成到洋红 / 绿 / 深色底不产生白色蒙层；2.4.1 实心像素零损失；人物层 RGB / 遮罩外背景（1,214,189 像素）最大差均为 0；`meta.version=2.4.2`、`animeHemExtension` / `animeOrnamentRescue` / `hairCenterGuardX` 与 ZIP 2.4.2 文案齐备。**2.4.2 高清端到端**（1280×2560，高清、二次元、无背景描述）：**12 分 30 秒**（`totalMs=749755`；refine 478.6s），人物覆盖率 **39.74% → 48.09%**（+8.35pp）；`maskCoverage=0.62946`；长裙拖尾 ROI 0→82.8%、右侧流苏 0→62.2%、珠子 0→61.1%；右上窗帘 / 花枝 0 新增；顶部枝干区 7.4%→7.5%（仅 +22px，0.01% ROI），左上靠垫 +534px（0.13% ROI，保护带后的少量门控残留）；发丝区域无损失（head / mid / right 均 ≥ 2.4.1，另有 +36 / +799 / +4px）。旧 2.4.1 的 39.74% 与 331→6 过滤结果仍保留在验证记录中。
- **2.4.2 界面 / 回归**：`node --check index.js client.js`、`py_compile`、JSON 解析通过；locale key parity（zh/en 各 118 key、静态 `t()` 116 key）、`client_smoke`、CSS 检查（120 个 `dw-` 类）通过；UI probe **64 项通过**；2.3 历史管理 API **47 项通过**；宿主工具描述与两个客户端 slot 在重载后实时读到 **2.4.2** / active。
- **2.4.1 历史摘要**：服饰 / 饰品补全 `test_costume_rescue.py` 24 项通过，覆盖率 33.22% → 39.74%（331 候选保留 6 / 拒绝 325）；端到端 10 分 10 秒、透明占比 59.7 / 0.9 / 39.4；旧数据与 2.4.0 问题记录保留在 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。
- **真实样本基线**：真人高清 2400×3595 4 分 44 秒、4096×2932 二次元高清 4 分 58 秒（2.4.1 背景流程与 2.3 相同）；资源采样见上表；预览图 [`docs/preview.png`](docs/preview.png) 使用 Pexels / Leeloo The First 真人样图（Pexels License）。
- 界面截图级验收未在本轮重新进行（详见 `docs/VERIFICATION.md`）；接口、算法、UI probe 与代码验收为主。

## 开发 / 文件结构

```text
dsh-depth-wallpaper/
├─ index.js                  Host：工具 + Web API + 任务管理
├─ client.js                 Client：入口 / 弹窗 / 设置页
├─ cordis.patch.yml          bundle 补丁
├─ package.json
├─ locale/{zh,en}.json       插件管理器文案
├─ icon.svg                  插件图标
├─ assets/icon-180.png       商店用 180×180 PNG 图标
├─ scripts/
│  ├─ pipeline.py            推理流水线（抠图 / 服饰补全 / 干净引导 + SDXL int8 + Real-ESRGAN + 调和色调协调）
│  ├─ setup_runtime.ps1      安装 / 修复 / 瘦身运行时，可选 int8 量化
│  ├─ quantize_sdxl.py       SDXL UNet int8 weight-only 量化与校验
│  ├─ download_parallel.py   并行 Range 下载器
│  └─ fetch_sdxl.py          下载 SDXL Inpainting fp16
├─ docs/
│  ├─ preview.png            2.4 系列真人样图预览（Pexels 样图，Pexels License）
│  ├─ THIRD_PARTY.md         第三方许可
│  └─ VERIFICATION.md        验证记录
├─ .github/ISSUE_TEMPLATE/   Bug / Feature 反馈表单与安全报告入口
├─ SECURITY.md               安全策略、支持版本与私密漏洞报告流程
├─ CHANGELOG.md
├─ README.md
└─ LICENSE
```

- `runtime/`、`景深壁纸输出/`、测试图片/输出、`.env` 等已在 `.gitignore` 中排除。
- 语法检查：`node --check index.js client.js`；`python -m py_compile scripts/pipeline.py scripts/quantize_sdxl.py scripts/download_parallel.py scripts/fetch_sdxl.py`。
- 本仓库不包含测试用二次元插画（版权归原画师 / 原作方）；公开预览图只使用 Pexels 允许免费使用的真人样图。
- 2.4 / 2.4.1 / 2.4.2 的实现与验证由 DeepSeek Harness AI 助手（lead）在 Alan839618 的机器上完成；详见 `CHANGELOG.md`。

## English overview

**Depth Wallpaper 2.4.2** is a local-first DeepSeek Harness plugin for Windows that turns a portrait photo or anime illustration into two aligned layers for Xiaomi depth wallpapers: a genuinely transparent RGBA character layer and a fully reconstructed RGB background layer. It uses BiRefNet / ISNet Anime for matting, a clean person-free row-interpolated low-frequency guide as a weak SDXL init signal, SDXL Inpainting at about 3 MP (High quality) or 2.5 MP (Fast), an int8 weight-only UNet (roughly half the size, near-identical output), Real-ESRGAN ×2 on CUDA to reach native-level detail, Laplace harmonic low-frequency colour harmonization, and distance-field feathering. For anime, high-quality jobs automatically re-matte local hair and sleeve crops when BiRefNet clearly under-segments, review the outline with an aspect-preserving letterbox pass, and let a local WD ViT Tagger v3 describe visible scenery (cherry blossoms, window, couch…) to steer SDXL; **version 2.4.2 centres and enlarges the hair crop on the top of the character and adds same-colour hem / trailing-cloth extension and lower-hem tassel / bead rescue** (additive only; dark dress trains, floor-sweeping hems, hanging tassels), while keeping **2.4.1's conservative costume / accessory rescue pass** that accepts a candidate only when the whole connected component is predominantly light and low-saturation (white ties, sheer hems, flower ornaments, tassels), additive only, avoiding the sofa cushions and branches that 2.4.0 mistook for costume. It also **verifies transparency**: the single `foreground.png` and the copy inside `layers.zip` are reopened and must be RGBA with alpha 0..255; `meta.json` records the transparent / semi / opaque percentages and the UI shows them on a high-contrast checkerboard. Because some viewers show transparency on white, use the **Download person PNG** button (a screenshot is not the transparent file); the ZIP readme explains that `layers.zip` should be sent as a **file**, unzipped on the phone, and `foreground.png` chosen from **Files** in a two-layer theme; Photos / WeChat image compression / JPG conversion drops alpha and turns the cutout white. Everything runs on device — no image or prompt leaves the computer after the initial one-time setup download. Requires Windows, Python 3.10, DSH 0.3.0-rc.4+, and preferably an NVIDIA GPU with 8 GB VRAM. **Heads-up — this is expected:** generation is heavy on RAM and CPU (physical memory can be nearly full on a 16 GB machine and Windows may grow its page file), GPU utilisation is low by design (matting runs on the CPU and SDXL uses CPU offload), VRAM peaks at about 3.2–3.6 GB for SDXL and up to about 7.8 GB during the 12 MP Real-ESRGAN upscale on large images, and the full runtime takes about 10.9 GB of disk (2.4.2 adds no model). Recent results can be sorted by time, loaded in pages and deleted one by one together with their job folder. Run `scripts/setup_runtime.ps1`, then add this folder as a DSH plugin. See the Chinese sections above for details and limitations.

## 贡献者 / Contributors

- **Alan839618** — 项目作者、维护者
- **DeepSeek Harness AI 助手（lead）** — 2.0 / 2.1 / 2.2 / 2.3 / 2.4 / 2.4.1 / 2.4.2 版实现、样图验证、文档与发布准备（AI 编程助手）

> GitHub 的 Contributors 列表按已关联 GitHub 账号的提交作者自动统计；AI 助手没有 GitHub 账号，因此在这里署名致谢。

## 许可

代码：[MIT](LICENSE)。模型与第三方依赖：[docs/THIRD_PARTY.md](docs/THIRD_PARTY.md)。

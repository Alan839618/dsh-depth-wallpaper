# Changelog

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

# 安全策略 · Security Policy

## 支持的版本

| 版本 | 是否接收安全修复 |
| --- | --- |
| 2.4.x | ✅ 支持 |
| 2.3.x | ✅ 支持 |
| 2.2.x 及更早 | ❌ 不再支持，请升级到 2.4.x |

## 报告安全漏洞（请勿公开提交）

本仓库已启用 **GitHub Private Vulnerability Reporting（私密漏洞报告）**。

请通过以下入口私密提交，只有维护者可见：

**https://github.com/Alan839618/dsh-depth-wallpaper/security/advisories/new**

也可以进入仓库的 **Security → Report a vulnerability**。

请不要：在公开 Issue、Pull Request、Discussions 或社交平台披露漏洞细节；在报告中附带真实私人照片、GitHub / API 访问令牌、密码或未脱敏的个人路径。

报告中建议包含：

- 受影响的版本 / 文件 / 组件；
- 复现步骤、实际影响与攻击前提（本地用户？恶意图片？网络位置？）；
- 最小化的复现样例或日志（先脱敏）；
- 你了解的修复建议；
- 是否已告知其他方 / 是否计划公开。

这是个人维护项目，不提供固定 SLA；维护者会尽快确认并评估。在修复发布前，请给维护者合理的处理时间，不要公开披露细节。

## 安全范围

欢迎报告以下方面的安全问题：

- Host 插件 `index.js`：本地 HTTP API、上传大小 / 文件类型处理、任务目录与路径解析、下载响应头、取消任务逻辑；
- 安装与模型脚本 `scripts/setup_runtime.ps1`、`quantize_sdxl.py`、`fetch_sdxl.py`、`download_parallel.py`：下载源 / 重定向 / 临时文件、权限、命令注入、量化加载；
- Client 插件 `client.js`：外部链接、DOM / XSS、上传预览、状态展示；
- 推理流水线 `scripts/pipeline.py`：图片解析、路径处理、临时文件、模型加载、输出目录边界；
- 打包 / 发布：`.github` 配置、依赖锁定、构建脚本中的供应链风险。

以下不属于本仓库的安全漏洞（但仍欢迎反馈）：

- 模型生成内容不符合预期、与原图风格不一致、人物细节不准确等**质量问题** → 请用 Issue 模板中的「问题反馈」；
- 上游模型或第三方依赖本身的漏洞 → 请报告给对应上游，同时欢迎告知本项目以便升级；
- 需要攻击者已经拥有本机管理员 / 当前用户完整控制权限，或已能物理接触设备的问题；
- 仅针对演示样图 / 生成结果的审美意见。

## 安全设计与已知边界

- **图片不上传**：运行时推理、API 与工具均在本机完成；只有首次安装会联网下载依赖和模型。
- **模型来源**：权重由 `scripts/setup_runtime.ps1` 从上游 / 镜像通过 HTTPS 下载，不随仓库分发；SDXL UNet 的 int8 版本由本机 `scripts/quantize_sdxl.py` 从 fp16 权重派生。当前下载校验为 HTTPS + 文件大小阈值，**尚未实现 SHA-256 清单校验**，这是后续可加强的供应链项。
- **本地服务边界**：插件的 `/dsh-depth-wallpaper` 路由依赖 DSH 的同源 / 鉴权层保护，插件自身不监听公网地址。请不要把 DSH 端口直接暴露到不可信网络；如部署在反向代理后，请在 DSH / 代理层控制访问。
- **用户提示词**：`prompt` 仅作为文本进入生成模型，不参与 shell 命令、路径拼接或文件写入。
- **GitHub 安全设置**（维护者开启）：Secret Scanning、Push Protection、Dependabot alerts、Dependabot security updates、CodeQL Code Scanning（默认配置）、Private Vulnerability Reporting、main 分支保护与 release tag 保护规则集。详见 `docs/VERIFICATION.md` 的「安全设置核查」。

## English summary

Please report security issues privately through GitHub Private Vulnerability Reporting:
**https://github.com/Alan839618/dsh-depth-wallpaper/security/advisories/new**

Do **not** open a public issue, PR, or discussion for vulnerabilities, and do not include real private photos, tokens, or unredacted personal paths. Supported versions: 2.4.x (and 2.3.x). This is a personal project without a fixed SLA. Out of scope: quality / accuracy complaints about model outputs, upstream dependency vulnerabilities (report upstream), and attacks requiring an already-compromised local account. The plugin runs entirely locally; only the one-time setup downloads dependencies and model weights. Model downloads currently verify HTTPS and file size, not a pinned SHA-256 manifest.

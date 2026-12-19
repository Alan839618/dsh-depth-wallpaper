#Requires -Version 5.1
<#
.SYNOPSIS
  （重新）准备景深壁纸 2.0 的本机 Python 推理运行时与模型。

.DESCRIPTION
  - 在插件目录下创建 runtime\venv（若不存在）
  - 安装 ONNX Runtime、Pillow / NumPy / SciPy / OpenCV
  - 非 -CpuOnly 时：安装 PyTorch 2.7.1+cu128、diffusers / transformers / accelerate，
    并下载 SDXL Inpainting 0.1（约 6.6 GB，用于 2.0 背景细节重建）
  - 下载抠图模型 BiRefNet HR / Portrait / ISNet Anime、真人二次元分类器、Real-ESRGAN x2
  - 已经存在且大小合格的模型会跳过；可安全地重复运行
  需要 Windows + Python 3.10（`py -3.10` 或 `-Python` 指定解释器）。
  没有 NVIDIA 显卡时使用 -CpuOnly：不安装 PyTorch / SDXL，插件会自动回退到 LaMa 兼容模式。
#>
param(
  [string]$Python = '',
  [switch]$CpuOnly,
  [switch]$ForceModelDownload
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PluginRoot = Split-Path -Parent $PSScriptRoot
$RuntimeDir = Join-Path $PluginRoot 'runtime'
$VenvDir = Join-Path $RuntimeDir 'venv'
$ModelsDir = Join-Path $RuntimeDir 'models'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$PipIndex = 'https://repo.huaweicloud.com/repository/pypi/simple/'
$PipHost = 'repo.huaweicloud.com'
$ScriptsDir = $PSScriptRoot

New-Item -ItemType Directory -Force -Path $RuntimeDir, $ModelsDir | Out-Null

function Get-RemoteFile {
  param(
    [string]$Name,
    [string]$Url,
    [string]$Dest,
    [long]$MinBytes = 1,
    [int]$Threads = 8
  )
  if ((-not $ForceModelDownload) -and (Test-Path -LiteralPath $Dest)) {
    $len = (Get-Item -LiteralPath $Dest).Length
    if ($len -ge $MinBytes) {
      Write-Host ("  ✓ {0} 已存在（{1:N1} MB）" -f $Name, ($len / 1MB))
      return
    }
  }
  Write-Host ("  ↓ {0}" -f $Name)
  if (Test-Path -LiteralPath $Dest) { Remove-Item -LiteralPath $Dest -Force }
  & $VenvPython -u (Join-Path $ScriptsDir 'download_parallel.py') $Url $Dest --threads $Threads
  if ($LASTEXITCODE -ne 0) { throw "下载 $Name 失败（退出码 $LASTEXITCODE）。请检查网络后重试。" }
  $len = (Get-Item -LiteralPath $Dest).Length
  if ($len -lt $MinBytes) { throw "下载的 $Name 不完整（$len 字节 < 最少 $MinBytes 字节）。" }
  Write-Host ("  ✓ {0} 下载完成（{1:N1} MB）" -f $Name, ($len / 1MB))
}

Write-Host '[1/5] 检查 Python 虚拟环境…'
if (-not (Test-Path -LiteralPath $VenvPython)) {
  $base = $Python
  if (-not $base) {
    try { $base = (& py -3.10 -c 'import sys; print(sys.executable)' 2>$null | Select-Object -First 1).Trim() } catch {}
    if (-not $base -or -not (Test-Path -LiteralPath $base)) {
      $cmd = Get-Command python -ErrorAction SilentlyContinue
      if ($cmd) { $base = $cmd.Source }
    }
  }
  if (-not $base -or -not (Test-Path -LiteralPath $base)) {
    throw '找不到 Python 3.10。请用 -Python "C:\path\to\python.exe" 指定一个 Python 3.10 解释器。'
  }
  & $base -m venv $VenvDir
  if ($LASTEXITCODE -ne 0) { throw '创建 venv 失败。' }
}
& $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 60 --retries 3 --upgrade pip
if ($LASTEXITCODE -ne 0) { throw '升级 pip 失败，请检查网络连接。' }

Write-Host '[2/5] 安装基础依赖（ONNX Runtime / 图像处理）…'
if ($CpuOnly) {
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'onnxruntime==1.23.2' 'pillow>=11' 'numpy>=2.1' 'scipy>=1.14' 'opencv-python-headless>=4.10'
} else {
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'onnxruntime-gpu==1.23.2' 'nvidia-cudnn-cu12>=9.10,<10' 'nvidia-cublas-cu12>=12.8' `
    'nvidia-cuda-runtime-cu12>=12.8' 'nvidia-cuda-nvrtc-cu12>=12.8' 'nvidia-cufft-cu12>=11.3' `
    'nvidia-curand-cu12>=10.3' 'pillow>=11' 'numpy>=2.1' 'scipy>=1.14' 'opencv-python-headless>=4.10'
}
if ($LASTEXITCODE -ne 0) { throw '安装基础 Python 依赖失败。' }

if (-not $CpuOnly) {
  Write-Host '[3/5] 安装 PyTorch 2.7.1+cu128 与 diffusers…'
  & $VenvPython -m pip install --disable-pip-version-check --timeout 180 --retries 4 `
    'torch==2.7.1+cu128' --index-url 'https://download.pytorch.org/whl/cu128' --extra-index-url $PipIndex
  if ($LASTEXITCODE -ne 0) { throw '安装 PyTorch CUDA 版本失败。' }
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'diffusers' 'transformers' 'accelerate' 'safetensors' 'huggingface_hub' 'sentencepiece' 'protobuf'
  if ($LASTEXITCODE -ne 0) { throw '安装 diffusers / transformers 失败。' }
} else {
  Write-Host '[3/5] -CpuOnly：跳过 PyTorch / diffusers / SDXL 下载（仅兼容模式）。'
}

Write-Host '[4/5] 下载抠图、分类与细节增强模型…'
$hf = 'https://hf-mirror.com'
Get-RemoteFile 'BiRefNet HR Matting（高清抠图，MIT）' `
  'https://www.modelscope.cn/models/dragonsoar/imging-background-removal/resolve/master/birefnet-hr-matting-fp16.onnx' `
  (Join-Path $ModelsDir 'birefnet_hr_matting_fp16.onnx') 380MB 4
Get-RemoteFile 'BiRefNet Portrait（快速真人抠图，MIT）' `
  'https://www.modelscope.cn/models/onnx-community/BiRefNet-portrait-ONNX/resolve/master/onnx/model_fp16.onnx' `
  (Join-Path $ModelsDir 'birefnet_portrait_fp16.onnx') 420MB 4
Get-RemoteFile 'ISNet Anime（二次元人物分割，Apache-2.0）' `
  "$hf/skytnt/anime-seg/resolve/main/isnetis.onnx" `
  (Join-Path $ModelsDir 'isnet_anime.onnx') 150MB 6
Get-RemoteFile '二次元 / 真人分类器（MobileNetV3）' `
  "$hf/deepghs/anime_real_cls/resolve/main/mobilenetv3_v1.4_dist/model.onnx" `
  (Join-Path $ModelsDir 'anime_real_mobilenet.onnx') 15MB 6
$metaPath = Join-Path $ModelsDir 'anime_real_meta.json'
if ($ForceModelDownload -or -not (Test-Path -LiteralPath $metaPath)) {
  Invoke-WebRequest -Uri "$hf/deepghs/anime_real_cls/resolve/main/mobilenetv3_v1.4_dist/meta.json" -OutFile $metaPath -TimeoutSec 60
}
Get-RemoteFile 'Real-ESRGAN x2（高清档细节增强，BSD-3-Clause 权重）' `
  "$hf/facefusion/models-3.0.0/resolve/main/real_esrgan_x2_fp16.onnx" `
  (Join-Path $ModelsDir 'real_esrgan_x2_fp16.onnx') 30MB 6
Get-RemoteFile 'LaMa 动态模型（结构与色调锚点 / 兼容模式，Apache-2.0）' `
  'https://www.modelscope.cn/models/leiouliya/big-lama-onnx-dynamic/resolve/master/big-lama-dyn.onnx' `
  (Join-Path $ModelsDir 'biglama_dynamic.onnx') 90MB 4

if (-not $CpuOnly) {
  Write-Host '[5/5] 下载 SDXL Inpainting 0.1（约 6.6 GB，首次较久）…'
  $SdxlDir = Join-Path $ModelsDir 'sdxl-inpaint'
  $sdxlWeight = Join-Path $SdxlDir 'unet\diffusion_pytorch_model.fp16.safetensors'
  $needSdxl = $ForceModelDownload -or -not (Test-Path -LiteralPath $sdxlWeight) -or `
    ((Get-Item -LiteralPath $sdxlWeight -ErrorAction SilentlyContinue).Length -lt 4GB)
  if ($needSdxl) {
    & $VenvPython -u (Join-Path $ScriptsDir 'fetch_sdxl.py') --out $SdxlDir --threads 8
    if ($LASTEXITCODE -ne 0) { throw '下载 SDXL 模型失败。请检查网络后重试。' }
  } else {
    Write-Host '  ✓ SDXL Inpainting 已存在，跳过下载'
  }
} else {
  Write-Host '[5/5] -CpuOnly：跳过 SDXL Inpainting / base UNet 下载。'
}

Write-Host ''
Write-Host '完成。可以回到 DSH 的 设置 → 景深壁纸，或在对话输入框下方点击「景深壁纸」。'
Write-Host ('运行时目录：' + $RuntimeDir)
if ($CpuOnly) {
  Write-Host '提示：当前为 CPU 兼容模式，生成式场景重建不可用；背景会由 LaMa 补全，细节较少。'
}

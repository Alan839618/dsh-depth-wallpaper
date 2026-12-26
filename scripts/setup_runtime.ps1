#Requires -Version 5.1
<#
.SYNOPSIS
  （重新）准备景深壁纸 2.4.2 的本机 Python 推理运行时与模型。

.DESCRIPTION
  - 在插件目录下创建 runtime\venv（若不存在）
  - 安装 ONNX Runtime、Pillow / NumPy / SciPy（不再安装未使用的 OpenCV）
  - 非 -CpuOnly 时：安装 PyTorch 2.7.1+cu128、diffusers / transformers / accelerate、
    optimum-quanto，并下载 SDXL Inpainting 0.1（约 6.6 GB）
  - 默认把 SDXL UNet 量化为 int8（约 4.9 GB -> 2.45 GB，画质几乎无损），
    并删除原 fp16 UNet；加 -NoQuantize 可保留完整 fp16
  - 下载抠图模型 BiRefNet HR / Portrait / ISNet Anime、真人二次元分类器、Real-ESRGAN x2
  - WD ViT Tagger v3（场景识别，约 360 MB），未填写背景描述时用来识别
    二次元原图里可见的场景元素（樱花、窗、沙发…）；缺失时会自动跳过，不影响出图
  - 2.4 / 2.4.1 / 2.4.2 不新增模型：服饰补全、同色衣摆延展与垂饰回收复用 BiRefNet HR / ISNet Anime 的输出（以及原图颜色）做后处理
  - 复用 PyTorch 自带的 CUDA / cuDNN 库给 ONNX Runtime，不再安装约 2.4 GB 的 nvidia-* 包；
    升级时自动卸载旧的重复副本
  - 清理 torch 的 .lib / 头文件与 __pycache__（约 1 GB，仅构建期使用；保留 torch/testing，
    因为 torch 自身在 import 时会用到它）
  - 已经存在且大小合格的模型会跳过；可安全地重复运行
  需要 Windows + Python 3.10（`py -3.10` 或 `-Python` 指定解释器）。
  没有 NVIDIA 显卡时使用 -CpuOnly：不安装 PyTorch / SDXL，插件会自动回退到 LaMa 兼容模式。
#>
param(
  [string]$Python = '',
  [switch]$CpuOnly,
  [switch]$NoQuantize,
  [switch]$ForceModelDownload
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PYTHONDONTWRITEBYTECODE = '1'
$PluginRoot = Split-Path -Parent $PSScriptRoot
$RuntimeDir = Join-Path $PluginRoot 'runtime'
$VenvDir = Join-Path $RuntimeDir 'venv'
$ModelsDir = Join-Path $RuntimeDir 'models'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$SitePackages = Join-Path $VenvDir 'Lib\site-packages'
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

function Get-DirSizeMB {
  param([string]$Path)
  if (-not (Test-Path -LiteralPath $Path)) { return 0 }
  $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
  if (-not $sum) { return 0 }
  return [math]::Round($sum / 1MB, 0)
}

Write-Host '[1/6] 检查 Python 虚拟环境…'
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

Write-Host '[2/6] 安装基础依赖（ONNX Runtime / 图像处理）…'
if ($CpuOnly) {
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'onnxruntime==1.23.2' 'pillow>=11' 'numpy>=2.1' 'scipy>=1.14'
} else {
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'onnxruntime-gpu==1.23.2' 'pillow>=11' 'numpy>=2.1' 'scipy>=1.14'
}
if ($LASTEXITCODE -ne 0) { throw '安装基础 Python 依赖失败。' }

if (-not $CpuOnly) {
  Write-Host '[3/6] 安装 PyTorch 2.7.1+cu128、diffusers 与 optimum-quanto…'
  & $VenvPython -m pip install --disable-pip-version-check --timeout 180 --retries 4 `
    'torch==2.7.1+cu128' --index-url 'https://download.pytorch.org/whl/cu128' --extra-index-url $PipIndex
  if ($LASTEXITCODE -ne 0) { throw '安装 PyTorch CUDA 版本失败。' }
  & $VenvPython -m pip install -i $PipIndex --trusted-host $PipHost --disable-pip-version-check --timeout 90 --retries 4 `
    'diffusers' 'transformers' 'accelerate' 'safetensors' 'huggingface_hub' 'sentencepiece' 'protobuf' 'optimum-quanto>=0.2.6'
  if ($LASTEXITCODE -ne 0) { throw '安装 diffusers / transformers / optimum-quanto 失败。' }
} else {
  Write-Host '[3/6] -CpuOnly：跳过 PyTorch / diffusers / SDXL 下载（仅兼容模式）。'
}

Write-Host '[4/6] 下载抠图、分类与细节增强模型…'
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
Get-RemoteFile 'WD ViT Tagger v3（二次元场景识别，Apache-2.0）' `
  "$hf/SmilingWolf/wd-vit-tagger-v3/resolve/main/model.onnx" `
  (Join-Path $ModelsDir 'wd-vit-tagger-v3.onnx') 300MB 4
$taggerTagsPath = Join-Path $ModelsDir 'wd-vit-tagger-v3.tags.csv'
if ($ForceModelDownload -or -not (Test-Path -LiteralPath $taggerTagsPath)) {
  Invoke-WebRequest -Uri "$hf/SmilingWolf/wd-vit-tagger-v3/resolve/main/selected_tags.csv" -OutFile $taggerTagsPath -TimeoutSec 60
}
$metaPath = Join-Path $ModelsDir 'anime_real_meta.json'
if ($ForceModelDownload -or -not (Test-Path -LiteralPath $metaPath)) {
  Invoke-WebRequest -Uri "$hf/deepghs/anime_real_cls/resolve/main/mobilenetv3_v1.4_dist/meta.json" -OutFile $metaPath -TimeoutSec 60
}
Get-RemoteFile 'Real-ESRGAN x2（细节增强，BSD-3-Clause 权重）' `
  "$hf/facefusion/models-3.0.0/resolve/main/real_esrgan_x2_fp16.onnx" `
  (Join-Path $ModelsDir 'real_esrgan_x2_fp16.onnx') 30MB 6
Get-RemoteFile 'LaMa 动态模型（兼容模式回退，Apache-2.0）' `
  'https://www.modelscope.cn/models/leiouliya/big-lama-onnx-dynamic/resolve/master/big-lama-dyn.onnx' `
  (Join-Path $ModelsDir 'biglama_dynamic.onnx') 90MB 4

$SdxlDir = Join-Path $ModelsDir 'sdxl-inpaint'
$sdxlWeight = Join-Path $SdxlDir 'unet\diffusion_pytorch_model.fp16.safetensors'
$sdxlInt8Weight = Join-Path $SdxlDir 'unet-int8\diffusion_pytorch_model.safetensors'
if (-not $CpuOnly) {
  Write-Host '[5/6] 下载 SDXL Inpainting 0.1（约 6.6 GB，首次较久）…'
  $needSdxl = $ForceModelDownload -or ((-not (Test-Path -LiteralPath $sdxlWeight)) -and (-not (Test-Path -LiteralPath $sdxlInt8Weight)))
  if ($needSdxl) {
    & $VenvPython -u (Join-Path $ScriptsDir 'fetch_sdxl.py') --out $SdxlDir --threads 8
    if ($LASTEXITCODE -ne 0) { throw '下载 SDXL 模型失败。请检查网络后重试。' }
  } else {
    Write-Host '  ✓ SDXL Inpainting 已存在（fp16 或 int8），跳过下载'
  }
  if ($NoQuantize) {
    Write-Host '  -NoQuantize：保留完整 fp16 UNet（约 4.9 GB）'
  } else {
    Write-Host '  正在把 UNet 量化为 int8（约 4.9 GB -> 2.45 GB，画质几乎无损）…'
    $qargs = @('--sdxl-dir', $SdxlDir)
    if ($ForceModelDownload) { $qargs += '--force' }
    & $VenvPython -u (Join-Path $ScriptsDir 'quantize_sdxl.py') @qargs
    if ($LASTEXITCODE -ne 0) {
      if (Test-Path -LiteralPath $sdxlWeight) {
        Write-Warning 'int8 量化未完成，将继续使用 fp16 UNet（功能不受影响，仅体积更大）。'
      } else {
        throw 'int8 量化失败，且找不到可回退的 fp16 UNet。'
      }
    }
  }
} else {
  Write-Host '[5/6] -CpuOnly：跳过 SDXL Inpainting 下载与量化。'
}

Write-Host '[6/6] 清理重复运行库与构建文件…'
# 2.0 及更早版本安装了与 torch/lib 重复的 nvidia-* 包与未使用的 OpenCV；
# 升级时卸载它们。新安装不再安装，这里全部忽略未安装时的退出码。
$oldPackages = @(
  'opencv-python-headless',
  'nvidia-cudnn-cu12', 'nvidia-cublas-cu12', 'nvidia-cuda-runtime-cu12',
  'nvidia-cuda-nvrtc-cu12', 'nvidia-cufft-cu12', 'nvidia-curand-cu12', 'nvidia-nvjitlink-cu12'
)
# Windows PowerShell 5.1 会把原生命令写到 stderr 的 "not installed" 警告当成
# 终止错误（配合 $ErrorActionPreference='Stop'），因此这里临时改为 Continue。
$prevErrorAction = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
foreach ($pkg in $oldPackages) {
  & $VenvPython -m pip uninstall -y $pkg 2>$null | Out-Null
}
$ErrorActionPreference = $prevErrorAction
if (Test-Path -LiteralPath $SitePackages) {
  foreach ($legacy in @('nvidia', 'cv2')) {
    $legacyPath = Join-Path $SitePackages $legacy
    if (Test-Path -LiteralPath $legacyPath) {
      Remove-Item -LiteralPath $legacyPath -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
  # 只被 C++ 扩展 / 编译使用，本插件运行期不需要。
  $torchDir = Join-Path $SitePackages 'torch'
  if (Test-Path -LiteralPath (Join-Path $torchDir 'lib')) {
    Get-ChildItem -LiteralPath (Join-Path $torchDir 'lib') -Filter '*.lib' -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  }
  # 注意：torch/testing 不能删，torch 在 import 时会被 gradcheck 等导入；
  # 这里只删仅用于 C++ 扩展构建的 .lib 与头文件。
  foreach ($buildDir in @('include')) {
    $bp = Join-Path $torchDir $buildDir
    if (Test-Path -LiteralPath $bp) { Remove-Item -LiteralPath $bp -Recurse -Force -ErrorAction SilentlyContinue }
  }
  Get-ChildItem -LiteralPath $SitePackages -Directory -Recurse -Filter '__pycache__' -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
}

$venvMB = Get-DirSizeMB $VenvDir
$modelsMB = Get-DirSizeMB $ModelsDir
$totalGB = [math]::Round(($venvMB + $modelsMB) / 1024, 2)
Write-Host ''
Write-Host '完成。可以回到 DSH 的 设置 → 景深壁纸，或在对话输入框下方点击「景深壁纸」。'
Write-Host ('运行时目录：' + $RuntimeDir)
Write-Host ("当前运行时占用：约 {0} GB（venv {1} MB + 模型 {2} MB）" -f $totalGB, $venvMB, $modelsMB)
Write-Host '已移除重复 CUDA 库、OpenCV、torch 构建文件，并默认使用 int8 UNet；插件代码本身不足 1 MB。'
if ($CpuOnly) {
  Write-Host '提示：当前为 CPU 兼容模式，生成式场景重建不可用；背景会由 LaMa 补全，细节较少。'
}

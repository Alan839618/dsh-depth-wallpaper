window.__ModuleLoader__.load({
  id: '@local/dsh-depth-wallpaper',
  factory(require) {
    const React = require('react');
    const h = React.createElement;
    const { useState, useEffect, useRef } = React;
    const NS = '@local/dsh-depth-wallpaper';
    const API = '/dsh-depth-wallpaper/api';
    const FEEDBACK_URL = 'https://github.com/Alan839618/dsh-depth-wallpaper/issues/new/choose';

    // -----------------------------------------------------------------------
    // 文案：通过 Client locale 服务注册；绑定失败时回退到本地字典。
    // -----------------------------------------------------------------------
    const dictZh = {
      entry: '景深壁纸',
      entryAria: '打开景深壁纸工具',
      nav: '景深壁纸',
      title: '景深壁纸',
      subtitle: '把真人照片或二次元插画，拆成「人物层 + 场景层」两层独立图片 · 2.5.0 内存 / 存储优化 · 输出与 2.4.2 逐字节一致 · 透明 PNG 校验 · 最近生成排序 / 删除',
      badgeLocal: '本地离线处理',
      badgeRes: '原图分辨率',
      close: '关闭',
      introTitle: '选择一张含人物的照片或二次元插画',
      introBody: '插件会把人物连同发丝、衣摆、衣带、饰品抠成透明人物层；二次元高清档会自动做「漏抠检测 → 局部二次抠图 → 等比构图复核」，并保留 2.4.2 的居中放大发丝框、同色衣摆 / 拖尾延展、下摆流苏 / 珠串回收与 2.4.1 的保守浅色服饰补全（避免把沙发靠垫、枝干等背景误带入）。2.5.0 不新增功能，专注降低运行内存与磁盘占用（低内存 BiRefNet ONNX 会话、torch/CUDA 延迟加载、Real-ESRGAN 分配策略收紧；实测输出与 2.4.2 逐字节一致），并校验人物层单文件与 ZIP 内都是真正的 RGBA 透明 PNG。未填写背景描述时会自动识别可见背景里的场景元素（樱花、窗、沙发等），让 SDXL 补出的背景更符合原图逻辑；「最近生成」可按时间排序、加载更多，并逐条删除旧结果。',
      dropTitle: '拖入图片，或点击选择',
      dropHint: '支持 JPG / PNG / WebP / BMP · 最大 {mb} MB',
      qualityTitle: '重建档位',
      qualityHigh: '高清重建',
      qualityHighBadge: '推荐',
      qualityHighDesc: 'BiRefNet HR 2048 抠图（二次元自动局部精修 + 保守服饰补全 + 同色衣摆延展 + 流苏 / 垂饰回收）+ SDXL 3MP/28 步重建 + Real-ESRGAN ×2',
      qualityHighTime: '约 5–8 分钟（二次元精修时 10–12 分钟）',
      qualityFast: '快速重建',
      qualityFastDesc: '快速抠图 + SDXL 2.5MP/16 步重建 + Real-ESRGAN ×2，速度更快',
      qualityFastTime: '约 2.5–4 分钟',
      subjectTitle: '人物类型',
      subjectAuto: '自动识别',
      subjectAutoDesc: '按画面判断真人 / 二次元',
      subjectReal: '真人照片',
      subjectRealDesc: '摄影 / 写实人物',
      subjectAnime: '二次元',
      subjectAnimeDesc: '插画 / 动漫人物',
      promptTitle: '背景描述（可选）',
      promptPlaceholder: '例如：海边、蓝天、白色浪花；或英文 sunny beach, turquoise ocean waves',
      promptHint: '只描述背景，不要写人物；留空时二次元图会自动识别可见背景里的场景元素（樱花、窗、沙发等）来约束补全，真人图按周围可见背景延展。描述越具体，补全的内容越接近你的预期。',
      promptTooLong: '背景描述最多 400 个字符。',
      envChecking: '正在检查本地算法环境…',
      envBad: '本地算法环境不完整：请确认插件目录中的 runtime/venv 与模型文件存在，或运行 scripts/setup_runtime.ps1。',
      start: '开始生成两层图片',
      uploading: '正在上传照片…',
      selectedTitle: '准备生成',
      change: '重新选择',
      selectedNote: '人物层为真正透明的 RGBA PNG（透明区在棋盘格上显示）；场景层只替换人物遮罩区域，遮罩外的背景像素保持原样。',
      keepNote: '生成时可关闭窗口——任务会继续在后台运行，回来后仍可查看进度。',
      recentTitle: '最近生成',
      recentEmpty: '还没有生成记录',
      recentLayers: '2 层',
      recentCount: '共 {n} 条',
      recentSortAria: '最近生成排序方式',
      recentSortNewest: '最新在前',
      recentSortOldest: '最早在前',
      recentOpenAria: '打开「{name}」的生成结果',
      recentDelete: '删除',
      recentDeleteAria: '删除「{name}」这次的生成结果',
      recentDeleteConfirm: '删除这次生成？',
      recentDeleteConfirmName: '删除「{name}」？',
      recentDeleteDisk: '人物层、场景层、ZIP、输入副本与日志都会从磁盘删除，无法恢复。',
      recentDeleteYes: '确认删除',
      recentDeleteNo: '取消',
      recentDeleting: '正在删除…',
      recentDeleteFailed: '删除失败，请稍后重试。',
      recentDeleteActive: '该任务仍在生成中，请等它完成后再删除。',
      recentDeletePending: '这条记录正在删除中，请稍候…',
      recentLoading: '正在读取…',
      recentLoadFailed: '读取历史记录失败，请稍后重试。',
      recentRetry: '重试',
      recentMore: '加载更多（还有 {n} 条）',
      recentMoreLoading: '正在加载…',
      runningTitle: '正在制作景深壁纸',
      step1: '人物抠图',
      step1Desc: '识别轮廓、发丝与半透明边缘',
      step2: '重建背景',
      step2Desc: 'SDXL 以 3MP 高分辨率重建清晰场景与纹理',
      step3: '细节增强与合成',
      step3Desc: 'Real-ESRGAN ×2 提升细节，边界调色并无缝合成',
      runningCancel: '取消任务',
      cancelling: '正在取消…',
      runningTip: '高清重建约 5–8 分钟（二次元触发自动精修时约 10–12 分钟），快速重建约 2.5–4 分钟（首次加载模型会稍慢）。请保持应用运行，关闭窗口不会丢失任务。',
      runningResource: '生成时 CPU 仍会明显占用，GPU 利用率偏低属正常；2.5.0 已大幅降低内存峰值（高清二次元 E2E worker 峰值工作集约 8.72 GB、峰值提交约 15.22 GB，2.4.2 约 11.79 GB / 42.01 GB），但大图显存仍可能接近 8 GB；请不要同时运行第二个任务，也暂时不要关闭 DSH。',
      doneTitle: '两层图片已生成',
      doneSubtitle: '{w} × {h} · {quality} · {subject} · 用时 {time}',
      fgTitle: '人物层',
      fgBadge: 'RGBA · 透明背景',
      fgDesc: '只有人物、发丝、服饰与饰品；棋盘格处为透明区。',
      fgAlphaStats: '透明通道已校验：全透明 {transparent}% · 半透明边缘 {semi}% · 不透明 {opaque}%',
      fgAlphaHint: '白底 / 黑底只是查看器给透明区垫的底色。请点下方「下载人物层 PNG」保存原始文件，不要把预览截图或相册另存图拿来用；若手机上上层盖住了背景，请用文件管理选择原始 PNG（JPG 或微信图片压缩会丢失透明通道）。',
      bgTitle: '场景层',
      bgBadge: 'RGB · 完整背景',
      bgDesc: '原人物区域已由生成式 AI 重建；遮罩外的背景保持原样。',
      downloadFg: '下载人物层 PNG',
      downloadBg: '下载场景层 PNG',
      downloadZip: '下载两层压缩包 ZIP',
      again: '再做一张',
      doneNote: '两张图尺寸完全一致，请保持原始分辨率一起使用；不要单独缩放或裁剪。',
      warnTitle: '提示',
      errorTitle: '这次没有生成成功',
      retry: '重试',
      chooseAgain: '重新选择照片',
      errorUnknown: '发生未知错误，请重试。',
      jobLost: '任务已不存在，可能已被清理或服务已重启。请重新选择照片再试。',
      sessionExpired: '会话已失效，请刷新页面后再试。',
      pollFailed: '无法获取任务进度。任务可能仍在后台运行，请重新打开此窗口或刷新页面。',
      cancelledTitle: '已取消',
      cancelledText: '本次任务已取消，没有生成新的图片。',
      recheck: '重新检查',
      envUnreachable: '无法连接本地算法服务。请确认 DSH 仍在运行，然后重试。',
      envDegraded: '生成式场景重建模型尚未就绪：本次会自动回退到兼容补全（背景细节会少一些）。如需完整效果，请运行 scripts/setup_runtime.ps1 后重新检查。',
      errorFileType: '请选择 JPG、PNG、WebP 或 BMP 图片。',
      errorFileSize: '图片超过了 {mb} MB 的大小限制。',
      errorRead: '无法读取这张图片，请换一张再试。',
      footerLocal: '全部计算在本机完成，照片不会上传到网络。',
      feedbackLink: '反馈问题',
      feedbackAria: '在 GitHub 上反馈问题或建议（在新窗口打开）',
      resourceTitle: '资源占用提示（正常现象）',
      resourceRam: '内存 / CPU：2.5.0 已显著降低峰值——高清档 CPU 抠图仍是最高阶段（1280×2560 样图实测 worker 峰值工作集约 8.72 GB、提交约 15.22 GB；2.4.2 约 11.79 GB / 42.01 GB）。CPU 占用仍高，请先关闭其他占内存的程序，不要同时运行多个任务。',
      resourceGpu: 'GPU / 显存：GPU 利用率偏低是正常的（人物抠图在 CPU 上跑，SDXL 用 CPU offload 按需加载）；SDXL 显存峰值约 3.2–3.6 GB，大图上采样阶段 nvidia-smi 可能显示约 7.8 GB（8 GB 卡接近占满但能完成）。',
      resourceDisk: '硬盘：完整运行时经安全清理与 NTFS 透明压缩后实际约占 9.1 GB（逻辑大小约 10.5 GB；2.4.2 约 10.9 GB 逻辑大小）；首次安装 / 量化仍需临时空间；历史输出不会自动删除，可以在「最近生成」里按时间排序、逐条删除并释放磁盘（会永久删除该次输出的全部文件）。',
      qualityHighShort: '高清重建',
      qualityFastShort: '快速重建',
      badgeGen: '2.5.0 · 内存 / 存储优化 · 输出不变',
      previewFgAlt: '人物层预览：透明背景上的抠出人物',
      previewBgAlt: '场景层预览：补全后的完整背景',
      uploadingFailed: '上传失败，请重试。',
    };
    const dictEn = {
      entry: 'Depth wallpaper',
      entryAria: 'Open depth wallpaper tool',
      nav: 'Depth wallpaper',
      title: 'Depth wallpaper',
      subtitle: 'Split a photo or anime illustration into two aligned layers · 2.5.0 memory / disk optimisation · byte-identical output · verified transparent PNG · sortable, deletable recent results',
      badgeLocal: 'On-device',
      badgeRes: 'Original resolution',
      close: 'Close',
      introTitle: 'Choose a photo or anime illustration with a character',
      introBody: 'The character — including hair, clothing edges, ties and accessories — is cut out as a transparent layer. High-quality anime jobs run a leak-detection → local re-matting → aspect-preserving review pass to recover long hair, big sleeves and hem; 2.4.2’s centred enlarged hair crop, same-colour hem extension and lower-hem tassel / bead rescue plus 2.4.1’s conservative light-costume rescue are all retained. 2.5.0 adds no features: it cuts runtime memory and disk use (low-memory BiRefNet ONNX sessions, lazy torch/CUDA loading, tighter Real-ESRGAN CUDA allocation; tested output is byte-identical to 2.4.2), and verifies that both the person PNG and the one inside the ZIP are true RGBA transparent PNGs. When no background description is given it reads the visible scene (cherry blossoms, window, couch…) to steer SDXL so the rebuilt background fits the original scene logic. Recent results can be sorted by time, loaded in pages and deleted one by one.',
      dropTitle: 'Drop an image here, or click to choose',
      dropHint: 'JPG / PNG / WebP / BMP · up to {mb} MB',
      qualityTitle: 'Reconstruction quality',
      qualityHigh: 'High-quality rebuild',
      qualityHighBadge: 'Recommended',
      qualityHighDesc: 'BiRefNet HR 2048 matte (auto anime local refinement + conservative costume rescue + same-colour hem extension + tassel / hanging-ornament recovery) + SDXL 3MP/28-step reconstruction + Real-ESRGAN ×2',
      qualityHighTime: 'about 5–8 minutes (10–12 with anime refinement)',
      qualityFast: 'Fast rebuild',
      qualityFastDesc: 'Fast matte + SDXL 2.5MP/16-step reconstruction + Real-ESRGAN ×2',
      qualityFastTime: 'about 2.5–4 minutes',
      subjectTitle: 'Character / image type',
      subjectAuto: 'Auto detect',
      subjectAutoDesc: 'Photo or anime, chosen from the image',
      subjectReal: 'Photo',
      subjectRealDesc: 'Realistic photo or person',
      subjectAnime: 'Anime',
      subjectAnimeDesc: 'Illustration or anime character',
      promptTitle: 'Background description (optional)',
      promptPlaceholder: 'e.g. sunny beach, turquoise ocean waves, blue sky, sea foam',
      promptHint: 'Describe only the background, not the character. Leave empty and anime images auto-read visible scene elements (cherry blossoms, window, couch…) to steer the rebuild; photos continue whatever is visible around the subject. More specific wording gives you more control.',
      promptTooLong: 'Background description must be 400 characters or fewer.',
      envChecking: 'Checking the local runtime…',
      envBad: 'Local runtime is incomplete. Check runtime/venv and the models, or run scripts/setup_runtime.ps1.',
      start: 'Generate both layers',
      uploading: 'Uploading photo…',
      selectedTitle: 'Ready to generate',
      change: 'Choose another',
      selectedNote: 'The person layer is a true RGBA PNG (the checkerboard shows transparent areas). Only the person mask is replaced in the scene layer; all pixels outside it stay untouched.',
      keepNote: 'You may close this window while it runs — the job continues in the background and you can reopen it here.',
      recentTitle: 'Recent results',
      recentEmpty: 'No results yet',
      recentLayers: '2 layers',
      recentCount: '{n} total',
      recentSortAria: 'Sort recent results',
      recentSortNewest: 'Newest first',
      recentSortOldest: 'Oldest first',
      recentOpenAria: 'Open the result for {name}',
      recentDelete: 'Delete',
      recentDeleteAria: 'Delete the result for {name}',
      recentDeleteConfirm: 'Delete this result?',
      recentDeleteConfirmName: 'Delete “{name}”?',
      recentDeleteDisk: 'Person layer, scene layer, ZIP, input copy and logs are removed from disk. This cannot be undone.',
      recentDeleteYes: 'Delete forever',
      recentDeleteNo: 'Cancel',
      recentDeleting: 'Deleting…',
      recentDeleteFailed: 'Could not delete this result. Please try again.',
      recentDeleteActive: 'This job is still running. Wait until it finishes before deleting.',
      recentDeletePending: 'This result is already being deleted. Please wait…',
      recentLoading: 'Loading…',
      recentLoadFailed: 'Could not load recent results. Please try again.',
      recentRetry: 'Retry',
      recentMore: 'Load more ({n} left)',
      recentMoreLoading: 'Loading…',
      runningTitle: 'Creating your depth wallpaper',
      step1: 'Person matte',
      step1Desc: 'Outline, hair and soft edges',
      step2: 'Rebuild background',
      step2Desc: 'SDXL rebuilds a sharp scene at 3MP from a clean background guide',
      step3: 'Enhance & compose',
      step3Desc: 'Real-ESRGAN ×2 detail, boundary colour match and seamless composite',
      runningCancel: 'Cancel job',
      cancelling: 'Cancelling…',
      runningTip: 'High-quality rebuild takes about 5–8 minutes (10–12 when anime auto-refinement triggers); fast about 2.5–4 minutes (the first model load adds a little time). Keep the app running — closing the window does not lose the job.',
      runningResource: 'CPU use still rises sharply during a run and low GPU utilisation is normal. 2.5.0 lowers memory peaks substantially (high-quality anime end-to-end on our test image: worker peak working set about 8.72 GB vs 11.79 GB in 2.4.2; peak commit about 15.22 GB vs 42.01 GB), though VRAM can approach 8 GB on large images. Do not start a second job at the same time or close DSH while it runs.',
      doneTitle: 'Both layers are ready',
      doneSubtitle: '{w} × {h} · {quality} · {subject} · {time}',
      fgTitle: 'Person layer',
      fgBadge: 'RGBA · transparent',
      fgDesc: 'Only the person, hair, clothing and accessories; the checkerboard is transparent.',
      fgAlphaStats: 'Alpha channel verified: {transparent}% fully transparent · {semi}% soft edge · {opaque}% opaque',
      fgAlphaHint: 'White or black behind the cutout is just the viewer painting over transparency. Use the “Download person PNG” button below and do not use a screenshot or a photo-album re-save; if the upper layer covers the background on a phone, pick the original PNG from Files (JPG or image compression drops alpha).',
      bgTitle: 'Scene layer',
      bgBadge: 'RGB · full background',
      bgDesc: 'The occluded area is reconstructed by generative AI; pixels outside the mask stay untouched.',
      downloadFg: 'Download person PNG',
      downloadBg: 'Download scene PNG',
      downloadZip: 'Download both as ZIP',
      again: 'Make another',
      doneNote: 'Both files share exactly the same dimensions. Keep them at original resolution and do not crop or resize one separately.',
      warnTitle: 'Note',
      errorTitle: 'Generation did not succeed',
      retry: 'Retry',
      chooseAgain: 'Choose another photo',
      errorUnknown: 'Something went wrong. Please try again.',
      jobLost: 'This job no longer exists. It may have been cleaned up or the service restarted. Choose the photo again.',
      sessionExpired: 'Your session has expired. Refresh the page and try again.',
      pollFailed: 'Could not fetch progress. The job may still be running in the background; reopen this window or refresh the page.',
      cancelledTitle: 'Cancelled',
      cancelledText: 'This job was cancelled and no new images were generated.',
      recheck: 'Check again',
      envUnreachable: 'Could not reach the local runtime. Make sure DSH is still running and try again.',
      envDegraded: 'The generative scene model is not ready. Jobs will fall back to classic inpainting with less background detail. Run scripts/setup_runtime.ps1 for full quality, then check again.',
      errorFileType: 'Choose a JPG, PNG, WebP or BMP image.',
      errorFileSize: 'This photo exceeds the {mb} MB limit.',
      errorRead: 'This image could not be read. Try another one.',
      footerLocal: 'Everything runs locally on this computer. Photos are never uploaded to the internet.',
      feedbackLink: 'Feedback',
      feedbackAria: 'Report a problem or suggest an improvement on GitHub (opens in a new tab)',
      resourceTitle: 'Resource use (this is expected)',
      resourceRam: 'RAM / CPU: 2.5.0 lowers the peak substantially — the high-quality anime CPU matte still uses the most (worker peak working set about 8.72 GB and commit about 15.22 GB on our 1280×2560 test; 2.4.2 was about 11.79 GB / 42.01 GB). CPU use is still high; close other memory-heavy apps and do not run several jobs at once.',
      resourceGpu: 'GPU / VRAM: low GPU utilisation is normal (matting runs on the CPU and SDXL uses CPU offload). SDXL peaks at about 3.2–3.6 GB; the upscale stage for large images can show about 7.8 GB in nvidia-smi, nearly filling an 8 GB card (it completes in our tests).',
      resourceDisk: 'Disk: the full runtime is about 9.1 GB on disk after safe cleanup and NTFS transparent compression (logical size about 10.5 GB; 2.4.2 was about 10.9 GB logical). The first install / quantization still needs temporary space. Old results are not deleted automatically; sort them by time and delete them one by one under Recent results to free disk space (this permanently removes every file of that result).',
      qualityHighShort: 'High-quality rebuild',
      qualityFastShort: 'Fast rebuild',
      badgeGen: '2.5.0 · memory / disk optimisation · byte-identical output',
      previewFgAlt: 'Person layer preview on a checkerboard',
      previewBgAlt: 'Scene layer preview with reconstructed background',
      uploadingFailed: 'Upload failed. Please try again.',
    };

    function formatText(template, params) {
      let text = template == null ? '' : String(template);
      if (params) {
        text = text.replace(/\{([A-Za-z0-9_]+)\}/g, (match, key) => (key in params ? String(params[key]) : match));
      }
      return text;
    }

    function makeTranslator(ctx) {
      const bound = (() => {
        try {
          return ctx.locale.bind(NS);
        } catch {
          return null;
        }
      })();
      return (key, params) => {
        let active = 'zh-CN';
        try {
          const snap = ctx.locale.getSnapshot();
          active = String(snap?.locale || snap?.active || snap?.preferred || 'zh-CN');
        } catch {}
        const fallback = active.toLowerCase().startsWith('en') ? dictEn : dictZh;
        let value;
        try {
          if (bound) value = bound(key);
        } catch {}
        if (typeof value !== 'string' || !value || value === key) value = fallback[key] ?? dictZh[key] ?? key;
        return formatText(value, params);
      };
    }

    // -----------------------------------------------------------------------
    // 弹窗开关的极简共享 store（Composer 入口和 shell.overlay 在不同槽位）
    // -----------------------------------------------------------------------
    const ui = { open: false, listeners: new Set(), activeJobId: null, uploading: false };
    function setOverlayOpen(value) {
      const next = Boolean(value);
      if (ui.open === next) return;
      ui.open = next;
      for (const listener of ui.listeners) {
        try {
          listener();
        } catch {}
      }
    }
    function useOverlayOpen() {
      const [open, setOpen] = useState(ui.open);
      useEffect(() => {
        const listener = () => setOpen(ui.open);
        ui.listeners.add(listener);
        return () => ui.listeners.delete(listener);
      }, []);
      return open;
    }

    function qualityLabel(t, q) {
      return q === 'fast' ? t('qualityFastShort') : t('qualityHighShort');
    }
    function subjectLabel(t, subject, auto) {
      const base = subject === 'anime' ? t('subjectAnime') : t('subjectReal');
      return auto ? `${base} · ${t('subjectAuto')}` : base;
    }
    function formatBytes(bytes) {
      if (!Number.isFinite(bytes)) return '';
      if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
      return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
    }
    function formatWhen(iso) {
      const d = new Date(iso || '');
      if (Number.isNaN(d.getTime())) return '';
      const p = (n) => String(n).padStart(2, '0');
      return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }
    function formatElapsed(ms) {
      if (!Number.isFinite(ms) || ms < 0) ms = 0;
      const total = Math.floor(ms / 1000);
      const m = Math.floor(total / 60);
      const s = total % 60;
      return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }
    function formatDuration(ms) {
      if (!Number.isFinite(ms) || ms <= 0) return '—';
      const seconds = Math.round(ms / 1000);
      if (seconds < 60) return `${seconds} 秒`;
      const m = Math.floor(seconds / 60);
      const s = seconds % 60;
      return s ? `${m} 分 ${s} 秒` : `${m} 分钟`;
    }
    const HISTORY_SORT_KEY = 'depth-wallpaper.history-sort';
    const HISTORY_MAX_ROWS = 2000;
    function readHistorySort() {
      try {
        return window.localStorage.getItem(HISTORY_SORT_KEY) === 'oldest' ? 'oldest' : 'newest';
      } catch {
        return 'newest';
      }
    }
    function stepFor(job) {
      const stage = String(job?.stage || '');
      if (['engine_load', 'engine_ready', 'inpaint_load', 'inpaint', 'blend', 'detail', 'upscale'].includes(stage)) return 2;
      if (stage === 'compose' || stage === 'save' || stage === 'done') return 3;
      return 1;
    }

    const CSS = `
.dw-entry { display:flex; justify-content:center; padding:1px 0 0; }
.dw-entry-btn { display:inline-flex; align-items:center; gap:6px; height:26px; padding:0 10px; border:1px solid var(--dsw-alias-border-l1); border-radius:999px; background:var(--dsw-alias-bg-layer-1); color:var(--dsw-alias-label-secondary); font:inherit; font-size:12px; line-height:1; cursor:pointer; transition:background .15s,border-color .15s,color .15s; }
.dw-entry-btn:hover { color:var(--dsw-alias-label-primary); border-color:var(--dsw-alias-border-l2); background:var(--dsw-alias-bg-layer-2); }
.dw-entry-btn:focus-visible, .dw-btn:focus-visible, .dw-icon-btn:focus-visible, .dw-history-open:focus-visible, .dw-history-del:focus-visible, .dw-history-confirm-btn:focus-visible, .dw-seg-btn:focus-visible, .dw-option:focus-visible, .dw-drop:focus-visible { outline:2px solid var(--dsw-alias-brand-primary); outline-offset:2px; }
.dw-backdrop { position:fixed; inset:0; z-index:1000; display:flex; align-items:center; justify-content:center; padding:24px; background:rgba(0,0,0,.5); background:color-mix(in srgb, var(--dsw-alias-bg-base) 58%, rgba(0,0,0,.72)); pointer-events:auto; }
.dw-modal { width:min(980px,100%); max-height:calc(100vh - 48px); overflow:auto; background:var(--dsw-alias-bg-layer-1); color:var(--dsw-alias-label-primary); border:1px solid var(--dsw-alias-border-l1); border-radius:18px; box-shadow:0 24px 80px rgba(0,0,0,.32); overscroll-behavior:contain; }
.dw-modal:focus { outline:none; }
.dw-studio { font-family:inherit; color:var(--dsw-alias-label-primary); text-align:left; }
.dw-settings-wrap { padding:2px 0 28px; }
.dw-settings .dw-studio { max-width:980px; margin:0 auto; }
.dw-header { display:flex; align-items:flex-start; gap:13px; padding:20px 24px 15px; border-bottom:1px solid var(--dsw-alias-border-l1); }
.dw-mode-overlay .dw-header { position:sticky; top:0; z-index:3; background:var(--dsw-alias-bg-layer-1); border-radius:18px 18px 0 0; }
.dw-mark { flex:none; width:40px; height:40px; display:flex; align-items:center; justify-content:center; border:1px solid var(--dsw-alias-border-l1); border-radius:11px; background:var(--dsw-alias-bg-layer-2); }
.dw-header-main { flex:1; min-width:0; }
.dw-title { margin:0; font-size:18px; line-height:1.35; font-weight:650; letter-spacing:.01em; }
.dw-subtitle { margin:4px 0 0; font-size:13px; line-height:1.55; color:var(--dsw-alias-label-secondary); }
.dw-icon-btn { flex:none; width:32px; height:32px; display:inline-flex; align-items:center; justify-content:center; border:none; border-radius:8px; background:transparent; color:var(--dsw-alias-label-secondary); cursor:pointer; }
.dw-icon-btn:hover { color:var(--dsw-alias-label-primary); background:var(--dsw-alias-bg-layer-2); }
.dw-icon-btn:disabled { opacity:.4; cursor:not-allowed; background:transparent; color:var(--dsw-alias-label-secondary); }
.dw-body { padding:18px 24px 22px; }
.dw-pills { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }
.dw-chip { display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border:1px solid var(--dsw-alias-border-l1); border-radius:999px; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-label-secondary); font-size:12px; line-height:1.3; }
.dw-chip-dot { width:6px; height:6px; border-radius:50%; background:var(--dsw-alias-state-success-primary); }
.dw-drop { width:100%; min-height:216px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:9px; padding:26px 20px; border:1.5px dashed var(--dsw-alias-border-l2); border-radius:14px; background:var(--dsw-alias-bg-base); color:var(--dsw-alias-label-primary); font:inherit; text-align:center; cursor:pointer; transition:border-color .15s,background .15s; }
.dw-drop:hover, .dw-drop.dw-dragging { border-color:var(--dsw-alias-brand-primary); background:var(--dsw-alias-bg-layer-2); }
.dw-drop-icon { width:48px; height:48px; display:flex; align-items:center; justify-content:center; border:1px solid var(--dsw-alias-border-l1); border-radius:14px; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-brand-primary); }
.dw-drop-title { font-size:15px; font-weight:600; }
.dw-drop-hint { font-size:12px; color:var(--dsw-alias-label-secondary); }
.dw-intro { margin:14px 0 0; font-size:12px; line-height:1.65; color:var(--dsw-alias-label-secondary); }
.dw-quality-title { margin:16px 0 8px; font-size:12px; font-weight:600; color:var(--dsw-alias-label-secondary); }
.dw-quality-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
.dw-subject-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; }
.dw-subject-grid .dw-option { align-items:center; gap:7px; padding:9px 10px; border-radius:10px; }
.dw-subject-grid .dw-radio { width:14px; height:14px; margin-top:0; }
.dw-subject-grid .dw-selected .dw-radio::after { width:6px; height:6px; }
.dw-subject-grid .dw-option-title { font-size:12px; font-weight:600; }
.dw-subject-desc { display:block; margin-top:2px; font-size:11px; line-height:1.4; color:var(--dsw-alias-label-secondary); }
.dw-prompt-input { display:block; width:100%; min-height:62px; box-sizing:border-box; resize:vertical; padding:9px 11px; border:1px solid var(--dsw-alias-border-l1); border-radius:10px; background:var(--dsw-alias-bg-base); color:var(--dsw-alias-label-primary); font:inherit; font-size:12.5px; line-height:1.6; }
.dw-prompt-input::placeholder { color:var(--dsw-alias-label-secondary); opacity:.75; }
.dw-prompt-input:focus { outline:2px solid var(--dsw-alias-brand-primary); outline-offset:1px; border-color:var(--dsw-alias-brand-primary); }
.dw-prompt-hint { margin:5px 0 0; font-size:11px; line-height:1.55; color:var(--dsw-alias-label-secondary); }
.dw-option { display:flex; align-items:flex-start; gap:10px; width:100%; padding:11px 13px; border:1px solid var(--dsw-alias-border-l1); border-radius:12px; background:var(--dsw-alias-bg-base); color:inherit; font:inherit; text-align:left; cursor:pointer; transition:border-color .15s,background .15s; }
.dw-option:hover { border-color:var(--dsw-alias-border-l2); }
.dw-option.dw-selected { border-color:var(--dsw-alias-brand-primary); background:var(--dsw-alias-bg-layer-2); box-shadow:inset 0 0 0 1px var(--dsw-alias-brand-primary); }
.dw-radio { flex:none; width:16px; height:16px; margin-top:2px; display:flex; align-items:center; justify-content:center; border:1.5px solid var(--dsw-alias-border-l2); border-radius:50%; }
.dw-selected .dw-radio { border-color:var(--dsw-alias-brand-primary); }
.dw-selected .dw-radio::after { content:''; width:8px; height:8px; border-radius:50%; background:var(--dsw-alias-brand-primary); }
.dw-option-main { min-width:0; flex:1; }
.dw-option-title { display:flex; align-items:center; flex-wrap:wrap; gap:7px; font-size:13px; font-weight:600; }
.dw-option-badge { padding:1px 7px; border:1px solid var(--dsw-alias-border-l1); border-radius:999px; background:var(--dsw-alias-bg-layer-1); color:var(--dsw-alias-label-secondary); font-size:11px; font-weight:500; }
.dw-option-desc { margin-top:4px; font-size:12px; line-height:1.5; color:var(--dsw-alias-label-secondary); }
.dw-option-time { margin-top:4px; font-size:11px; color:var(--dsw-alias-label-secondary); opacity:.85; }
.dw-selected-layout { display:grid; grid-template-columns:minmax(0,1.25fr) minmax(260px,.9fr); gap:20px; align-items:start; }
.dw-photo-frame { display:flex; align-items:center; justify-content:center; min-height:220px; max-height:410px; overflow:hidden; border:1px solid var(--dsw-alias-border-l1); border-radius:14px; background:var(--dsw-alias-bg-base); }
.dw-photo-frame img { display:block; max-width:100%; max-height:410px; width:auto; height:auto; object-fit:contain; }
.dw-file-meta { display:flex; flex-wrap:wrap; gap:8px; margin-top:9px; font-size:12px; color:var(--dsw-alias-label-secondary); }
.dw-side-title { margin:0 0 4px; font-size:16px; font-weight:600; }
.dw-side-text { margin:0 0 12px; font-size:12px; line-height:1.65; color:var(--dsw-alias-label-secondary); }
.dw-actions { display:flex; flex-wrap:wrap; gap:9px; align-items:center; }
.dw-btn { display:inline-flex; align-items:center; justify-content:center; gap:7px; min-height:36px; padding:0 14px; border:1px solid var(--dsw-alias-border-l1); border-radius:9px; background:var(--dsw-alias-bg-layer-1); color:var(--dsw-alias-label-primary); font:inherit; font-size:13px; font-weight:550; line-height:1.2; text-decoration:none; cursor:pointer; box-sizing:border-box; transition:background .15s,border-color .15s,filter .15s; }
.dw-btn:hover { background:var(--dsw-alias-bg-layer-2); border-color:var(--dsw-alias-border-l2); }
.dw-btn-primary { background:var(--dsw-alias-brand-primary); border-color:var(--dsw-alias-brand-primary); color:var(--dsw-alias-bg-base); }
.dw-btn-primary:hover { background:var(--dsw-alias-brand-primary); border-color:var(--dsw-alias-brand-primary); filter:brightness(1.06); }
.dw-btn-sm { min-height:32px; padding:0 11px; font-size:12px; border-radius:8px; }
.dw-btn-ghost { border-color:transparent; background:transparent; color:var(--dsw-alias-label-secondary); }
.dw-btn-ghost:hover { color:var(--dsw-alias-label-primary); background:var(--dsw-alias-bg-layer-2); border-color:transparent; }
.dw-btn:disabled { opacity:.55; cursor:not-allowed; filter:none; }
.dw-notice { display:flex; align-items:flex-start; gap:8px; margin-bottom:12px; padding:9px 11px; border:1px solid var(--dsw-alias-border-l1); border-radius:10px; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-label-secondary); font-size:12px; line-height:1.6; }
.dw-notice-error { border-color:var(--dsw-alias-state-error-primary); color:var(--dsw-alias-label-primary); }
.dw-notice-warn { border-color:var(--dsw-alias-state-warn-primary); }
.dw-resource { display:flex; align-items:flex-start; gap:8px; margin:0 0 14px; padding:10px 12px; border:1px solid var(--dsw-alias-border-l1); border-left:3px solid var(--dsw-alias-state-warn-primary); border-radius:10px; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-label-secondary); font-size:12px; line-height:1.6; }
.dw-resource-icon { flex:none; margin-top:2px; color:var(--dsw-alias-state-warn-primary); }
.dw-resource-main { min-width:0; flex:1; }
.dw-resource-title { margin:0 0 3px; font-size:12.5px; font-weight:600; color:var(--dsw-alias-label-primary); }
.dw-resource-list { margin:0; padding-left:16px; }
.dw-resource-list li { margin:1px 0; }
.dw-spinner { width:42px; height:42px; border:3px solid var(--dsw-alias-border-l1); border-top-color:var(--dsw-alias-brand-primary); border-radius:50%; animation:dw-spin 1s linear infinite; }
.dw-spinner-sm { width:15px; height:15px; border-width:2px; }
@keyframes dw-spin { to { transform:rotate(360deg); } }
.dw-running { display:flex; flex-direction:column; align-items:center; text-align:center; padding:12px 0 4px; }
.dw-running-title { margin:13px 0 2px; font-size:16px; font-weight:600; }
.dw-running-msg { margin:5px 0 0; font-size:13px; color:var(--dsw-alias-label-secondary); line-height:1.55; min-height:20px; }
.dw-running-meta { margin-top:5px; font-size:12px; color:var(--dsw-alias-label-secondary); font-variant-numeric:tabular-nums; }
.dw-progress-track { width:min(560px,100%); height:8px; margin-top:14px; overflow:hidden; border-radius:999px; background:var(--dsw-alias-bg-layer-2); }
.dw-progress-fill { height:100%; border-radius:999px; background:var(--dsw-alias-brand-primary); transition:width .35s ease; }
.dw-steps { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; width:min(700px,100%); margin:20px 0 16px; }
.dw-step { padding:11px 12px; border:1px solid var(--dsw-alias-border-l1); border-radius:12px; background:var(--dsw-alias-bg-base); opacity:.55; text-align:left; }
.dw-step.dw-step-done { opacity:.9; }
.dw-step.dw-step-active { opacity:1; border-color:var(--dsw-alias-brand-primary); background:var(--dsw-alias-bg-layer-2); }
.dw-step-num { width:22px; height:22px; display:inline-flex; align-items:center; justify-content:center; border:1px solid var(--dsw-alias-border-l1); border-radius:50%; background:var(--dsw-alias-bg-layer-2); font-size:11px; font-weight:600; }
.dw-step-active .dw-step-num { background:var(--dsw-alias-brand-primary); border-color:var(--dsw-alias-brand-primary); color:var(--dsw-alias-bg-base); }
.dw-step-title { margin-top:7px; font-size:13px; font-weight:600; }
.dw-step-desc { margin-top:3px; font-size:12px; line-height:1.45; color:var(--dsw-alias-label-secondary); }
.dw-tip { max-width:560px; margin:0 auto 15px; font-size:12px; line-height:1.6; color:var(--dsw-alias-label-secondary); }
.dw-tip-resource { max-width:620px; margin-top:-6px; color:var(--dsw-alias-label-primary); }
.dw-done-head { display:flex; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; gap:12px; margin-bottom:14px; }
.dw-done-status { display:flex; align-items:center; gap:8px; margin:0; font-size:15px; font-weight:600; color:var(--dsw-alias-label-primary); }
.dw-done-check { display:inline-flex; align-items:center; justify-content:center; width:22px; height:22px; border-radius:50%; background:var(--dsw-alias-state-success-primary); color:var(--dsw-alias-bg-base); flex:none; }
.dw-done-sub { margin:5px 0 0; font-size:12px; color:var(--dsw-alias-label-secondary); }
.dw-layers-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
.dw-layer-card { display:flex; flex-direction:column; overflow:hidden; border:1px solid var(--dsw-alias-border-l1); border-radius:14px; background:var(--dsw-alias-bg-base); }
.dw-layer-head { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:11px 13px; border-bottom:1px solid var(--dsw-alias-border-l1); }
.dw-layer-title { font-size:13px; font-weight:600; }
.dw-layer-tag { padding:2px 8px; border-radius:999px; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-label-secondary); font-size:11px; white-space:nowrap; }
.dw-preview { position:relative; display:flex; align-items:center; justify-content:center; height:clamp(190px,32vh,340px); overflow:hidden; background:var(--dsw-alias-bg-layer-2); }
.dw-preview img { display:block; width:100%; height:100%; object-fit:contain; }
.dw-checker { background-color:#e6e9ef; background-image:linear-gradient(45deg,#c3c9d4 25%,transparent 25%,transparent 75%,#c3c9d4 75%),linear-gradient(45deg,#c3c9d4 25%,transparent 25%,transparent 75%,#c3c9d4 75%); background-size:20px 20px; background-position:0 0,10px 10px; }
.dw-layer-foot { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; padding:11px 13px 13px; }
.dw-layer-desc { flex:1 1 130px; margin:0; font-size:12px; line-height:1.55; color:var(--dsw-alias-label-secondary); }
.dw-layer-copy { flex:1 1 150px; min-width:0; }
.dw-layer-copy .dw-layer-desc { flex:none; }
.dw-alpha-stats { margin:5px 0 0; font-size:11px; line-height:1.5; color:var(--dsw-alias-label-primary); }
.dw-alpha-hint { margin:4px 0 0; font-size:11px; line-height:1.55; color:var(--dsw-alias-label-secondary); }
.dw-section-title { margin:20px 0 10px; font-size:13px; font-weight:600; }
.dw-recent-head { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px 12px; margin:20px 0 10px; }
.dw-recent-title { display:flex; align-items:baseline; gap:8px; margin:0; font-size:13px; font-weight:600; }
.dw-recent-count { font-size:11px; font-weight:400; color:var(--dsw-alias-label-secondary); font-variant-numeric:tabular-nums; }
.dw-seg { display:inline-flex; gap:2px; padding:2px; border:1px solid var(--dsw-alias-border-l1); border-radius:8px; background:var(--dsw-alias-bg-layer-2); }
.dw-seg-btn { border:none; border-radius:6px; padding:5px 9px; background:transparent; color:var(--dsw-alias-label-secondary); font:inherit; font-size:11.5px; line-height:1.2; white-space:nowrap; cursor:pointer; transition:background .15s,color .15s; }
.dw-seg-btn:hover { color:var(--dsw-alias-label-primary); }
.dw-seg-btn[aria-pressed="true"] { background:var(--dsw-alias-brand-primary); color:var(--dsw-alias-bg-base); font-weight:600; }
.dw-seg-btn:disabled { opacity:.5; cursor:not-allowed; }
.dw-recent-loading { opacity:.62; pointer-events:none; }
.dw-recent-note { margin:0; padding:7px 0; font-size:12px; color:var(--dsw-alias-label-secondary); }
.dw-recent-more { display:flex; justify-content:center; margin-top:11px; }
.dw-recent-error { margin:0 0 10px; }
.dw-history { display:grid; grid-template-columns:repeat(auto-fill,minmax(155px,1fr)); gap:10px; align-items:start; }
.dw-history-card { position:relative; overflow:hidden; border:1px solid var(--dsw-alias-border-l1); border-radius:12px; background:var(--dsw-alias-bg-base); color:inherit; transition:border-color .15s,transform .15s; }
.dw-history-card:hover { border-color:var(--dsw-alias-brand-primary); transform:translateY(-1px); }
.dw-history-card.dw-history-confirming { border-color:var(--dsw-alias-state-error-primary); transform:none; }
.dw-history-open { display:block; width:100%; padding:0; border:none; border-radius:12px; background:transparent; color:inherit; font:inherit; text-align:left; cursor:pointer; }
.dw-history-open:focus-visible { outline-offset:-2px; }
.dw-history-open:disabled { cursor:default; }
.dw-history-thumb { position:relative; height:88px; overflow:hidden; background:var(--dsw-alias-bg-layer-2); }
.dw-history-thumb > img { display:block; width:100%; height:100%; object-fit:cover; }
.dw-history-fg { position:absolute; left:7px; bottom:7px; width:38px; height:38px; padding:2px; overflow:hidden; border:1px solid var(--dsw-alias-border-l2); border-radius:8px; }
.dw-history-fg img { display:block; width:100%; height:100%; object-fit:contain; }
.dw-history-meta { padding:8px 10px 9px; }
.dw-history-name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:12px; font-weight:550; }
.dw-history-sub { margin-top:2px; font-size:11px; color:var(--dsw-alias-label-secondary); }
.dw-history-del { position:absolute; top:6px; right:6px; z-index:2; display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; padding:0; border:1px solid rgba(255,255,255,.32); border-radius:8px; background:rgba(16,18,24,.62); color:#fff; cursor:pointer; opacity:.88; transition:opacity .15s,background .15s,border-color .15s; }
.dw-history-del:hover { opacity:1; background:rgba(190,44,44,.94); border-color:rgba(255,255,255,.5); }
.dw-history-del:disabled { opacity:.5; cursor:not-allowed; }
.dw-history-confirm { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:5px; min-height:134px; box-sizing:border-box; padding:10px 9px; background:var(--dsw-alias-bg-layer-2); text-align:center; }
.dw-history-confirm-title { max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:12.5px; font-weight:600; line-height:1.35; color:var(--dsw-alias-label-primary); }
.dw-history-confirm-text { font-size:11px; line-height:1.45; color:var(--dsw-alias-label-secondary); }
.dw-history-confirm-error { font-size:11px; font-weight:550; line-height:1.4; color:var(--dsw-alias-state-error-primary); }
.dw-history-confirm-actions { display:flex; flex-wrap:wrap; justify-content:center; gap:5px; margin-top:3px; }
.dw-history-confirm-btn { display:inline-flex; align-items:center; justify-content:center; min-height:30px; border:1px solid var(--dsw-alias-border-l2); border-radius:6px; padding:5px 10px; background:var(--dsw-alias-bg-layer-1); color:var(--dsw-alias-label-primary); font:inherit; font-size:12px; line-height:1.25; cursor:pointer; }
.dw-history-confirm-btn:disabled { opacity:.55; cursor:not-allowed; }
.dw-history-confirm-del { background:var(--dsw-alias-state-error-primary); border-color:var(--dsw-alias-state-error-primary); color:var(--dsw-alias-bg-base); font-weight:600; }
.dw-error { display:flex; flex-direction:column; align-items:center; text-align:center; padding:18px 0 8px; }
.dw-error-icon { width:48px; height:48px; display:flex; align-items:center; justify-content:center; border:1px solid var(--dsw-alias-state-error-primary); border-radius:50%; background:var(--dsw-alias-bg-layer-2); color:var(--dsw-alias-state-error-primary); }
.dw-error-title { margin:13px 0 5px; font-size:16px; font-weight:600; }
.dw-error-text { margin:0 0 16px; max-width:560px; font-size:13px; line-height:1.65; color:var(--dsw-alias-label-secondary); white-space:pre-wrap; word-break:break-word; }
.dw-cancelled .dw-error-icon { border-color:var(--dsw-alias-border-l2); color:var(--dsw-alias-label-secondary); }
.dw-link-btn { border:none; background:transparent; padding:0; color:var(--dsw-alias-brand-primary); font:inherit; font-size:12px; text-decoration:underline; cursor:pointer; white-space:nowrap; }
    .dw-footer { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; margin-top:20px; padding-top:14px; border-top:1px solid var(--dsw-alias-border-l1); color:var(--dsw-alias-label-secondary); font-size:12px; line-height:1.5; }
    .dw-footer-note { display:inline-flex; align-items:center; gap:6px; }
    .dw-footer-links { display:inline-flex; align-items:center; gap:10px; flex-wrap:wrap; }
    .dw-footer-link { color:inherit; text-decoration:underline; text-underline-offset:2px; white-space:nowrap; }
    .dw-footer-link:hover { color:var(--dsw-alias-label-primary, inherit); }
.dw-link { color:var(--dsw-alias-brand-primary); text-decoration:none; }
.dw-link:hover { text-decoration:underline; }
@media (max-width:720px) {
  .dw-backdrop { padding:0; align-items:flex-end; }
  .dw-modal { width:100%; max-height:94vh; border-radius:18px 18px 0 0; }
  .dw-mode-overlay .dw-header { border-radius:18px 18px 0 0; padding:16px 16px 12px; }
  .dw-body { padding:14px 16px 18px; }
  .dw-selected-layout, .dw-layers-grid, .dw-quality-grid, .dw-steps { grid-template-columns:1fr; }
  .dw-steps { gap:7px; }
  .dw-step { padding:9px 10px; }
  .dw-preview { height:230px; }
  .dw-drop { min-height:190px; }
}
`;

    function Style() {
      return h('style', null, CSS);
    }

    function IconMark({ size = 24, className }) {
      return h(
        'svg',
        {
          width: size,
          height: size,
          viewBox: '0 0 36 36',
          fill: 'none',
          'aria-hidden': 'true',
          focusable: 'false',
          className,
        },
        h(
          'defs',
          null,
          h(
            'linearGradient',
            { id: 'dwIconGrad', x1: '4', y1: '8', x2: '28', y2: '32', gradientUnits: 'userSpaceOnUse' },
            h('stop', { offset: '0', stopColor: '#3b918a' }),
            h('stop', { offset: '1', stopColor: '#235c9a' }),
          ),
        ),
        h('rect', { x: '10', y: '5', width: '22', height: '23', rx: '6', fill: '#7db6ce', opacity: '0.38' }),
        h('rect', { x: '4', y: '9', width: '24', height: '23', rx: '6', fill: 'url(#dwIconGrad)' }),
        h('path', {
          d: 'M4 27.5c4.5-2.6 8.8-.8 12.4-3.1 3-1.9 6.2-2.7 11.6-.2v2.8c0 3-2.5 5-5.5 5H10c-3.3 0-6-2.5-6-5.5z',
          fill: '#ffffff',
          opacity: '0.17',
        }),
        h('circle', { cx: '16', cy: '17', r: '4.6', fill: '#f7f4e9' }),
        h('path', {
          d: 'M7.9 29.1c.7-4.7 3.7-7.2 8.1-7.2 4.5 0 7.5 2.5 8.1 7.2.1.8-.5 1.4-1.3 1.4H9.2c-.8 0-1.4-.6-1.3-1.4z',
          fill: '#f7f4e9',
        }),
      );
    }

    function CloseIcon() {
      return h(
        'svg',
        { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', 'aria-hidden': 'true' },
        h('path', { d: 'M6 6l12 12M18 6L6 18' }),
      );
    }
    function ImagePlusIcon() {
      return h(
        'svg',
        { width: 24, height: 24, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('rect', { x: 3, y: 4, width: 18, height: 16, rx: 3 }),
        h('circle', { cx: 8.5, cy: 9.5, r: 1.5 }),
        h('path', { d: 'M4 17l4.5-4.5 3.5 3.5 2.5-2.5L20 18' }),
      );
    }
    function CheckIcon() {
      return h(
        'svg',
        { width: 13, height: 13, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 2.2, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('path', { d: 'M3 8.5l3.2 3.2L13 4.8' }),
      );
    }
    function DownloadIcon() {
      return h(
        'svg',
        { width: 14, height: 14, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('path', { d: 'M8 2v8M4.8 7.2L8 10.4l3.2-3.2M2.5 13.5h11' }),
      );
    }
    function TrashIcon() {
      return h(
        'svg',
        { width: 14, height: 14, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('path', { d: 'M4 7h16M9 7V4.8c0-.4.4-.8.8-.8h4.4c.4 0 .8.4.8.8V7M6.5 7l.9 12.2c.1.9.8 1.6 1.7 1.6h5.8c.9 0 1.6-.7 1.7-1.6L17.5 7M10 11v6M14 11v6' }),
      );
    }
    function LockIcon() {
      return h(
        'svg',
        { width: 12, height: 12, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('rect', { x: 3, y: 7, width: 10, height: 7, rx: 2 }),
        h('path', { d: 'M5.3 7V5.1a2.7 2.7 0 015.4 0V7' }),
      );
    }
    function InfoIcon() {
      return h(
        'svg',
        { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true' },
        h('circle', { cx: 8, cy: 8, r: 6.2 }),
        h('path', { d: 'M8 7.2v3.8' }),
        h('circle', { cx: 8, cy: 5, r: 0.55, fill: 'currentColor', stroke: 'none' }),
      );
    }

    // -----------------------------------------------------------------------
    // 小组件
    // -----------------------------------------------------------------------
    function ResourceNotice({ t }) {
      return h(
        'div',
        { className: 'dw-resource', role: 'note', 'aria-label': t('resourceTitle') },
        h('span', { className: 'dw-resource-icon' }, h(InfoIcon)),
        h(
          'div',
          { className: 'dw-resource-main' },
          h('p', { className: 'dw-resource-title' }, t('resourceTitle')),
          h(
            'ul',
            { className: 'dw-resource-list' },
            h('li', null, t('resourceRam')),
            h('li', null, t('resourceGpu')),
            h('li', null, t('resourceDisk')),
          ),
        ),
      );
    }

    function QualityPicker({ t, quality, onChange }) {
      const options = [
        { id: 'high', title: t('qualityHigh'), badge: t('qualityHighBadge'), desc: t('qualityHighDesc'), time: t('qualityHighTime') },
        { id: 'fast', title: t('qualityFast'), badge: '', desc: t('qualityFastDesc'), time: t('qualityFastTime') },
      ];
      return h(
        'div',
        null,
        h('div', { className: 'dw-quality-title' }, t('qualityTitle')),
        h(
          'div',
          { className: 'dw-quality-grid', role: 'radiogroup', 'aria-label': t('qualityTitle') },
          ...options.map((option) =>
            h(
              'button',
              {
                key: option.id,
                type: 'button',
                className: 'dw-option' + (quality === option.id ? ' dw-selected' : ''),
                role: 'radio',
                'aria-checked': quality === option.id ? 'true' : 'false',
                onClick: () => onChange(option.id),
              },
              h('span', { className: 'dw-radio', 'aria-hidden': 'true' }),
              h(
                'span',
                { className: 'dw-option-main' },
                h(
                  'span',
                  { className: 'dw-option-title' },
                  option.title,
                  option.badge ? h('span', { className: 'dw-option-badge' }, option.badge) : null,
                ),
                h('span', { className: 'dw-option-desc', style: { display: 'block' } }, option.desc),
                h('span', { className: 'dw-option-time', style: { display: 'block' } }, option.time),
              ),
            ),
          ),
        ),
      );
    }

    function SubjectPicker({ t, subject, onChange }) {
      const options = [
        { id: 'auto', title: t('subjectAuto'), desc: t('subjectAutoDesc') },
        { id: 'real', title: t('subjectReal'), desc: t('subjectRealDesc') },
        { id: 'anime', title: t('subjectAnime'), desc: t('subjectAnimeDesc') },
      ];
      return h(
        'div',
        null,
        h('div', { className: 'dw-quality-title' }, t('subjectTitle')),
        h(
          'div',
          { className: 'dw-subject-grid', role: 'radiogroup', 'aria-label': t('subjectTitle') },
          ...options.map((option) =>
            h(
              'button',
              {
                key: option.id,
                type: 'button',
                className: 'dw-option' + (subject === option.id ? ' dw-selected' : ''),
                role: 'radio',
                'aria-checked': subject === option.id ? 'true' : 'false',
                onClick: () => onChange(option.id),
              },
              h('span', { className: 'dw-radio', 'aria-hidden': 'true' }),
              h(
                'span',
                { className: 'dw-option-main' },
                h('span', { className: 'dw-option-title', style: { display: 'block' } }, option.title),
                h('span', { className: 'dw-subject-desc' }, option.desc),
              ),
            ),
          ),
        ),
      );
    }

    function PromptField({ t, prompt, onChange }) {
      return h(
        'div',
        null,
        h('div', { className: 'dw-quality-title' }, t('promptTitle')),
        h('textarea', {
          className: 'dw-prompt-input',
          value: prompt,
          maxLength: 400,
          rows: 2,
          spellCheck: false,
          placeholder: t('promptPlaceholder'),
          'aria-label': t('promptTitle'),
          onChange: (event) => onChange(String(event.target.value || '')),
        }),
        h('p', { className: 'dw-prompt-hint' }, t('promptHint')),
      );
    }

    function RecentJobs({ t, history, onOpen }) {
      const jobs = Array.isArray(history?.jobs) ? history.jobs : [];
      const total = Number.isFinite(Number(history?.total)) ? Number(history.total) : jobs.length;
      const sort = history?.sort === 'oldest' ? 'oldest' : 'newest';
      const error = history?.error || '';
      const loading = Boolean(history?.loading);
      const loadingMore = Boolean(history?.loadingMore);
      const pendingId = history?.deleteTargetId || '';
      const deletingId = history?.deletingId || '';
      const busy = Boolean(deletingId);
      const remaining = Math.max(0, Math.min(total, HISTORY_MAX_ROWS) - jobs.length);
      if (!jobs.length && !error && !loading) return null;
      const sortOptions = [
        { id: 'newest', label: t('recentSortNewest') },
        { id: 'oldest', label: t('recentSortOldest') },
      ];
      return h(
        'div',
        { className: 'dw-recent', 'aria-busy': loading || busy ? 'true' : 'false' },
        h(
          'div',
          { className: 'dw-recent-head' },
          h(
            'div',
            { className: 'dw-recent-title' },
            h('span', null, t('recentTitle')),
            total > 0 ? h('span', { className: 'dw-recent-count' }, t('recentCount', { n: total })) : null,
          ),
          total > 1
            ? h(
                'div',
                { className: 'dw-seg', role: 'group', 'aria-label': t('recentSortAria') },
                ...sortOptions.map((option) =>
                  h(
                    'button',
                    {
                      key: option.id,
                      type: 'button',
                      className: 'dw-seg-btn',
                      'aria-pressed': sort === option.id ? 'true' : 'false',
                      disabled: busy,
                      onClick: () => history?.onSortChange && history.onSortChange(option.id),
                    },
                    option.label,
                  ),
                ),
              )
            : null,
        ),
        error
          ? h(
              'div',
              { className: 'dw-notice dw-notice-error dw-recent-error', role: 'alert' },
              h('span', { style: { flex: 1 } }, error),
              h('button', { type: 'button', className: 'dw-link-btn', onClick: () => history?.onReload && history.onReload() }, t('recentRetry')),
            )
          : null,
        !jobs.length
          ? error
            ? null
            : h('p', { className: 'dw-recent-note' }, loading ? t('recentLoading') : t('recentEmpty'))
          : h(
              'div',
              { className: 'dw-history' + (loading ? ' dw-recent-loading' : '') },
              ...jobs.map((job) => {
                const name = job.originalName || `${job.width}×${job.height}`;
                if (pendingId === job.id) {
                  const deleting = deletingId === job.id;
                  return h(
                    'article',
                    { key: job.id, className: 'dw-history-card dw-history-confirming', 'aria-busy': deleting ? 'true' : 'false' },
                    h(
                      'div',
                      { className: 'dw-history-confirm', role: 'group', 'aria-label': t('recentDeleteConfirm') },
                      h('span', { className: 'dw-history-confirm-title', title: name }, t('recentDeleteConfirmName', { name })),
                      h('span', { className: 'dw-history-confirm-text' }, t('recentDeleteDisk')),
                      history?.deleteError
                        ? h('span', { className: 'dw-history-confirm-error', role: 'alert' }, history.deleteError)
                        : null,
                      h(
                        'span',
                        { className: 'dw-history-confirm-actions' },
                        h(
                          'button',
                          {
                            type: 'button',
                            className: 'dw-history-confirm-btn dw-history-confirm-del',
                            onClick: () => history?.onConfirmDelete && history.onConfirmDelete(job),
                            disabled: deleting,
                          },
                          deleting ? t('recentDeleting') : t('recentDeleteYes'),
                        ),
                        h(
                          'button',
                          {
                            type: 'button',
                            className: 'dw-history-confirm-btn',
                            onClick: () => history?.onCancelDelete && history.onCancelDelete(),
                            disabled: deleting,
                            autoFocus: true,
                          },
                          t('recentDeleteNo'),
                        ),
                      ),
                    ),
                  );
                }
                return h(
                  'article',
                  { key: job.id, className: 'dw-history-card' },
                  h(
                    'button',
                    {
                      type: 'button',
                      className: 'dw-history-open',
                      onClick: () => onOpen(job),
                      title: t('recentOpenAria', { name }),
                      'aria-label': t('recentOpenAria', { name }),
                      disabled: busy,
                    },
                    h(
                      'span',
                      { className: 'dw-history-thumb', style: { display: 'block' } },
                      h('img', { src: `${API}/jobs/${encodeURIComponent(job.id)}/asset/background.png`, alt: '', loading: 'lazy' }),
                      h(
                        'span',
                        { className: 'dw-history-fg dw-checker', style: { display: 'block' } },
                        h('img', { src: `${API}/jobs/${encodeURIComponent(job.id)}/asset/foreground.png`, alt: '', loading: 'lazy' }),
                      ),
                    ),
                    h(
                      'span',
                      { className: 'dw-history-meta', style: { display: 'block' } },
                      h('span', { className: 'dw-history-name', style: { display: 'block' } }, name),
                      h('span', { className: 'dw-history-sub', style: { display: 'block' } }, `${job.width}×${job.height} · ${qualityLabel(t, job.quality)} · ${subjectLabel(t, job.subject || job.result?.subject || 'real', job.subjectInfo?.source === 'classifier')} · ${formatWhen(job.createdAt)}`),
                    ),
                  ),
                  h(
                    'button',
                    {
                      type: 'button',
                      className: 'dw-history-del',
                      onClick: () => history?.onRequestDelete && history.onRequestDelete(job),
                      title: t('recentDeleteAria', { name }),
                      'aria-label': t('recentDeleteAria', { name }),
                      'data-dw-delete': job.id,
                      disabled: busy,
                    },
                    h(TrashIcon),
                  ),
                );
              }),
            ),
        remaining > 0 && jobs.length
          ? h(
              'div',
              { className: 'dw-recent-more' },
              h(
                'button',
                {
                  type: 'button',
                  className: 'dw-btn dw-btn-sm',
                  onClick: () => history?.onLoadMore && history.onLoadMore(),
                  disabled: loading || loadingMore || busy,
                },
                loadingMore ? t('recentMoreLoading') : t('recentMore', { n: remaining }),
              ),
            )
          : null,
      );
    }

    function ResultView({ t, job, onNew, history, onOpenHistory }) {
      const r = job.result || {};
      const id = job.id;
      const warnings = Array.isArray(r.warnings) ? r.warnings : [];
      const subject = r.subject || job.subject || 'real';
      const subjectAuto = r.subjectRequested === 'auto' || job.subjectRequested === 'auto' || r.subjectInfo?.source === 'classifier';
      const fa = r.foregroundAlpha && typeof r.foregroundAlpha.transparentPct === 'number' ? r.foregroundAlpha : null;
      const alphaStatsText = fa
        ? formatText(t('fgAlphaStats'), {
            transparent: fa.transparentPct,
            semi: fa.semiPct,
            opaque: fa.opaquePct,
          })
        : '';
      return h(
        'div',
        null,
        h(
          'div',
          { className: 'dw-done-head' },
          h(
            'div',
            null,
            h(
              'p',
              { className: 'dw-done-status' },
              h('span', { className: 'dw-done-check', 'aria-hidden': 'true' }, h(CheckIcon)),
              t('doneTitle'),
            ),
            h(
              'p',
              { className: 'dw-done-sub' },
              formatText(t('doneSubtitle'), {
                w: r.width ?? job.width ?? '?',
                h: r.height ?? job.height ?? '?',
                quality: qualityLabel(t, r.quality || job.quality),
                subject: subjectLabel(t, subject, subjectAuto),
                time: formatDuration(r.totalMs),
              }),
            ),
          ),
          h(
            'div',
            { className: 'dw-actions' },
            h(
              'a',
              { className: 'dw-btn dw-btn-primary dw-btn-sm', href: `${API}/jobs/${encodeURIComponent(id)}/download/zip`, download: '' },
              h(DownloadIcon),
              t('downloadZip'),
            ),
            h('button', { type: 'button', className: 'dw-btn dw-btn-sm', onClick: onNew }, t('again')),
          ),
        ),
        warnings.length
          ? h(
              'div',
              { className: 'dw-notice dw-notice-warn' },
              h('strong', null, t('warnTitle') + '：'),
              h('span', null, warnings.join(' ')),
            )
          : null,
        h(
          'div',
          { className: 'dw-layers-grid' },
          h(
            'section',
            { className: 'dw-layer-card', 'aria-label': t('fgTitle') },
            h(
              'div',
              { className: 'dw-layer-head' },
              h('span', { className: 'dw-layer-title' }, t('fgTitle')),
              h('span', { className: 'dw-layer-tag' }, t('fgBadge')),
            ),
            h(
              'div',
              { className: 'dw-preview dw-checker' },
              h('img', { src: `${API}/jobs/${encodeURIComponent(id)}/asset/foreground.png`, alt: t('previewFgAlt') }),
            ),
            h(
              'div',
              { className: 'dw-layer-foot' },
              h(
                'div',
                { className: 'dw-layer-copy' },
                h('p', { className: 'dw-layer-desc' }, t('fgDesc')),
                alphaStatsText ? h('p', { className: 'dw-alpha-stats' }, alphaStatsText) : null,
                h('p', { className: 'dw-alpha-hint' }, t('fgAlphaHint')),
              ),
              h(
                'a',
                { className: 'dw-btn dw-btn-sm', href: `${API}/jobs/${encodeURIComponent(id)}/download/foreground`, download: '' },
                h(DownloadIcon),
                t('downloadFg'),
              ),
            ),
          ),
          h(
            'section',
            { className: 'dw-layer-card', 'aria-label': t('bgTitle') },
            h(
              'div',
              { className: 'dw-layer-head' },
              h('span', { className: 'dw-layer-title' }, t('bgTitle')),
              h('span', { className: 'dw-layer-tag' }, t('bgBadge')),
            ),
            h(
              'div',
              { className: 'dw-preview' },
              h('img', { src: `${API}/jobs/${encodeURIComponent(id)}/asset/background.png`, alt: t('previewBgAlt') }),
            ),
            h(
              'div',
              { className: 'dw-layer-foot' },
              h('p', { className: 'dw-layer-desc' }, t('bgDesc')),
              h(
                'a',
                { className: 'dw-btn dw-btn-sm', href: `${API}/jobs/${encodeURIComponent(id)}/download/background`, download: '' },
                h(DownloadIcon),
                t('downloadBg'),
              ),
            ),
          ),
        ),
        h('p', { className: 'dw-intro', style: { marginTop: '12px' } }, t('doneNote')),
        h(RecentJobs, { t, history, onOpen: onOpenHistory }),
        h(
          'div',
          { className: 'dw-footer' },
          h('span', { className: 'dw-footer-note' }, h(LockIcon), t('footerLocal')),
          h(
            'span',
            { className: 'dw-footer-links' },
            h('span', null, t('badgeRes')),
            h(
              'a',
              {
                className: 'dw-footer-link',
                href: FEEDBACK_URL,
                target: '_blank',
                rel: 'noopener noreferrer',
                'aria-label': t('feedbackAria'),
              },
              t('feedbackLink'),
            ),
          ),
        ),
      );
    }

    // -----------------------------------------------------------------------
    // Studio：上传、档位、进度、结果、历史的完整交互
    // -----------------------------------------------------------------------
    function Studio({ t, mode, onClose }) {
      const [health, setHealth] = useState(null);
      const [healthDone, setHealthDone] = useState(false);
      const [jobs, setJobs] = useState([]);
      const [historySort, setHistorySort] = useState(readHistorySort);
      const [historyTotal, setHistoryTotal] = useState(0);
      const [historyWindow, setHistoryWindow] = useState(0);
      const [historyPageSize, setHistoryPageSize] = useState(12);
      const [historyLoading, setHistoryLoading] = useState(true);
      const [historyLoadingMore, setHistoryLoadingMore] = useState(false);
      const [historyError, setHistoryError] = useState('');
      const [deleteTargetId, setDeleteTargetId] = useState(null);
      const [deletingId, setDeletingId] = useState('');
      const [deleteError, setDeleteError] = useState('');
      const [historyTick, setHistoryTick] = useState(0);
      const historySeqRef = useRef(0);
      const [selectedFile, setSelectedFile] = useState(null);
      const [previewUrl, setPreviewUrl] = useState('');
      const [quality, setQuality] = useState('high');
      const [subject, setSubject] = useState('auto');
      const [prompt, setPrompt] = useState('');
      const [uploading, setUploading] = useState(false);
      const [requestError, setRequestError] = useState('');
      const [active, setActive] = useState(null);
      const [now, setNow] = useState(Date.now());
      const [dragging, setDragging] = useState(false);
      const [healthTick, setHealthTick] = useState(0);
      const [cancelling, setCancelling] = useState(false);
      const inputRef = useRef(null);
      const previewRef = useRef('');
      const mountedRef = useRef(true);
      const studioRef = useRef(null);
      const focusReturnRef = useRef('');

      // 健康检查（可手动重新检查）
      useEffect(() => {
        let stop = false;
        setHealthDone(false);
        (async () => {
          try {
            const res = await fetch(`${API}/health`, { cache: 'no-store' });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (!stop && mountedRef.current) setHealth(data);
          } catch {
            if (!stop && mountedRef.current) setHealth({ ok: false, unreachable: true, maxUploadMb: 60 });
          } finally {
            if (!stop && mountedRef.current) setHealthDone(true);
          }
        })();
        return () => {
          stop = true;
        };
      }, [healthTick]);

      // 初始化：恢复当前任务（历史列表由下面单独的 effect 读取，支持排序与分页）
      useEffect(() => {
        mountedRef.current = true;
        let stop = false;
        (async () => {
          try {
            const res = await fetch(`${API}/jobs?limit=1`, { cache: 'no-store' });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (stop || !mountedRef.current) return;
            if (ui.activeJobId) {
              try {
                const one = await fetch(`${API}/jobs/${encodeURIComponent(ui.activeJobId)}`, { cache: 'no-store' });
                if (one.ok) {
                  const payload = await one.json();
                  if (!stop && mountedRef.current) setActive(payload.job);
                } else {
                  ui.activeJobId = null;
                }
              } catch {}
            } else if (Array.isArray(data.active) && data.active.length > 0) {
              const latest = data.active[data.active.length - 1];
              ui.activeJobId = latest.id;
              if (!stop && mountedRef.current) setActive(latest);
            }
          } catch {}
        })();
        return () => {
          stop = true;
          mountedRef.current = false;
        };
      }, []);

      // 历史记录：sort=newest（最新在前）/ oldest（最早在前）；historyWindow > 0 时按该条数加载（「加载更多」）。
      // 删除成功或新任务完成后递增 historyTick 重新读取，保持当前排序与已加载条数。
      useEffect(() => {
        let stop = false;
        const seq = ++historySeqRef.current;
        setHistoryLoading(true);
        setHistoryError('');
        setDeleteError('');
        (async () => {
          try {
            const query = new URLSearchParams({ sort: historySort });
            if (historyWindow > 0) query.set('limit', String(historyWindow));
            const res = await fetch(`${API}/jobs?${query.toString()}`, { cache: 'no-store' });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (stop || seq !== historySeqRef.current) return;
            const list = Array.isArray(data.jobs) ? data.jobs : [];
            setJobs(list);
            setHistoryTotal(Number.isFinite(Number(data.total)) ? Number(data.total) : list.length);
            const limitNumber = Number(data.limit);
            if (historyWindow === 0 && Number.isFinite(limitNumber) && limitNumber > 0) {
              setHistoryPageSize(limitNumber);
            }
            setDeleteTargetId((previous) => (previous && list.some((item) => item.id === previous) ? previous : null));
          } catch {
            if (!stop && seq === historySeqRef.current) setHistoryError(t('recentLoadFailed'));
          } finally {
            if (!stop && seq === historySeqRef.current) {
              setHistoryLoading(false);
              setHistoryLoadingMore(false);
            }
          }
        })();
        return () => {
          stop = true;
        };
      }, [historySort, historyWindow, historyTick]);

      // 取消 / 完成删除后把焦点送回触发删除的卡片按钮；卡片已删除时回到弹窗标题（始终存在，避免列表重载期间焦点丢失）。
      useEffect(() => {
        if (deleteTargetId) {
          focusReturnRef.current = deleteTargetId;
          return undefined;
        }
        const lastId = focusReturnRef.current;
        if (!lastId) return undefined;
        focusReturnRef.current = '';
        const timer = setTimeout(() => {
          const root = studioRef.current;
          if (!root) return;
          const buttons = Array.from(root.querySelectorAll('[data-dw-delete]'));
          const trigger = buttons.find((el) => el.getAttribute('data-dw-delete') === lastId);
          const target = trigger || root.querySelector('.dw-title');
          try {
            target?.focus?.();
          } catch {}
        }, 0);
        return () => clearTimeout(timer);
      }, [deleteTargetId]);

      // 上传过程中禁止关闭弹窗，避免“刚上传就关窗，重开后还不知道任务号”。
      useEffect(() => {
        ui.uploading = uploading;
        return () => {
          if (uploading) ui.uploading = false;
        };
      }, [uploading]);

      // 清理选图预览 URL
      useEffect(() => {
        previewRef.current = previewUrl;
        return () => {
          if (previewRef.current) {
            try {
              URL.revokeObjectURL(previewRef.current);
            } catch {}
          }
        };
      }, [previewUrl]);

      // 轮询当前任务进度
      useEffect(() => {
        if (!active || (active.status !== 'queued' && active.status !== 'running')) return;
        let stopped = false;
        let timer = null;
        let failures = 0;
        const fail = (message) => {
          if (stopped) return;
          stopped = true;
          setActive((previous) => (previous ? { ...previous, status: 'error', error: message, message: t('errorTitle') } : previous));
        };
        const tick = async () => {
          if (stopped) return;
          let nextDelay = 650;
          try {
            const res = await fetch(`${API}/jobs/${encodeURIComponent(active.id)}`, { cache: 'no-store' });
            if (res.status === 401 || res.status === 403) {
              fail(t('sessionExpired'));
              return;
            }
            if (res.status === 404) {
              fail(t('jobLost'));
              return;
            }
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (stopped) return;
            failures = 0;
            if (data && data.job) {
              setActive(data.job);
              if (data.job.status === 'done' && data.job.result) {
                // 新任务完成后重新读取历史列表：保持当前排序与已加载条数，并更新总数。
                setHistoryTick((value) => value + 1);
              }
            }
          } catch {
            failures += 1;
            if (failures >= 5) {
              fail(t('pollFailed'));
              return;
            }
            nextDelay = 1200;
          }
          if (!stopped) timer = setTimeout(tick, nextDelay);
        };
        timer = setTimeout(tick, 350);
        return () => {
          stopped = true;
          if (timer) clearTimeout(timer);
        };
      }, [active && active.id, active && active.status]);

      // 运行中秒表
      useEffect(() => {
        if (!active || (active.status !== 'queued' && active.status !== 'running')) return;
        setNow(Date.now());
        const timer = setInterval(() => setNow(Date.now()), 1000);
        return () => clearInterval(timer);
      }, [active && active.id, active && active.status]);

      const acceptFile = (file) => {
        if (!file) return;
        const allowed = ['image/jpeg', 'image/png', 'image/webp', 'image/bmp'];
        const nameOk = /\.(jpe?g|png|webp|bmp)$/i.test(file.name || '');
        if (!allowed.includes(file.type) && !nameOk) {
          setRequestError(t('errorFileType'));
          return;
        }
        const maxMb = health?.maxUploadMb || 60;
        if (file.size > maxMb * 1024 * 1024) {
          setRequestError(t('errorFileSize', { mb: maxMb }));
          return;
        }
        setRequestError('');
        if (previewUrl) {
          try {
            URL.revokeObjectURL(previewUrl);
          } catch {}
        }
        let url = '';
        try {
          url = URL.createObjectURL(file);
        } catch {
          setRequestError(t('errorRead'));
          return;
        }
        setSelectedFile(file);
        setPreviewUrl(url);
      };

      const resetToNew = () => {
        setActive(null);
        ui.activeJobId = null;
        setUploading(false);
        setCancelling(false);
        setRequestError('');
        setPrompt('');
        if (previewUrl) {
          try {
            URL.revokeObjectURL(previewUrl);
          } catch {}
        }
        setPreviewUrl('');
        setSelectedFile(null);
      };

      const chooseAnother = () => {
        setActive(null);
        ui.activeJobId = null;
        setUploading(false);
        setCancelling(false);
        setRequestError('');
        setPrompt('');
        if (previewUrl) {
          try {
            URL.revokeObjectURL(previewUrl);
          } catch {}
        }
        setPreviewUrl('');
        setSelectedFile(null);
        setTimeout(() => {
          try {
            inputRef.current?.click();
          } catch {}
        }, 0);
      };

      const submit = async () => {
        if (!selectedFile || uploading) return;
        if (prompt.length > 400) {
          setRequestError(t('promptTooLong'));
          return;
        }
        setRequestError('');
        setCancelling(false);
        setUploading(true);
        try {
          const query = new URLSearchParams({
            filename: selectedFile.name || 'photo.jpg',
            quality,
            subject,
            prompt: prompt.trim(),
          });
          const res = await fetch(`${API}/jobs?${query.toString()}`, {
            method: 'POST',
            headers: { 'Content-Type': selectedFile.type || 'application/octet-stream' },
            body: selectedFile,
          });
          let data = null;
          try {
            data = await res.json();
          } catch {}
          if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
          if (!data?.job?.id) throw new Error(t('errorUnknown'));
          ui.activeJobId = data.job.id;
          setActive(data.job);
        } catch (error) {
          setRequestError(error?.message || t('uploadingFailed'));
        } finally {
          setUploading(false);
        }
      };

      const cancelActive = async () => {
        if (cancelling) return;
        if (!active || active.status === 'done' || active.status === 'error' || active.status === 'cancelled') return;
        setRequestError('');
        setCancelling(true);
        try {
          const res = await fetch(`${API}/jobs/${encodeURIComponent(active.id)}/cancel`, { method: 'POST' });
          const data = await res.json().catch(() => null);
          if (data?.job) setActive(data.job);
          else if (!res.ok) setRequestError(data?.error || t('errorUnknown'));
        } catch (error) {
          setRequestError(error?.message || t('errorUnknown'));
        } finally {
          setCancelling(false);
        }
      };

      const openHistory = (job) => {
        if (deletingId) return;
        const view = {
          id: job.id,
          status: 'done',
          stage: 'done',
          progress: 1,
          message: '',
          quality: job.quality,
          subject: job.subject || 'real',
          prompt: job.backgroundPromptUser || '',
          subjectRequested: job.subjectRequested || (job.subjectInfo?.source === 'classifier' ? 'auto' : job.subject || 'real'),
          subjectInfo: job.subjectInfo || null,
          originalName: job.originalName,
          createdAt: job.createdAt,
          updatedAt: job.createdAt,
          width: job.width,
          height: job.height,
          error: null,
          result: job,
        };
        ui.activeJobId = job.id;
        setActive(view);
        setCancelling(false);
        setRequestError('');
      };

      const changeHistorySort = (nextSort) => {
        if (deletingId) return;
        if (nextSort !== 'newest' && nextSort !== 'oldest') return;
        if (nextSort === historySort) return;
        try {
          window.localStorage.setItem(HISTORY_SORT_KEY, nextSort);
        } catch {}
        setDeleteTargetId(null);
        setDeleteError('');
        setHistoryWindow(0);
        setHistorySort(nextSort);
      };

      const loadMoreHistory = () => {
        if (historyLoading || historyLoadingMore || deletingId) return;
        const current = historyWindow > 0 ? historyWindow : historyPageSize;
        const cap = Math.min(historyTotal > 0 ? historyTotal : current + historyPageSize, HISTORY_MAX_ROWS);
        const next = Math.min(cap, current + historyPageSize);
        if (next <= current) return;
        setHistoryLoadingMore(true);
        setHistoryWindow(next);
      };

      const requestDeleteJob = (job) => {
        if (!job || !job.id || deletingId) return;
        setDeleteError('');
        setDeleteTargetId(job.id);
      };

      const cancelDeleteJob = () => {
        setDeleteTargetId(null);
        setDeleteError('');
      };

      const confirmDeleteJob = async (job) => {
        if (!job || !job.id || deletingId) return;
        setDeletingId(job.id);
        setDeleteError('');
        try {
          const res = await fetch(`${API}/jobs/${encodeURIComponent(job.id)}`, { method: 'DELETE' });
          if (res.ok) {
            setDeleteTargetId(null);
            setJobs((previous) => previous.filter((item) => item.id !== job.id));
            setHistoryTotal((value) => Math.max(0, value - 1));
            if (ui.activeJobId === job.id) {
              // 删除的是当前正在查看的结果：回到干净的选图页面。
              resetToNew();
            }
            setHistoryTick((value) => value + 1);
            return;
          }
          if (res.status === 404) {
            // 已经被删除 / 目录不在了：清掉确认框并刷新列表。
            setDeleteTargetId(null);
            setHistoryTick((value) => value + 1);
            return;
          }
          if (res.status === 409) {
            const data = await res.json().catch(() => null);
            setDeleteError(data?.code === 'delete-busy' ? t('recentDeletePending') : t('recentDeleteActive'));
            return;
          }
          const data = await res.json().catch(() => null);
          setDeleteError(data?.error || t('recentDeleteFailed'));
        } catch {
          setDeleteError(t('recentDeleteFailed'));
        } finally {
          setDeletingId('');
        }
      };

      const recentHistory = {
        jobs,
        total: historyTotal,
        sort: historySort,
        loading: historyLoading,
        loadingMore: historyLoadingMore,
        error: historyError,
        deleteTargetId,
        deletingId,
        deleteError,
        onSortChange: changeHistorySort,
        onRequestDelete: requestDeleteJob,
        onCancelDelete: cancelDeleteJob,
        onConfirmDelete: confirmDeleteJob,
        onLoadMore: loadMoreHistory,
        onReload: () => setHistoryTick((value) => value + 1),
      };

      const showEnvBad = healthDone && health && health.ok === false;
      const showDegraded = healthDone && health && health.ok !== false && health.capabilities && health.capabilities.generative === false;
      const maxMb = health?.maxUploadMb || 60;
      const envBadText = health?.unreachable ? t('envUnreachable') : t('envBad');
      const envNotice = showEnvBad
        ? h(
            'div',
            { className: 'dw-notice dw-notice-error' },
            h('span', { style: { flex: 1 } }, envBadText),
            h('button', { type: 'button', className: 'dw-link-btn', onClick: () => setHealthTick((value) => value + 1) }, t('recheck')),
          )
        : showDegraded
          ? h(
              'div',
              { className: 'dw-notice dw-notice-warn' },
              h('span', { style: { flex: 1 } }, t('envDegraded')),
              h('button', { type: 'button', className: 'dw-link-btn', onClick: () => setHealthTick((value) => value + 1) }, t('recheck')),
            )
          : null;
      const errorNotice = requestError
        ? h('div', { className: 'dw-notice dw-notice-error', role: 'alert', style: { whiteSpace: 'pre-wrap' } }, requestError)
        : null;

      // ---- Header ----
      const header = h(
        'header',
        { className: 'dw-header' },
        h('div', { className: 'dw-mark' }, h(IconMark, { size: 26 })),
        h(
          'div',
          { className: 'dw-header-main' },
          h('h2', { className: 'dw-title', tabIndex: -1 }, t('title')),
          h('p', { className: 'dw-subtitle' }, t('subtitle')),
        ),
        onClose
          ? h(
              'button',
              {
                type: 'button',
                className: 'dw-icon-btn',
                onClick: onClose,
                disabled: uploading,
                'aria-label': t('close'),
                title: uploading ? t('uploading') : t('close'),
              },
              h(CloseIcon),
            )
          : null,
      );

      // ---- Footer ----
      const footer = h(
        'div',
        { className: 'dw-footer' },
        h('span', { className: 'dw-footer-note' }, h(LockIcon), t('footerLocal')),
        h(
          'span',
          { className: 'dw-footer-links' },
          h('span', null, t('badgeRes')),
          h(
            'a',
            {
              className: 'dw-footer-link',
              href: FEEDBACK_URL,
              target: '_blank',
              rel: 'noopener noreferrer',
              'aria-label': t('feedbackAria'),
            },
            t('feedbackLink'),
          ),
        ),
      );

      let content = null;

      if (active) {
        if (active.status === 'done' && active.result) {
          content = h(ResultView, { t, job: active, onNew: resetToNew, history: recentHistory, onOpenHistory: openHistory });
        } else if (active.status === 'cancelled') {
          content = h(
            'div',
            null,
            errorNotice,
            h(
              'div',
              { className: 'dw-error dw-cancelled', role: 'status' },
              h('div', { className: 'dw-error-icon', 'aria-hidden': 'true' }, h('span', { style: { fontSize: '22px', lineHeight: 1 } }, '–')),
              h('h3', { className: 'dw-error-title' }, t('cancelledTitle')),
              h('p', { className: 'dw-error-text' }, t('cancelledText')),
              h(
                'div',
                { className: 'dw-actions' },
                selectedFile ? h('button', { type: 'button', className: 'dw-btn dw-btn-primary', onClick: submit, disabled: uploading }, uploading ? t('uploading') : t('retry')) : null,
                h('button', { type: 'button', className: 'dw-btn', onClick: chooseAnother }, t('chooseAgain')),
              ),
            ),
          );
        } else if (active.status === 'error') {
          content = h(
            'div',
            null,
            errorNotice,
            h(
              'div',
              { className: 'dw-error', role: 'alert' },
              h('div', { className: 'dw-error-icon', 'aria-hidden': 'true' }, h('span', { style: { fontSize: '22px', lineHeight: 1 } }, '!')),
              h('h3', { className: 'dw-error-title' }, t('errorTitle')),
              h('p', { className: 'dw-error-text' }, active.error || active.message || t('errorUnknown')),
              h(
                'div',
                { className: 'dw-actions' },
                selectedFile ? h('button', { type: 'button', className: 'dw-btn dw-btn-primary', onClick: submit, disabled: uploading }, uploading ? t('uploading') : t('retry')) : null,
                h('button', { type: 'button', className: 'dw-btn', onClick: chooseAnother }, t('chooseAgain')),
              ),
            ),
          );
        } else {
          const step = stepFor(active);
          const pct = Math.round(Math.max(0, Math.min(1, Number(active.progress) || 0)) * 100);
          const elapsed = Math.max(0, now - Date.parse(active.createdAt || new Date().toISOString()));
          const steps = [
            { n: 1, title: t('step1'), desc: t('step1Desc') },
            { n: 2, title: t('step2'), desc: t('step2Desc') },
            { n: 3, title: t('step3'), desc: t('step3Desc') },
          ];
          content = h(
            'div',
            null,
            errorNotice,
            h(
              'div',
              { className: 'dw-running' },
              h('div', { className: 'dw-spinner', 'aria-hidden': 'true' }),
              h('h3', { className: 'dw-running-title' }, t('runningTitle')),
              h('p', { className: 'dw-running-msg', 'aria-live': 'polite' }, active.message || t('envChecking')),
              h('div', { className: 'dw-running-meta' }, `${pct}% · ${formatElapsed(elapsed)}`),
              h(
                'div',
                { className: 'dw-progress-track', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': pct, 'aria-label': t('runningTitle') },
                h('div', { className: 'dw-progress-fill', style: { width: `${Math.max(3, pct)}%` } }),
              ),
              h(
                'div',
                { className: 'dw-steps' },
                ...steps.map((s) =>
                  h(
                    'div',
                    { key: s.n, className: 'dw-step' + (s.n === step ? ' dw-step-active' : s.n < step ? ' dw-step-done' : '') },
                    h('span', { className: 'dw-step-num' }, s.n < step ? h(CheckIcon) : String(s.n)),
                    h('div', { className: 'dw-step-title' }, s.title),
                    h('div', { className: 'dw-step-desc' }, s.desc),
                  ),
                ),
              ),
              h('p', { className: 'dw-tip' }, t('runningTip')),
              h('p', { className: 'dw-tip dw-tip-resource' }, t('runningResource')),
              h(
                'div',
                { className: 'dw-actions' },
                h('button', { type: 'button', className: 'dw-btn', onClick: cancelActive, disabled: cancelling }, cancelling ? t('cancelling') : t('runningCancel')),
              ),
            ),
          );
        }
      } else if (selectedFile) {
        content = h(
          'div',
          null,
          envNotice,
          errorNotice,
          h(ResourceNotice, { t }),
          h(
            'div',
            { className: 'dw-selected-layout' },
            h(
              'div',
              null,
              h(
                'div',
                { className: 'dw-photo-frame' },
                previewUrl ? h('img', { src: previewUrl, alt: selectedFile.name || 'preview' }) : null,
              ),
              h(
                'div',
                { className: 'dw-file-meta' },
                h('span', null, selectedFile.name || 'photo'),
                h('span', null, formatBytes(selectedFile.size || 0)),
              ),
            ),
            h(
              'div',
              null,
              h('h3', { className: 'dw-side-title' }, t('selectedTitle')),
              h('p', { className: 'dw-side-text' }, t('selectedNote')),
              h(QualityPicker, { t, quality, onChange: setQuality }),
              h(SubjectPicker, { t, subject, onChange: setSubject }),
              h(PromptField, { t, prompt, onChange: setPrompt }),
              h(
                'div',
                { className: 'dw-actions', style: { marginTop: '14px' } },
                h(
                  'button',
                  { type: 'button', className: 'dw-btn dw-btn-primary', onClick: submit, disabled: uploading || showEnvBad },
                  uploading ? h('span', { className: 'dw-spinner dw-spinner-sm', 'aria-hidden': 'true' }) : null,
                  uploading ? t('uploading') : t('start'),
                ),
                h('button', { type: 'button', className: 'dw-btn dw-btn-ghost', onClick: resetToNew, disabled: uploading }, t('change')),
              ),
              h('p', { className: 'dw-intro' }, t('keepNote')),
            ),
          ),
        );
      } else {
        content = h(
          'div',
          null,
          h(
            'div',
            { className: 'dw-pills' },
            h('span', { className: 'dw-chip' }, h('span', { className: 'dw-chip-dot' }), t('badgeLocal')),
            h('span', { className: 'dw-chip' }, t('badgeRes')),
            h('span', { className: 'dw-chip' }, t('badgeGen')),
          ),
          envNotice,
          errorNotice,
          h(ResourceNotice, { t }),
          h(
            'div',
            {
              className: 'dw-drop' + (dragging ? ' dw-dragging' : ''),
              role: 'button',
              tabIndex: 0,
              'aria-label': t('dropTitle'),
              onClick: () => inputRef.current?.click(),
              onKeyDown: (event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  inputRef.current?.click();
                }
              },
              onDragOver: (event) => {
                event.preventDefault();
                setDragging(true);
              },
              onDragLeave: (event) => {
                event.preventDefault();
                setDragging(false);
              },
              onDrop: (event) => {
                event.preventDefault();
                setDragging(false);
                const file = event.dataTransfer?.files?.[0];
                if (file) acceptFile(file);
              },
            },
            h('div', { className: 'dw-drop-icon' }, h(ImagePlusIcon)),
            h('div', { className: 'dw-drop-title' }, t('dropTitle')),
            h('div', { className: 'dw-drop-hint' }, t('dropHint', { mb: maxMb })),
          ),
          h('input', {
            ref: inputRef,
            type: 'file',
            accept: 'image/jpeg,image/png,image/webp,image/bmp',
            style: { display: 'none' },
            onChange: (event) => {
              const file = event.target.files && event.target.files[0];
              if (file) acceptFile(file);
              try {
                event.target.value = '';
              } catch {}
            },
          }),
          h(
            'p',
            { className: 'dw-intro' },
            h('strong', { style: { color: 'var(--dsw-alias-label-primary)' } }, t('introTitle') + '：'),
            t('introBody'),
          ),
          h(QualityPicker, { t, quality, onChange: setQuality }),
          h(SubjectPicker, { t, subject, onChange: setSubject }),
          h(PromptField, { t, prompt, onChange: setPrompt }),
          h(RecentJobs, { t, history: recentHistory, onOpen: openHistory }),
        );
      }

      return h(
        'div',
        { className: 'dw-studio ' + (mode === 'overlay' ? 'dw-mode-overlay' : 'dw-mode-settings'), ref: studioRef },
        header,
        h('div', { className: 'dw-body' }, content, footer),
      );
    }

    // -----------------------------------------------------------------------
    // 槽位组件
    // -----------------------------------------------------------------------
    function ComposerEntry({ t }) {
      return h(
        React.Fragment,
        null,
        h(Style),
        h(
          'div',
          { className: 'dw-entry' },
          h(
            'button',
            {
              type: 'button',
              className: 'dw-entry-btn',
              title: t('entryAria'),
              'aria-label': t('entryAria'),
              'aria-haspopup': 'dialog',
              onClick: () => setOverlayOpen(true),
            },
            h(IconMark, { size: 15 }),
            h('span', null, t('entry')),
          ),
        ),
      );
    }

    function Overlay({ t }) {
      const open = useOverlayOpen();
      const dialogRef = useRef(null);
      const requestClose = () => {
        // 上传请求尚未返回时先不关闭，否则重开弹窗时还没记录任务号，会丢失跟踪。
        if (ui.uploading) return;
        setOverlayOpen(false);
      };
      useEffect(() => {
        if (!open) return;
        const previous = document.activeElement;
        const previousOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        const timer = setTimeout(() => {
          try {
            dialogRef.current?.focus();
          } catch {}
        }, 0);
        const onKeyDown = (event) => {
          if (event.key === 'Escape') {
            if (ui.uploading) return;
            event.preventDefault();
            setOverlayOpen(false);
            return;
          }
          if (event.key === 'Tab') {
            const root = dialogRef.current;
            if (!root) return;
            const nodes = Array.from(
              root.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), [tabindex="0"]'),
            ).filter((el) => {
              try {
                return el.offsetWidth > 0 || el.offsetHeight > 0 || el.getClientRects().length > 0;
              } catch {
                return false;
              }
            });
            if (!nodes.length) return;
            const first = nodes[0];
            const last = nodes[nodes.length - 1];
            if (event.shiftKey) {
              if (document.activeElement === first || document.activeElement === root) {
                event.preventDefault();
                last.focus();
              }
            } else if (document.activeElement === last) {
              event.preventDefault();
              first.focus();
            }
          }
        };
        document.addEventListener('keydown', onKeyDown, true);
        return () => {
          clearTimeout(timer);
          document.removeEventListener('keydown', onKeyDown, true);
          document.body.style.overflow = previousOverflow;
          try {
            previous?.focus?.();
          } catch {}
        };
      }, [open]);

      if (!open) return null;
      return h(
        React.Fragment,
        null,
        h(Style),
        h(
          'div',
          {
            className: 'dw-backdrop',
            onMouseDown: (event) => {
              if (event.target === event.currentTarget) requestClose();
            },
          },
          h(
            'div',
            { className: 'dw-modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': t('title'), tabIndex: -1, ref: dialogRef },
            h(Studio, { t, mode: 'overlay', onClose: requestClose }),
          ),
        ),
      );
    }

    function SettingsSection({ t }) {
      return h(
        React.Fragment,
        null,
        h(Style),
        h('div', { className: 'dw-settings-wrap' }, h('div', { className: 'dw-settings' }, h(Studio, { t, mode: 'settings' }))),
      );
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => {
          try {
            return ctx.locale.register(NS, { zh: dictZh, en: dictEn });
          } catch {
            return undefined;
          }
        }, 'depth-wallpaper: locale');
        const t = makeTranslator(ctx);

        ctx.slots.inject('conversation.composer.dock', () =>
          ctx.slots.register(
            {
              name: 'conversation.composer.dock',
              id: 'depth-wallpaper-entry',
              order: 8,
              label: () => t('entry'),
            },
            (props) => h(ComposerEntry, { ...props, t }),
          ),
        );

        ctx.slots.inject('shell.overlay', () =>
          ctx.slots.register(
            {
              name: 'shell.overlay',
              id: 'depth-wallpaper-dialog',
              order: 60,
              label: () => t('title'),
            },
            (props) => h(Overlay, { ...props, t, ctx }),
          ),
        );

        ctx.slots.inject('settings.section', () =>
          ctx.slots.register(
            {
              name: 'settings.section',
              id: 'depth-wallpaper',
              order: 50,
              label: () => t('nav'),
              locale: NS,
            },
            () => h(SettingsSection, { t }),
          ),
        );
      },
    };
  },
});

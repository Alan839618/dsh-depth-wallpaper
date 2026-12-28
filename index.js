/**
 * 景深壁纸 · DSH Host 插件
 *
 * 负责：
 *  - 注册 Agent 工具 depth_wallpaper（同一套处理流水线，供对话调用）
 *  - 提供本机 Web API（上传、进度轮询、预览、下载、取消、历史）
 *
 * 所有 AI 推理由 scripts/pipeline.py 在插件自带的 Python 运行时中完成；
 * 图片只写到本机输出目录，不发送到任何外部网络。
 */
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createReadStream, existsSync, statSync } from 'node:fs';
import { promises as fsp } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROUTE_PREFIX = '/dsh-depth-wallpaper';
const PIPELINE = path.join(__dirname, 'scripts', 'pipeline.py');
const MODELS_DIR = path.join(__dirname, 'runtime', 'models');
const HR_MODEL = path.join(MODELS_DIR, 'birefnet_hr_matting_fp16.onnx');
const FAST_MODEL = path.join(MODELS_DIR, 'birefnet_portrait_fp16.onnx');
const LAMA_MODEL = path.join(MODELS_DIR, 'biglama_dynamic.onnx');
const ANIME_MATTE_MODEL = path.join(MODELS_DIR, 'isnet_anime.onnx');
const ANIME_CLASSIFIER = path.join(MODELS_DIR, 'anime_real_mobilenet.onnx');
const ESRGAN_MODEL = path.join(MODELS_DIR, 'real_esrgan_x2_fp16.onnx');
const WD_TAGGER_MODEL = path.join(MODELS_DIR, 'wd-vit-tagger-v3.onnx');
const WD_TAGGER_TAGS = path.join(MODELS_DIR, 'wd-vit-tagger-v3.tags.csv');
const SDXL_DIR = path.join(MODELS_DIR, 'sdxl-inpaint');
const SDXL_UNET_FP16 = path.join(SDXL_DIR, 'unet', 'diffusion_pytorch_model.fp16.safetensors');
const SDXL_UNET_INT8 = path.join(SDXL_DIR, 'unet-int8', 'diffusion_pytorch_model.safetensors');
const SDXL_SHARED_WEIGHTS = [
  path.join(SDXL_DIR, 'text_encoder', 'model.fp16.safetensors'),
  path.join(SDXL_DIR, 'text_encoder_2', 'model.fp16.safetensors'),
  path.join(SDXL_DIR, 'vae', 'diffusion_pytorch_model.fp16.safetensors'),
];
const IMAGE_EXTENSIONS = new Set(['.jpg', '.jpeg', '.png', '.webp', '.bmp']);
const ASSET_NAMES = new Set(['foreground.png', 'background.png', 'alpha.png', 'layers.zip']);
const QUALITY_LABEL = { high: '高清', fast: '快速' };
const SUBJECT_LABEL = { auto: '自动识别', real: '真人', anime: '二次元' };

export const name = 'depth-wallpaper';
export const inject = ['tools', 'webServer'];

function normalizeConfig(raw) {
  const config = raw && typeof raw === 'object' ? raw : {};
  const number = (value, fallback, min, max) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return fallback;
    return Math.min(max, Math.max(min, parsed));
  };
  return {
    outputDir: typeof config.outputDir === 'string' ? config.outputDir.trim() : '',
    pythonPath: typeof config.pythonPath === 'string' ? config.pythonPath.trim() : '',
    maxUploadMb: number(config.maxUploadMb, 60, 5, 200),
    historyLimit: number(config.historyLimit, 12, 1, 50),
  };
}

function defaultPythonPath(config) {
  if (config.pythonPath) return config.pythonPath;
  const win = path.join(__dirname, 'runtime', 'venv', 'Scripts', 'python.exe');
  const posix = path.join(__dirname, 'runtime', 'venv', 'bin', 'python');
  return process.platform === 'win32' ? win : posix;
}

function timestampId() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const stamp = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
  return `${stamp}-${randomBytes(3).toString('hex')}`;
}

function safeOriginalName(name) {
  const base = path.basename(String(name || 'photo').replace(/[\u0000-\u001f]/g, '')).slice(0, 160);
  return base || 'photo';
}

function extensionFor(filename, contentType) {
  let ext = path.extname(filename || '').toLowerCase();
  if (ext === '.jpeg') ext = '.jpg';
  if (IMAGE_EXTENSIONS.has(ext)) return ext;
  const type = String(contentType || '').split(';')[0].trim().toLowerCase();
  if (type === 'image/png') return '.png';
  if (type === 'image/webp') return '.webp';
  if (type === 'image/bmp') return '.bmp';
  if (type === 'image/jpeg') return '.jpg';
  return '.jpg';
}

function formatDuration(ms) {
  if (!Number.isFinite(ms) || ms <= 0) return '未知';
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${seconds} 秒`;
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return rest ? `${minutes} 分 ${rest} 秒` : `${minutes} 分钟`;
}

function sendJson(res, status, value) {
  const body = Buffer.from(JSON.stringify(value), 'utf8');
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': String(body.length),
    'Cache-Control': 'no-store',
  });
  res.end(body);
}

function sendText(res, status, text, type = 'text/plain; charset=utf-8') {
  const body = Buffer.from(text, 'utf8');
  res.writeHead(status, {
    'Content-Type': type,
    'Content-Length': String(body.length),
    'Cache-Control': 'no-store',
  });
  res.end(body);
}

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const declared = Number(req.headers['content-length'] || 0);
    if (Number.isFinite(declared) && declared > limit) {
      const error = new Error(`图片文件太大，最大允许 ${Math.round(limit / 1024 / 1024)} MB。`);
      error.status = 413;
      reject(error);
      req.resume();
      return;
    }
    const chunks = [];
    let total = 0;
    let done = false;
    req.on('data', (chunk) => {
      if (done) return;
      total += chunk.length;
      if (total > limit) {
        done = true;
        const error = new Error(`图片文件太大，最大允许 ${Math.round(limit / 1024 / 1024)} MB。`);
        error.status = 413;
        reject(error);
        req.resume();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (!done) resolve(Buffer.concat(chunks));
    });
    req.on('error', (error) => {
      if (!done) reject(error);
    });
  });
}

function contentTypeFor(filename) {
  const ext = path.extname(filename).toLowerCase();
  if (ext === '.png') return 'image/png';
  if (ext === '.jpg' || ext === '.jpeg') return 'image/jpeg';
  if (ext === '.webp') return 'image/webp';
  if (ext === '.bmp') return 'image/bmp';
  if (ext === '.zip') return 'application/zip';
  return 'application/octet-stream';
}

export function apply(ctx, rawConfig = {}) {
  const config = normalizeConfig(rawConfig);
  const workingDirectory = ctx.get('workingDirectory');
  // defaultDirectory 在 Desktop 里是 profile 目录，不适合当作用户可见的输出位置。
  // 本 profile 的 cordis.patch.yml 把 outputDir 指向工作目录；未配置时回退到用户主目录。
  const defaultOutputDir = config.outputDir
    ? path.resolve(config.outputDir)
    : path.join(os.homedir(), '景深壁纸输出');
  const pythonPath = defaultPythonPath(config);
  const uploadLimit = config.maxUploadMb * 1024 * 1024;

  /** @type {Map<string, any>} */
  const jobs = new Map();
  const disposers = [];
  let disposed = false;

  const existsModel = (file) => {
    try {
      return statSync(file).size > 50_000_000;
    } catch {
      return false;
    }
  };
  const existsFile = (file) => {
    try {
      return statSync(file).size > 0;
    } catch {
      return false;
    }
  };
  const torchReady = () => {
    const win = path.join(__dirname, 'runtime', 'venv', 'Lib', 'site-packages', 'torch', '__init__.py');
    const posix = path.join(__dirname, 'runtime', 'venv', 'lib', 'python3.10', 'site-packages', 'torch', '__init__.py');
    return existsFile(win) || existsFile(posix);
  };
  const sdxlReady = () =>
    (existsModel(SDXL_UNET_INT8) || existsModel(SDXL_UNET_FP16)) &&
    SDXL_SHARED_WEIGHTS.every(existsModel) &&
    existsFile(path.join(SDXL_DIR, 'model_index.json'));

  async function ensureDir(dir) {
    await fsp.mkdir(dir, { recursive: true });
  }

  function resolveJobDir(outputDir, jobId) {
    const dir = path.resolve(outputDir, jobId);
    if (!dir.startsWith(path.resolve(outputDir) + path.sep)) throw new Error('非法任务目录');
    return dir;
  }

  function jobView(job) {
    return {
      id: job.id,
      status: job.status,
      stage: job.stage,
      progress: job.progress,
      message: job.message,
      createdAt: job.createdAt,
      updatedAt: job.updatedAt,
      quality: job.quality,
      subject: job.subject,
      prompt: job.prompt,
      subjectResolved: job.result?.subject || null,
      backgroundEngine: job.result?.backgroundEngine || null,
      originalName: job.originalName,
      width: job.width ?? job.result?.width ?? null,
      height: job.height ?? job.result?.height ?? null,
      error: job.error || null,
      result: job.status === 'done' ? job.result : null,
    };
  }

  function finishJob(job, status, extra = {}) {
    if (job._settled) return;
    job._settled = true;
    job.status = status;
    Object.assign(job, extra);
    job.updatedAt = new Date().toISOString();
    if (job._resolve) job._resolve(job);
    if (job._resolveDone) job._resolveDone(jobView(job));
  }

  async function readMeta(dir, id) {
    try {
      const raw = await fsp.readFile(path.join(dir, 'meta.json'), 'utf8');
      const meta = JSON.parse(raw);
      if (!meta || typeof meta !== 'object' || !meta.width || !meta.height) return null;
      return meta;
    } catch {
      return null;
    }
  }

  function resultFromMeta(meta, dir, id) {
    return {
      ...meta,
      id,
      directory: dir,
      foreground: path.join(dir, 'foreground.png'),
      background: path.join(dir, 'background.png'),
      alpha: path.join(dir, 'alpha.png'),
      zip: path.join(dir, 'layers.zip'),
    };
  }

  async function collectJobs() {
    await ensureDir(defaultOutputDir);
    let entries = [];
    try {
      entries = await fsp.readdir(defaultOutputDir, { withFileTypes: true });
    } catch {
      return [];
    }
    const found = [];
    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      const id = entry.name;
      if (!/^[0-9A-Za-z_-]+$/.test(id)) continue;
      const dir = path.join(defaultOutputDir, id);
      const meta = await readMeta(dir, id);
      if (!meta) continue;
      try {
        if (!existsSync(path.join(dir, 'foreground.png')) || !existsSync(path.join(dir, 'background.png'))) continue;
      } catch {
        continue;
      }
      found.push({
        ...meta,
        id,
        foreground: path.join(dir, 'foreground.png'),
        background: path.join(dir, 'background.png'),
        zip: path.join(dir, 'layers.zip'),
      });
    }
    return found;
  }

  function jobTimestamp(job) {
    const parsed = Date.parse(String(job.createdAt || ''));
    if (Number.isFinite(parsed)) return parsed;
    // 旧 meta 若缺少 createdAt，退回到目录名里的时间戳（YYYYMMDD-HHmmss-xxxxxx）。
    const match = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(String(job.id || ''));
    if (match) {
      return new Date(
        Number(match[1]),
        Number(match[2]) - 1,
        Number(match[3]),
        Number(match[4]),
        Number(match[5]),
        Number(match[6]),
      ).getTime();
    }
    return 0;
  }

  function orderJobs(found, sort = 'newest') {
    const direction = sort === 'oldest' ? 1 : -1;
    return [...found].sort((a, b) => {
      const delta = (jobTimestamp(a) - jobTimestamp(b)) * direction;
      if (delta) return delta;
      return String(a.id).localeCompare(String(b.id)) * direction;
    });
  }

  // 历史列表：sort = newest（默认，最新在前）| oldest（最早在前）；limit / offset 用于分页。
  async function queryJobs({ sort = 'newest', limit = config.historyLimit, offset = 0 } = {}) {
    const cleanSort = sort === 'oldest' ? 'oldest' : 'newest';
    const numericLimit = Math.floor(Number(limit));
    const cleanLimit = Number.isFinite(numericLimit) && numericLimit > 0
      ? Math.min(2000, numericLimit)
      : config.historyLimit;
    const numericOffset = Math.floor(Number(offset));
    const cleanOffset = Number.isFinite(numericOffset) && numericOffset > 0 ? numericOffset : 0;
    const all = orderJobs(await collectJobs(), cleanSort);
    return {
      jobs: all.slice(cleanOffset, cleanOffset + cleanLimit),
      total: all.length,
      offset: cleanOffset,
      limit: cleanLimit,
      sort: cleanSort,
    };
  }

  async function listJobs(limit = config.historyLimit) {
    const result = await queryJobs({ limit });
    return result.jobs;
  }

  const deletingJobs = new Set();

  // 只允许删除「最近生成」里能看到的已完成结果：整个任务目录（人物层、场景层、ZIP、输入副本、日志）一并移除。
  // 运行中 / 排队中的任务返回 409；不是历史结果的目录（没有 meta.json 或缺少两层图片）不会被删除。
  async function deleteJob(id) {
    if (typeof id !== 'string' || !/^[0-9A-Za-z_-]+$/.test(id)) {
      throw Object.assign(new Error('非法任务编号'), { status: 400 });
    }
    const job = jobs.get(id);
    if (job && !job._settled) {
      throw Object.assign(new Error('任务正在运行中，暂时不能删除。'), { status: 409, code: 'job-active' });
    }
    if (deletingJobs.has(id)) {
      throw Object.assign(new Error('该任务正在删除中，请稍候。'), { status: 409, code: 'delete-busy' });
    }
    deletingJobs.add(id);
    try {
      const dir = resolveJobDir(defaultOutputDir, id);
      let stat = null;
      try {
        stat = await fsp.lstat(dir);
      } catch (error) {
        if (error?.code !== 'ENOENT') throw error;
      }
      if (stat) {
        if (stat.isSymbolicLink() || !stat.isDirectory()) {
          throw Object.assign(new Error('非法任务目录'), { status: 400 });
        }
        const meta = await readMeta(dir, id);
        const hasLayers = existsSync(path.join(dir, 'foreground.png')) && existsSync(path.join(dir, 'background.png'));
        if (!meta || !hasLayers) {
          throw Object.assign(new Error('该目录不是可删除的历史结果。'), { status: 404 });
        }
        await fsp.rm(dir, { recursive: true, force: true, maxRetries: 3, retryDelay: 120 });
      }
      jobs.delete(id);
      return { id };
    } finally {
      deletingJobs.delete(id);
    }
  }

  function pipeFile(res, filePath, { downloadName = '', asciiName = '', inline = true } = {}) {
    return new Promise((resolve) => {
      let stat;
      try {
        stat = statSync(filePath);
      } catch {
        sendJson(res, 404, { error: '文件不存在或已被清理' });
        resolve();
        return;
      }
      const headers = {
        'Content-Type': contentTypeFor(filePath),
        'Content-Length': String(stat.size),
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
      };
      if (downloadName) {
        const fallback = (asciiName || downloadName.replace(/[^\x20-\x7E]/g, '_')).replace(/["\\]/g, '_');
        headers['Content-Disposition'] =
          `attachment; filename="${fallback}"; filename*=UTF-8''${encodeURIComponent(downloadName)}`;
      } else if (!inline) {
        headers['Content-Disposition'] = 'attachment';
      }
      res.writeHead(200, headers);
      const stream = createReadStream(filePath);
      stream.on('error', () => {
        try {
          res.destroy();
        } catch {}
        resolve();
      });
      res.on('close', resolve);
      stream.pipe(res);
    });
  }

  async function startJob({ buffer, inputPath, filename, contentType, quality = 'high', subject = 'auto', prompt = '', outputDir, originalName }) {
    if (disposed) throw Object.assign(new Error('插件正在卸载，无法开始新任务'), { status: 503 });
    if (!['high', 'fast'].includes(quality)) throw Object.assign(new Error('不支持的画质档位'), { status: 400 });
    if (!['auto', 'real', 'anime'].includes(subject)) throw Object.assign(new Error('不支持的人物类型'), { status: 400 });
    const cleanPrompt = String(prompt || '').trim().slice(0, 400);
    const destRoot = path.resolve(outputDir || defaultOutputDir);
    const id = timestampId();
    const dir = resolveJobDir(destRoot, id);
    await ensureDir(dir);
    const ext = extensionFor(filename, contentType);
    const inputName = `input${ext}`;
    const savedInput = path.join(dir, inputName);
    const original = safeOriginalName(originalName || filename || path.basename(inputPath || 'photo'));

    if (buffer) {
      await fsp.writeFile(savedInput, buffer);
    } else if (inputPath) {
      await fsp.copyFile(inputPath, savedInput);
    } else {
      throw Object.assign(new Error('缺少图片内容'), { status: 400 });
    }

    const now = new Date().toISOString();
    const job = {
      id,
      dir,
      inputPath: savedInput,
      inputName,
      originalName: original,
      quality,
      subject,
      prompt: cleanPrompt,
      status: 'queued',
      stage: 'queued',
      progress: 0,
      message: '已收到图片，等待开始…',
      createdAt: now,
      updatedAt: now,
      error: '',
      result: null,
      _settled: false,
      _result: null,
      _pythonError: '',
      _cancelled: false,
      child: null,
    };
    job._donePromise = new Promise((resolve) => {
      job._resolveDone = resolve;
    });
    jobs.set(id, job);

    const python = pythonPath;
    if (!existsSync(python) || !existsSync(PIPELINE)) {
      finishJob(job, 'error', {
        error: '算法运行环境未就绪：缺少 runtime/venv 或 scripts/pipeline.py。请在插件目录运行 scripts/setup_runtime.ps1，或重新安装插件。',
      });
      return job;
    }

    const args = [
      '-u',
      PIPELINE,
      '--input',
      savedInput,
      '--output-dir',
      dir,
      '--quality',
      quality,
      '--subject',
      subject,
      '--prompt',
      cleanPrompt,
      '--engine',
      'auto',
      '--original-name',
      original,
    ];
    let child;
    try {
      child = spawn(python, args, {
        cwd: __dirname,
        env: {
          ...process.env,
          PYTHONUTF8: '1',
          PYTHONIOENCODING: 'utf-8',
          PYTHONDONTWRITEBYTECODE: '1',
        },
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
    } catch (error) {
      finishJob(job, 'error', { error: `无法启动算法进程：${error.message || error}` });
      return job;
    }
    job.child = child;
    job.status = 'running';
    job.message = '正在启动本地算法…';
    job.updatedAt = new Date().toISOString();

    let stdoutBuffer = '';
    let stderrTail = '';
    let stderrAll = '';
    const handleLine = (line) => {
      const trimmed = line.trim();
      if (!trimmed) return;
      let event;
      try {
        event = JSON.parse(trimmed);
      } catch {
        return;
      }
      if (!event || typeof event !== 'object') return;
      if (event.type === 'progress') {
        job.stage = String(event.stage || job.stage);
        job.progress = Math.max(0, Math.min(1, Number(event.progress) || 0));
        job.message = String(event.message || job.message);
        job.updatedAt = new Date().toISOString();
      } else if (event.type === 'result') {
        job._result = event.result;
      } else if (event.type === 'error') {
        job._pythonError = String(event.message || '').trim();
      }
    };
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk) => {
      stdoutBuffer += chunk;
      let index;
      while ((index = stdoutBuffer.indexOf('\n')) >= 0) {
        const line = stdoutBuffer.slice(0, index);
        stdoutBuffer = stdoutBuffer.slice(index + 1);
        handleLine(line);
      }
    });
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (chunk) => {
      stderrAll += chunk;
      if (stderrAll.length > 100_000) stderrAll = stderrAll.slice(-100_000);
      stderrTail = (stderrTail + chunk).slice(-8000);
    });
    child.on('error', (error) => {
      finishJob(job, 'error', { error: `无法启动算法进程：${error.message || error}` });
    });
    child.on('close', async (code) => {
      if (stdoutBuffer.trim()) handleLine(stdoutBuffer.trim());
      job.child = null;
      try {
        await fsp.writeFile(path.join(dir, 'pipeline.log'), stderrAll.slice(-100_000), 'utf8');
      } catch {}
      if (job._cancelled) {
        finishJob(job, 'cancelled', { error: '任务已取消', message: '任务已取消' });
        try {
          await fsp.rm(dir, { recursive: true, force: true });
        } catch {}
        return;
      }
      if (code !== 0 || !job._result) {
        let message = job._pythonError;
        if (!message) {
          const errLines = stderrTail
            .split(/\r?\n/)
            .map((line) => line.trim())
            .filter((line) => line && !line.startsWith('[depth-wallpaper] Unhandled error'))
            .slice(-3);
          message = errLines.join(' ').replace(/^\[depth-wallpaper\]\s*/gm, '').slice(0, 600);
        }
        if (!message) message = `处理失败（退出码 ${code}）。请查看任务目录下的 pipeline.log。`;
        finishJob(job, 'error', { error: message, message: '处理失败' });
        return;
      }
      const meta = await readMeta(dir, id);
      if (!meta) {
        finishJob(job, 'error', { error: '处理已完成，但未找到输出元数据 meta.json。', message: '处理失败' });
        return;
      }
      const result = resultFromMeta(meta, dir, id);
      finishJob(job, 'done', {
        result,
        width: meta.width,
        height: meta.height,
        progress: 1,
        stage: 'done',
        message: '两层图片已生成',
      });
    });
    return job;
  }

  function cancelJob(jobId) {
    const job = jobs.get(jobId);
    if (!job) return false;
    if (job._settled) return false;
    job._cancelled = true;
    job.message = '正在取消…';
    job.updatedAt = new Date().toISOString();
    const child = job.child;
    if (child && child.pid) {
      try {
        if (process.platform === 'win32') {
          spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }).on('error', () => {});
        } else {
          child.kill('SIGTERM');
        }
      } catch {}
      // 某些情况下 taskkill 可能被系统策略拦截；避免界面永远停在「正在取消」。
      const fallback = setTimeout(() => {
        if (!job._settled) finishJob(job, 'cancelled', { error: '任务已取消', message: '任务已取消' });
      }, 8000);
      if (typeof fallback.unref === 'function') fallback.unref();
    } else {
      finishJob(job, 'cancelled', { error: '任务已取消', message: '任务已取消' });
    }
    return true;
  }

  async function handleApi(req, res, url) {
    const pathname = url.pathname;
    const method = req.method || 'GET';
    if (pathname === ROUTE_PREFIX || pathname === `${ROUTE_PREFIX}/`) {
      return sendJson(res, 200, {
        name: '景深壁纸',
      version: '2.5.0',
        api: `${ROUTE_PREFIX}/api`,
        capabilities: { generative: sdxlReady() && torchReady(), anime: existsModel(ANIME_MATTE_MODEL) || existsModel(HR_MODEL) },
      });
    }
    if (pathname === `${ROUTE_PREFIX}/api/health` && method === 'GET') {
      const health = {
        ok: existsSync(pythonPath) && existsSync(PIPELINE) && existsModel(HR_MODEL) && existsModel(LAMA_MODEL),
        python: existsSync(pythonPath),
        pipeline: existsSync(PIPELINE),
        models: {
          high: existsModel(HR_MODEL),
          fast: existsModel(FAST_MODEL),
          inpaint: existsModel(LAMA_MODEL),
          sdxl: sdxlReady(),
          sdxlUnetInt8: existsModel(SDXL_UNET_INT8),
          sdxlUnetFp16: existsModel(SDXL_UNET_FP16),
          animeMatte: existsModel(ANIME_MATTE_MODEL),
          classifier: existsFile(ANIME_CLASSIFIER),
          esrgan: existsFile(ESRGAN_MODEL),
          wdTagger: existsFile(WD_TAGGER_MODEL) && existsFile(WD_TAGGER_TAGS),
        },
        capabilities: {
          generative: sdxlReady() && torchReady(),
          anime: existsModel(ANIME_MATTE_MODEL) || existsModel(HR_MODEL),
          real: true,
        },
        outputDir: defaultOutputDir,
        maxUploadMb: config.maxUploadMb,
        historyLimit: config.historyLimit,
      };
      return sendJson(res, 200, health);
    }
    if (pathname === `${ROUTE_PREFIX}/api/jobs` && method === 'GET') {
      const sort = url.searchParams.get('sort') === 'oldest' ? 'oldest' : 'newest';
      const rawLimit = url.searchParams.get('limit');
      const rawOffset = url.searchParams.get('offset');
      const result = await queryJobs({
        sort,
        limit: rawLimit === null ? config.historyLimit : rawLimit,
        offset: rawOffset === null ? 0 : rawOffset,
      });
      return sendJson(res, 200, {
        ...result,
        active: [...jobs.values()].filter((j) => !j._settled).map(jobView),
      });
    }
    if (pathname === `${ROUTE_PREFIX}/api/jobs` && method === 'POST') {
      let body;
      try {
        body = await readBody(req, uploadLimit);
      } catch (error) {
        return sendJson(res, error.status || 400, { error: error.message || '读取上传内容失败' });
      }
      if (!body || body.length < 128) return sendJson(res, 400, { error: '上传内容为空或过小。' });
      const filename = safeOriginalName(url.searchParams.get('filename') || 'photo.jpg');
      const quality = url.searchParams.get('quality') === 'fast' ? 'fast' : 'high';
      const rawSubject = url.searchParams.get('subject') || 'auto';
      const subject = ['auto', 'real', 'anime'].includes(rawSubject) ? rawSubject : 'auto';
      const prompt = String(url.searchParams.get('prompt') || '').trim().slice(0, 400);
      try {
        const job = await startJob({
          buffer: body,
          filename,
          contentType: req.headers['content-type'] || 'application/octet-stream',
          quality,
          subject,
          prompt,
          outputDir: defaultOutputDir,
          originalName: filename,
        });
        return sendJson(res, 202, { job: jobView(job) });
      } catch (error) {
        return sendJson(res, error.status || 500, { error: error.message || '创建任务失败' });
      }
    }
    const jobMatch = pathname.match(new RegExp(`^${ROUTE_PREFIX}/api/jobs/([0-9A-Za-z_-]+)(?:/(.*))?$`));
    if (jobMatch) {
      const id = jobMatch[1];
      const rest = jobMatch[2] || '';
      const job = jobs.get(id);
      const dir = job ? job.dir : resolveJobDir(defaultOutputDir, id);
      if (rest === '' && method === 'GET') {
        if (job) return sendJson(res, 200, { job: jobView(job) });
        const meta = await readMeta(dir, id);
        if (!meta) return sendJson(res, 404, { error: '找不到这个任务，可能已过期或被清理。' });
        return sendJson(res, 200, {
          job: {
            id,
            status: 'done',
            stage: 'done',
            progress: 1,
            message: '两层图片已生成',
            createdAt: meta.createdAt || null,
            updatedAt: meta.createdAt || null,
            quality: meta.quality || 'high',
            subject: meta.subjectRequested || meta.subject || 'auto',
            prompt: meta.backgroundPromptUser || '',
            originalName: meta.originalName || '',
            width: meta.width,
            height: meta.height,
            error: null,
            result: resultFromMeta(meta, dir, id),
          },
        });
      }
      if (rest === '' && method === 'DELETE') {
        try {
          await deleteJob(id);
          return sendJson(res, 200, { deleted: true, id });
        } catch (error) {
          return sendJson(res, error.status || 500, { error: error.message || '删除失败', code: error.code || 'delete-failed' });
        }
      }
      if (rest === 'cancel' && method === 'POST') {
        const cancelled = cancelJob(id);
        if (!cancelled) return sendJson(res, 409, { error: '任务不在运行中，无法取消。' });
        return sendJson(res, 200, { cancelled: true, job: job ? jobView(job) : null });
      }
      if (rest.startsWith('asset/') && method === 'GET') {
        const name = rest.slice('asset/'.length);
        if (!ASSET_NAMES.has(name)) return sendJson(res, 404, { error: '不允许访问该文件' });
        return pipeFile(res, path.join(dir, name), { inline: true });
      }
      if (rest.startsWith('download/') && method === 'GET') {
        const kind = rest.slice('download/'.length);
        const map = {
          foreground: { file: 'foreground.png', name: '景深壁纸_人物层.png', ascii: 'depth-wallpaper-person.png' },
          background: { file: 'background.png', name: '景深壁纸_场景层.png', ascii: 'depth-wallpaper-scene.png' },
          zip: { file: 'layers.zip', name: '景深壁纸_两层图片.zip', ascii: 'depth-wallpaper-layers.zip' },
        };
        const pick = map[kind];
        if (!pick) return sendJson(res, 404, { error: '未知下载类型' });
        return pipeFile(res, path.join(dir, pick.file), { downloadName: pick.name, asciiName: pick.ascii });
      }
    }
    return sendJson(res, 404, { error: '未找到接口' });
  }

  // ---------------------------------------------------------------------------
  // 注册：Web API、Agent 工具
  // ---------------------------------------------------------------------------
  ctx.effect(() => {
    const routeDispose = ctx.webServer.register({
      kind: 'prefix',
      path: ROUTE_PREFIX,
      auth: 'required',
      handler: async (req, res, peer) => {
        try {
          const principal = peer?.principal;
          if (principal && principal.kind && principal.kind !== 'owner') {
            return sendJson(res, 403, { error: '仅允许本机会话访问' });
          }
          const url = new URL(req.url || '/', 'http://localhost');
          await handleApi(req, res, url);
        } catch (error) {
          if (!res.headersSent) {
            sendJson(res, error.status || 500, { error: error.message || '服务器内部错误' });
          } else {
            try {
              res.end();
            } catch {}
          }
        }
      },
    });
    disposers.push(routeDispose);

    const tool = {
      name: 'depth_wallpaper',
      description:
        '景深壁纸 2.5.0：把真人照片或二次元插画拆成用于小米景深壁纸的两张同尺寸图片——人物层（RGBA PNG，只有人物、背景透明）和场景层（RGB PNG，原人物区域由生成式 AI 重建的完整背景）。在本机离线运行 BiRefNet / isnet-anime 抠图；二次元高清档会自动做局部二次抠图与等比构图复核；2.5.0 不新增功能，专注降低运行内存与磁盘占用：BiRefNet 的 ONNX Runtime 会话改用低内存规划，torch/CUDA 延迟加载，Real-ESRGAN 的 CUDA 分配策略收紧；实测样图输出与 2.4.2 逐字节一致。2.4.2 的发丝居中放大裁框、同色衣摆 / 拖尾延展、下摆流苏 / 珠串 / 细长挂饰回收与 2.4.1 的保守浅色服饰 / 饰品补全全部保留（只在候选区域整块以浅色低饱和为主时才纳入白色衣带、纱摆、花饰等，避免把沙发靠垫、枝干等背景误带入人物层）。背景以干净、不含人影的周围画面为引导，由 SDXL Inpainting 在约 3MP（高清）或 2.5MP（快速）直接生成高分辨率场景，再用 Real-ESRGAN ×2 提升到原生级细节，并用调和插值校正整块色调、连续羽化合成；未填写背景描述时用本地场景识别（樱花、窗、沙发等）约束背景补全，使其更符合原图逻辑。人物层是真正的 RGBA PNG（透明区 alpha=0，单文件与 ZIP 内两份都会校验），界面用棋盘格预览并显示透明占比；请以「下载人物层 PNG」保存原始文件，若手机上看到白底，请用文件管理选择原始 PNG，不要用预览截图或经相册/微信图片压缩。界面「最近生成」支持按时间（最新 / 最早在前）排序、加载更多与逐条删除；删除会一并移除磁盘上的该次任务目录，运行中的任务不可删除。可自动判断真人 / 二次元，也可用 subject 指定；可选 prompt 描述背景内容。当用户要制作景深壁纸、把人物抠出来并补全/复现背景、或生成前景/背景两层图时使用。high 档约 5–8 分钟（二次元触发自动精修时约 10–12 分钟），fast 档约 2.5–4 分钟。生成时 CPU 仍会明显占用，GPU 利用率偏低属正常，大图显存可能接近 8 GB；2.5.0 实测高清二次元 worker 峰值工作集约 8.72 GB（2.4.2 约 11.79 GB）、峰值提交约 15.22 GB（2.4.2 约 42.01 GB），完整运行时磁盘约 9.1 GB；历史输出不会自动清理，可在「最近生成」中逐条删除。',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: ['image'],
        properties: {
          image: {
            type: 'string',
            description: '含人物照片的路径。推荐传绝对路径；也接受相对于当前工作目录的路径。支持 JPG、PNG、WebP、BMP。',
          },
          quality: {
            type: 'string',
            enum: ['high', 'fast'],
            description: 'high（默认）：高清抠图 + SDXL 3MP/28 步重建 + Real-ESRGAN ×2，约 5–8 分钟（二次元触发自动精修时约 10–12 分钟）；fast：SDXL 2.5MP/16 步重建 + Real-ESRGAN ×2，约 2.5–4 分钟。',
          },
          subject: {
            type: 'string',
            enum: ['auto', 'real', 'anime'],
            description: '人物类型：auto（默认，自动判断真人 / 二次元）；real（真人照片）；anime（二次元插画）。自动判断不准时请手动指定 anime。',
          },
          prompt: {
            type: 'string',
            description: '可选：背景描述，例如「海边、蓝天、白色浪花」或英文 “sunny beach, turquoise ocean waves, blue sky”。留空则由模型依据周围可见背景自动延展。最多 400 字符。',
          },
          output_dir: {
            type: 'string',
            description: '可选：输出根目录。省略时使用插件配置，默认是当前工作目录下的「景深壁纸输出」。',
          },
        },
      },
      output: {
        schema: {
          type: 'object',
          additionalProperties: true,
          required: ['id', 'width', 'height', 'foreground', 'background', 'zip', 'directory'],
          properties: {
            id: { type: 'string' },
            width: { type: 'integer' },
            height: { type: 'integer' },
            quality: { type: 'string' },
            version: { type: 'string' },
            subject: { type: 'string' },
            backgroundEngine: { type: 'string' },
            backgroundModel: { type: 'string' },
            backgroundPrompt: { type: 'string' },
            upscaler: { type: 'string' },
            lamaMs: { type: 'number' },
            sdxlGenMs: { type: 'number' },
            foreground: { type: 'string' },
            background: { type: 'string' },
            zip: { type: 'string' },
            directory: { type: 'string' },
            matteModel: { type: 'string' },
            matteMs: { type: 'number' },
            inpaintMs: { type: 'number' },
            totalMs: { type: 'number' },
            warnings: { type: 'array', items: { type: 'string' } },
          },
        },
        render(_args, value) {
          const lines = [
            `已生成景深壁纸两层图（${value.width}×${value.height}，${QUALITY_LABEL[value.quality] || value.quality || '高清'}档）。`,
            `人物类型：${value.subject === 'anime' ? '二次元插画' : '真人照片'}${value.subjectInfo?.source === 'classifier' ? '（自动识别）' : ''}；背景引擎：${value.backgroundEngine === 'generative' ? `${value.inpaintModel || 'SDXL Inpainting'} + ${value.upscaler || 'Real-ESRGAN ×2'}` : 'LaMa 兼容模式'}。`,
            `人物层（透明背景，RGBA PNG）：${value.foreground}`,
            `场景层（完整背景，RGB PNG）：${value.background}`,
            `两层压缩包（含使用说明）：${value.zip}`,
            `总用时：${formatDuration(value.totalMs)}`,
          ];
          if (Array.isArray(value.warnings) && value.warnings.length) {
            lines.push('注意：' + value.warnings.join(' '));
          }
          lines.push('两张 PNG 必须保持原始分辨率一起使用，不要单独缩放或裁剪。');
          return [{ type: 'text', text: lines.join('\n') }];
        },
      },
      timeoutMs: 1_200_000,
      isConcurrencySafe: () => false,
      async execute(args, exec) {
        const a = args && typeof args === 'object' ? args : {};
        if (typeof a.image !== 'string' || !a.image.trim()) throw new Error('缺少 image 参数：请提供含人物照片的路径。');
        let sessionRoot = defaultOutputDir;
        if (exec?.agent) {
          try {
            const ensured = await workingDirectory?.ensure?.(exec.agent, exec.signal);
            if (typeof ensured === 'string' && ensured) sessionRoot = ensured;
          } catch {}
        }
        const imageArg = a.image.trim().replace(/^["']|["']$/g, '');
        let imagePath = path.isAbsolute(imageArg) ? imageArg : path.resolve(sessionRoot, imageArg);
        let stat;
        try {
          stat = await fsp.stat(imagePath);
        } catch {
          throw new Error(`找不到图片：${imagePath}`);
        }
        if (!stat.isFile()) throw new Error(`image 参数不是文件：${imagePath}`);
        if (stat.size > uploadLimit) throw new Error(`图片文件太大（${Math.round(stat.size / 1024 / 1024)} MB），最大允许 ${config.maxUploadMb} MB。`);
        const quality = a.quality === 'fast' ? 'fast' : 'high';
        const subject = ['auto', 'real', 'anime'].includes(a.subject) ? a.subject : 'auto';
        const prompt = typeof a.prompt === 'string' ? a.prompt.trim().slice(0, 400) : '';
        let outputDir = config.outputDir ? defaultOutputDir : path.join(sessionRoot, '景深壁纸输出');
        if (typeof a.output_dir === 'string' && a.output_dir.trim()) {
          outputDir = path.resolve(sessionRoot, a.output_dir.trim());
        }
        let job;
        try {
          job = await startJob({
            inputPath: imagePath,
            filename: path.basename(imagePath),
            contentType: '',
            quality,
            subject,
            prompt,
            outputDir,
            originalName: path.basename(imagePath),
          });
        } catch (error) {
          throw new Error(error.message || '无法创建景深壁纸任务');
        }
        const onAbort = () => cancelJob(job.id);
        if (exec?.signal?.aborted) cancelJob(job.id);
        else exec?.signal?.addEventListener('abort', onAbort, { once: true });
        try {
          await job._donePromise;
        } finally {
          exec?.signal?.removeEventListener('abort', onAbort);
        }
        if (job.status === 'cancelled' || exec?.signal?.aborted) throw new Error('景深壁纸任务已取消。');
        if (job.status !== 'done' || !job.result) throw new Error(job.error || job._pythonError || '景深壁纸处理失败。');
        return job.result;
      },
    };
    const toolDispose = ctx.tools.register(tool);
    disposers.push(toolDispose);

    return () => {
      disposed = true;
      for (const dispose of disposers.splice(0)) {
        try {
          dispose();
        } catch {}
      }
      for (const job of jobs.values()) {
        if (!job._settled) cancelJob(job.id);
      }
      jobs.clear();
    };
  });

  // 把服务暴露在 ctx 上，便于测试或其它插件复用（同一套操作）。
  ctx.effect(() => {
    const service = {
      defaultOutputDir,
      listJobs,
      queryJobs,
      startJob,
      cancelJob,
      deleteJob,
      getJob: (id) => {
        const job = jobs.get(id);
        return job ? jobView(job) : null;
      },
    };
    return ctx.provide('depthWallpaper', service);
  });
}

// 供测试脚本或调用方直接复用的纯辅助函数
export { formatDuration };

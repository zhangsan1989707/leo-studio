#!/usr/bin/env node
/**
 * Single-process cached-bundle + persistent-browser Remotion renderer.
 *
 * - Reuses a SHA-256-keyed webpack bundle in `.cache/remotion-bundle/`
 * - Reuses ONE persistent Chrome instance via `openBrowser()` across cover + video
 *   and across ALL jobs in `--batch <manifest.json>` (5-8x faster batch throughput).
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const CACHE_DIR = path.resolve('.cache/remotion-bundle');
const HASH_FILENAME = '.bundle_hash';
const BUNDLE_CACHE_VERSION = 'v2';

function printUsage() {
  console.log(`Usage:
  Single job:
    node scripts/render_fast.mjs --props <path> [--cover-out <path>] [--video-out <path>] [options]
  Batch mode (single bundle + persistent Chrome browser):
    node scripts/render_fast.mjs --batch <manifest.json> [options]

Options:
  --props <path>         JSON file with { episode: ... }
  --batch <path>         JSON array of jobs: [{ props, coverComp, videoComp, coverOut, videoOut, coverOnly }]
  --cover-comp <id>      Cover Still composition ID (default: KepuCover)
  --video-comp <id>      Video composition ID (default: KepuVideo)
  --cover-out <path>     Output path for cover JPEG (q95)
  --video-out <path>     Output path for video MP4
  --cover-only           Skip video render even if --video-out is provided
  --png                  Use PNG frame capture instead of JPEG q90
  --crf <num>            H.264 CRF quality (default: 18)
  --concurrency <num>    Browser render concurrency (default: ${defaultConcurrency()})
  --no-cache             Force fresh webpack bundle
  -h, --help             Show this help message`);
}

function defaultConcurrency() {
  return Math.max(4, Math.min(8, os.cpus().length - 2));
}

function parseArgs(argv) {
  const opts = {
    props: null,
    batch: null,
    coverComp: 'KepuCover',
    videoComp: 'KepuVideo',
    coverOut: null,
    videoOut: null,
    coverOnly: false,
    png: false,
    crf: 18,
    concurrency: defaultConcurrency(),
    noCache: false,
    help: false,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    const nextValue = () => {
      if (i + 1 >= argv.length) {
        throw new Error(`Missing value for ${arg}`);
      }
      i += 1;
      return argv[i];
    };

    switch (arg) {
      case '--props':
        opts.props = nextValue();
        break;
      case '--batch':
        opts.batch = nextValue();
        break;
      case '--cover-comp':
        opts.coverComp = nextValue();
        break;
      case '--video-comp':
        opts.videoComp = nextValue();
        break;
      case '--cover-out':
        opts.coverOut = nextValue();
        break;
      case '--video-out':
        opts.videoOut = nextValue();
        break;
      case '--cover-only':
        opts.coverOnly = true;
        break;
      case '--png':
        opts.png = true;
        break;
      case '--crf': {
        const val = Number(nextValue());
        if (!Number.isFinite(val) || val < 0 || val > 51) {
          throw new Error(`Invalid --crf value: ${val}`);
        }
        opts.crf = val;
        break;
      }
      case '--concurrency': {
        const val = Number.parseInt(nextValue(), 10);
        if (!Number.isFinite(val) || val < 1) {
          throw new Error(`Invalid --concurrency value: ${val}`);
        }
        opts.concurrency = val;
        break;
      }
      case '--no-cache':
        opts.noCache = true;
        break;
      case '-h':
      case '--help':
        opts.help = true;
        break;
      default:
        throw new Error(`Unknown flag: ${arg}`);
    }
  }

  return opts;
}

function collectFilesRecursively(dirPath, rootDir, outList) {
  if (!fs.existsSync(dirPath)) return;
  const entries = fs.readdirSync(dirPath, { withFileTypes: true });
  entries.sort((a, b) => a.name.localeCompare(b.name));
  for (const entry of entries) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      collectFilesRecursively(fullPath, rootDir, outList);
    } else if (entry.isFile()) {
      const stat = fs.statSync(fullPath);
      const relPath = path.relative(rootDir, fullPath).split(path.sep).join('/');
      outList.push(`${relPath}|${stat.size}|${stat.mtimeMs}`);
    }
  }
}

function computeBundleHash() {
  const rootDir = process.cwd();
  const records = [`schema:${BUNDLE_CACHE_VERSION}`];
  collectFilesRecursively(path.join(rootDir, 'src'), rootDir, records);
  for (const cfgFile of ['remotion.config.ts', 'package.json', 'tsconfig.json']) {
    const fullPath = path.join(rootDir, cfgFile);
    if (fs.existsSync(fullPath)) {
      const stat = fs.statSync(fullPath);
      records.push(`${cfgFile}|${stat.size}|${stat.mtimeMs}`);
    }
  }
  return crypto.createHash('sha256').update(records.join('\n')).digest('hex');
}

function ensureLivePublicAssets(cacheDir) {
  const publicSrc = path.resolve('public');
  if (!fs.existsSync(publicSrc)) return;
  const publicDst = path.join(cacheDir, 'public');
  const realPublicSrc = fs.realpathSync(publicSrc);

  try {
    const lst = fs.lstatSync(publicDst);
    if (lst.isSymbolicLink() && fs.realpathSync(publicDst) === realPublicSrc) {
      return;
    }
  } catch {
    // Missing or dangling symlink
  }

  try {
    fs.rmSync(publicDst, { recursive: true, force: true });
    fs.symlinkSync(publicSrc, publicDst, 'dir');
  } catch {
    fs.mkdirSync(publicDst, { recursive: true });
    for (const subdir of ['episodes', 'brand', 'bgm', 'sfx']) {
      const srcSub = path.join(publicSrc, subdir);
      const dstSub = path.join(publicDst, subdir);
      if (!fs.existsSync(srcSub)) continue;
      fs.rmSync(dstSub, { recursive: true, force: true });
      fs.symlinkSync(srcSub, dstSub, 'dir');
    }
  }
}

async function getOrBuildBundle(noCache) {
  const t0 = performance.now();
  const currentHash = computeBundleHash();
  const hashFile = path.join(CACHE_DIR, HASH_FILENAME);
  const indexHtml = path.join(CACHE_DIR, 'index.html');

  if (!noCache && fs.existsSync(hashFile) && fs.existsSync(indexHtml)) {
    const cachedHash = fs.readFileSync(hashFile, 'utf8').trim();
    if (cachedHash === currentHash) {
      ensureLivePublicAssets(CACHE_DIR);
      const elapsed = ((performance.now() - t0) / 1000).toFixed(2);
      console.log(`[bundle] Cache hit (${elapsed}s): ${path.relative(process.cwd(), CACHE_DIR)}`);
      return CACHE_DIR;
    }
  }

  console.log(`[bundle] Building bundle (${noCache ? '--no-cache' : 'cache miss'})...`);
  fs.rmSync(CACHE_DIR, { recursive: true, force: true });
  fs.mkdirSync(CACHE_DIR, { recursive: true });

  let lastReportedPct = -25;
  await bundle({
    entryPoint: path.resolve('src/index.ts'),
    outDir: CACHE_DIR,
    publicDir: path.resolve('public'),
    symlinkPublicDir: process.platform !== 'win32',
    enableCaching: true,
    onProgress: (progress) => {
      const pct = Math.floor(progress);
      if (pct >= lastReportedPct + 25 || pct === 100) {
        lastReportedPct = pct;
        console.log(`[bundle] ${pct}%`);
      }
    },
  });

  ensureLivePublicAssets(CACHE_DIR);
  fs.writeFileSync(hashFile, `${currentHash}\n`, 'utf8');
  const elapsed = ((performance.now() - t0) / 1000).toFixed(2);
  console.log(`[bundle] Built in ${elapsed}s -> ${path.relative(process.cwd(), CACHE_DIR)}`);
  return CACHE_DIR;
}

function detectBrowserExecutable() {
  return process.env.REMOTION_BROWSER_EXECUTABLE || null;
}

function detectChromeMode(browserExecutable) {
  return browserExecutable ? 'chrome-for-testing' : 'headless-shell';
}

async function renderOneJob(job, ctx) {
  const { serveUrl, puppeteerInstance, browserExecutable, chromeMode, png, concurrency } = ctx;
  const propsPath = path.resolve(job.props);
  if (!fs.existsSync(propsPath)) {
    throw new Error(`Props file not found: ${propsPath}`);
  }
  const inputProps = JSON.parse(fs.readFileSync(propsPath, 'utf8'));
  const coverCompId = job.coverComp || 'KepuCover';
  const videoCompId = job.videoComp || 'KepuVideo';
  const wantCover = Boolean(job.coverOut);
  const wantVideo = Boolean(job.videoOut) && !job.coverOnly;

  if (wantCover) {
    const coverStart = performance.now();
    const coverOutPath = path.resolve(job.coverOut);
    fs.mkdirSync(path.dirname(coverOutPath), { recursive: true });

    const coverComp = await selectComposition({
      serveUrl,
      id: coverCompId,
      inputProps,
      puppeteerInstance,
      browserExecutable,
      chromeMode,
      timeoutInMilliseconds: 120000,
    });

    await renderStill({
      composition: coverComp,
      serveUrl,
      output: coverOutPath,
      inputProps,
      imageFormat: 'jpeg',
      jpegQuality: 95,
      overwrite: true,
      puppeteerInstance,
      browserExecutable,
      chromeMode,
      timeoutInMilliseconds: 120000,
    });

    const coverElapsed = ((performance.now() - coverStart) / 1000).toFixed(2);
    console.log(`[cover] Rendered ${coverCompId} in ${coverElapsed}s -> ${coverOutPath}`);
  }

  if (wantVideo) {
    const videoStart = performance.now();
    const videoOutPath = path.resolve(job.videoOut);
    fs.mkdirSync(path.dirname(videoOutPath), { recursive: true });

    const videoComp = await selectComposition({
      serveUrl,
      id: videoCompId,
      inputProps,
      puppeteerInstance,
      browserExecutable,
      chromeMode,
      timeoutInMilliseconds: 120000,
    });

    console.log(
      `[video] Rendering ${videoCompId} (${videoComp.width}x${videoComp.height}, ${videoComp.durationInFrames}f @ ${videoComp.fps}fps, mode=${chromeMode}, format=${png ? 'png' : 'jpeg q90'}, concurrency=${concurrency})`
    );

    let lastPct = -20;
    await renderMedia({
      composition: videoComp,
      serveUrl,
      codec: 'h264',
      outputLocation: videoOutPath,
      inputProps,
      imageFormat: png ? 'png' : 'jpeg',
      ...(png ? {} : { jpegQuality: 90 }),
      videoBitrate: '4.8M',
      pixelFormat: 'yuv420p',
      colorSpace: 'bt709',
      concurrency,
      hardwareAcceleration: 'if-possible',
      overwrite: true,
      timeoutInMilliseconds: 120000,
      puppeteerInstance,
      browserExecutable,
      chromeMode,
      onProgress: ({ progress, renderedFrames, encodedFrames, stitchStage }) => {
        const pct = Math.floor(progress * 100);
        if (pct >= lastPct + 20 || pct === 100) {
          lastPct = pct;
          console.log(
            `[video] ${pct}% (rendered=${renderedFrames}/${videoComp.durationInFrames}, encoded=${encodedFrames}, stage=${stitchStage})`
          );
        }
      },
    });

    const videoElapsed = ((performance.now() - videoStart) / 1000).toFixed(2);
    console.log(`[video] Rendered in ${videoElapsed}s -> ${videoOutPath}`);
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    printUsage();
    process.exit(0);
  }

  let jobs = [];
  if (opts.batch) {
    const batchPath = path.resolve(opts.batch);
    if (!fs.existsSync(batchPath)) {
      throw new Error(`Batch manifest not found: ${batchPath}`);
    }
    const parsed = JSON.parse(fs.readFileSync(batchPath, 'utf8'));
    if (!Array.isArray(parsed) || parsed.length === 0) {
      throw new Error('Batch manifest must be a non-empty JSON array.');
    }
    jobs = parsed;
  } else {
    if (!opts.props) {
      console.error('Error: --props <path> or --batch <manifest.json> is required.');
      printUsage();
      process.exit(1);
    }
    const wantCover = Boolean(opts.coverOut);
    const wantVideo = Boolean(opts.videoOut) && !opts.coverOnly;
    if (!wantCover && !wantVideo) {
      console.error('Error: specify --cover-out and/or --video-out (without --cover-only).');
      printUsage();
      process.exit(1);
    }
    jobs = [
      {
        props: opts.props,
        coverComp: opts.coverComp,
        videoComp: opts.videoComp,
        coverOut: opts.coverOut,
        videoOut: opts.videoOut,
        coverOnly: opts.coverOnly,
      },
    ];
  }

  const totalStart = performance.now();
  const browserExecutable = detectBrowserExecutable();
  const chromeMode = detectChromeMode(browserExecutable);
  const serveUrl = await getOrBuildBundle(opts.noCache);

  const browserStart = performance.now();
  const puppeteerInstance = await openBrowser('chrome', {
    browserExecutable,
    chromeMode,
    headless: true,
  });
  console.log(`[browser] Opened persistent Chrome (${chromeMode}) in ${((performance.now() - browserStart) / 1000).toFixed(2)}s for ${jobs.length} job(s)`);

  try {
    for (let i = 0; i < jobs.length; i += 1) {
      const job = jobs[i];
      if (jobs.length > 1) {
        console.log(`\n[batch ${i + 1}/${jobs.length}] ${job.slug || path.basename(path.dirname(job.props))}`);
      }
      await renderOneJob(job, {
        serveUrl,
        puppeteerInstance,
        browserExecutable,
        chromeMode,
        png: opts.png,
        concurrency: opts.concurrency,
      });
    }
  } finally {
    await puppeteerInstance.close({ silent: true });
  }

  const totalElapsed = ((performance.now() - totalStart) / 1000).toFixed(2);
  console.log(`[done] Completed ${jobs.length} job(s) in ${totalElapsed}s`);
}

main().catch((err) => {
  console.error('[render_fast] Fatal error:', err?.stack || err?.message || err);
  process.exit(1);
});

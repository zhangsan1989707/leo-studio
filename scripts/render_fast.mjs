#!/usr/bin/env node
/**
 * Single-process cached-bundle Remotion renderer (5-8x faster than CLI per-step invocation).
 *
 * Reuses a SHA-256-keyed webpack bundle in `.cache/remotion-bundle/` (with `public/`
 * symlinked so freshly synthesized episode audio/assets are immediately visible) and
 * renders both cover still and video MP4 in the same Node process.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const DEFAULT_CHROME_PATH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const CACHE_DIR = path.resolve('.cache/remotion-bundle');
const HASH_FILENAME = '.bundle_hash';
const BUNDLE_CACHE_VERSION = 'v1';

function printUsage() {
  console.log(`Usage: node scripts/render_fast.mjs --props <path> [options]

Options:
  --props <path>         Required JSON file with { episode: ... }
  --cover-comp <id>      Cover Still composition ID (default: KepuCover)
  --video-comp <id>      Video composition ID (default: KepuVideo)
  --cover-out <path>     Output path for cover JPEG (q95)
  --video-out <path>     Output path for video MP4
  --cover-only           Skip video render even if --video-out is provided
  --png                  Use PNG frame capture instead of JPEG q92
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
  if (!fs.existsSync(dirPath)) {
    return;
  }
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
  if (!fs.existsSync(publicSrc)) {
    return;
  }

  const publicDst = path.join(cacheDir, 'public');
  const realPublicSrc = fs.realpathSync(publicSrc);

  let needsTopSymlink = true;
  try {
    const lst = fs.lstatSync(publicDst);
    if (lst.isSymbolicLink() && fs.realpathSync(publicDst) === realPublicSrc) {
      needsTopSymlink = false;
    }
  } catch {
    // Missing or dangling symlink
  }

  if (!needsTopSymlink) {
    return;
  }

  try {
    fs.rmSync(publicDst, { recursive: true, force: true });
    fs.symlinkSync(publicSrc, publicDst, 'dir');
    return;
  } catch {
    // Fallback on filesystems where top-level directory symlink isn't used:
    // symlink key asset subdirectories individually.
    fs.mkdirSync(publicDst, { recursive: true });
    for (const subdir of ['episodes', 'brand', 'bgm', 'sfx']) {
      const srcSub = path.join(publicSrc, subdir);
      const dstSub = path.join(publicDst, subdir);
      if (!fs.existsSync(srcSub)) {
        continue;
      }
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
  if (process.env.REMOTION_BROWSER_EXECUTABLE) {
    return process.env.REMOTION_BROWSER_EXECUTABLE;
  }
  return null;
}

function detectChromeMode(browserExecutable) {
  return browserExecutable ? 'chrome-for-testing' : 'headless-shell';
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    printUsage();
    process.exit(0);
  }

  if (!opts.props) {
    console.error('Error: --props <path> is required.');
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

  const propsPath = path.resolve(opts.props);
  if (!fs.existsSync(propsPath)) {
    throw new Error(`Props file not found: ${propsPath}`);
  }
  const inputProps = JSON.parse(fs.readFileSync(propsPath, 'utf8'));

  const totalStart = performance.now();
  const browserExecutable = detectBrowserExecutable();
  const chromeMode = detectChromeMode(browserExecutable);
  const serveUrl = await getOrBuildBundle(opts.noCache);

  if (wantCover) {
    const coverStart = performance.now();
    const coverOutPath = path.resolve(opts.coverOut);
    fs.mkdirSync(path.dirname(coverOutPath), { recursive: true });

    const coverComp = await selectComposition({
      serveUrl,
      id: opts.coverComp,
      inputProps,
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
      browserExecutable,
      chromeMode,
      timeoutInMilliseconds: 120000,
    });

    const coverElapsed = ((performance.now() - coverStart) / 1000).toFixed(2);
    console.log(`[cover] Rendered ${opts.coverComp} in ${coverElapsed}s -> ${coverOutPath}`);
  }

  if (wantVideo) {
    const videoStart = performance.now();
    const videoOutPath = path.resolve(opts.videoOut);
    fs.mkdirSync(path.dirname(videoOutPath), { recursive: true });

    const videoComp = await selectComposition({
      serveUrl,
      id: opts.videoComp,
      inputProps,
      browserExecutable,
      chromeMode,
      timeoutInMilliseconds: 120000,
    });

    console.log(
      `[video] Rendering ${opts.videoComp} (${videoComp.width}x${videoComp.height}, ${videoComp.durationInFrames}f @ ${videoComp.fps}fps, mode=${chromeMode}, format=${opts.png ? 'png' : 'jpeg q90'}, concurrency=${opts.concurrency})`
    );

    let lastPct = -20;
    await renderMedia({
      composition: videoComp,
      serveUrl,
      codec: 'h264',
      outputLocation: videoOutPath,
      inputProps,
      imageFormat: opts.png ? 'png' : 'jpeg',
      ...(opts.png ? {} : { jpegQuality: 90 }),
      videoBitrate: '4.8M',
      pixelFormat: 'yuv420p',
      colorSpace: 'bt709',
      concurrency: opts.concurrency,
      hardwareAcceleration: 'if-possible',
      overwrite: true,
      timeoutInMilliseconds: 120000,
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

  const totalElapsed = ((performance.now() - totalStart) / 1000).toFixed(2);
  console.log(`[done] Total elapsed: ${totalElapsed}s`);
}

main().catch((err) => {
  console.error('[render_fast] Fatal error:', err?.stack || err?.message || err);
  process.exit(1);
});

#!/usr/bin/env node
/**
 * 一键构建并启动 AI风向标 · 创作工作台
 * - esbuild 极速打包 + ESM 代码分割（React.lazy 按页分包）+ 生产压缩（minify）
 * - 启动 aiohttp 异步后端服务（默认 http://127.0.0.1:4180）
 */

import fs from 'node:fs';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import * as esbuild from 'esbuild';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_DIR = path.join(__dirname, 'web');
const DIST_DIR = path.join(__dirname, 'dist');
const SERVER_PY = path.join(__dirname, 'server.py');

const buildOnly = process.argv.includes('--build-only');
const watchMode = process.argv.includes('--watch');

function resolveBuildMeta() {
  let version = '2.5.0';
  try {
    const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'package.json'), 'utf8'));
    if (pkg?.version) version = String(pkg.version);
  } catch { /* ignore */ }
  let commit = 'dev';
  try {
    const res = spawnSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: path.join(__dirname, '..'), encoding: 'utf8' });
    if (res.status === 0 && res.stdout.trim()) commit = res.stdout.trim();
  } catch { /* ignore */ }
  const now = new Date();
  const builtAt = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
  return { version, commit, builtAt };
}

async function buildFrontend() {
  fs.rmSync(path.join(DIST_DIR, 'chunks'), { recursive: true, force: true });
  fs.rmSync(path.join(DIST_DIR, 'app.js.map'), { force: true });
  fs.mkdirSync(DIST_DIR, { recursive: true });

  const buildMeta = resolveBuildMeta();
  const buildId = Date.now().toString(36);
  const html = fs
    .readFileSync(path.join(WEB_DIR, 'index.html'), 'utf8')
    .replace('/styles.css"', `/styles.css?v=${buildId}"`)
    .replace('/app.js"', `/app.js?v=${buildId}"`);
  fs.writeFileSync(path.join(DIST_DIR, 'index.html'), html);

  // CSS 压缩打包
  await esbuild.build({
    entryPoints: [path.join(WEB_DIR, 'src', 'styles.css')],
    outfile: path.join(DIST_DIR, 'styles.css'),
    bundle: false,
    minify: !watchMode,
  });

  // JS/TSX 生产压缩 + ESM 路由级代码分割
  const buildOptions = {
    entryPoints: { app: path.join(WEB_DIR, 'src', 'main.tsx') },
    bundle: true,
    splitting: true,
    format: 'esm',
    target: ['es2020'],
    outdir: DIST_DIR,
    entryNames: '[name]',
    chunkNames: 'chunks/[name]-[hash]',
    minify: !watchMode,
    sourcemap: watchMode,
    define: {
      'process.env.NODE_ENV': watchMode ? '"development"' : '"production"',
      __WORKBENCH_VERSION__: JSON.stringify(buildMeta.version),
      __WORKBENCH_COMMIT__: JSON.stringify(buildMeta.commit),
      __WORKBENCH_BUILT_AT__: JSON.stringify(buildMeta.builtAt),
    },
  };

  if (watchMode) {
    const ctx = await esbuild.context(buildOptions);
    await ctx.watch();
    console.log(`👀 工作台前端热构建监听已开启 (v${buildMeta.version} · ${buildMeta.commit})`);
  } else {
    await esbuild.build(buildOptions);
    const appKb = (fs.statSync(path.join(DIST_DIR, 'app.js')).size / 1024).toFixed(1);
    const cssKb = (fs.statSync(path.join(DIST_DIR, 'styles.css')).size / 1024).toFixed(1);
    console.log(`✅ 工作台前端打包完成 v${buildMeta.version} (${buildMeta.commit}) -> workbench/dist/ (app.js ${appKb}KB, styles.css ${cssKb}KB)`);
  }
}

await buildFrontend();

function resolvePython() {
  const candidates = [
    process.env.WORKBENCH_PYTHON,
    '/opt/homebrew/bin/python3.13',
    'python3.13',
    'python3',
    'python3.12',
    'python3.11',
  ].filter(Boolean);

  for (const bin of candidates) {
    const res = spawnSync(bin, ['-c', 'import aiohttp'], { stdio: 'ignore' });
    if (res.status === 0) return bin;
  }
  return 'python3';
}

if (!buildOnly) {
  const pythonBin = resolvePython();
  const py = spawn(pythonBin, [SERVER_PY], { stdio: 'inherit', env: process.env });
  const cleanup = () => {
    if (!py.killed) py.kill('SIGTERM');
    process.exit(0);
  };
  process.on('SIGINT', cleanup);
  process.on('SIGTERM', cleanup);
  py.on('exit', (code) => process.exit(code ?? 0));
}

#!/usr/bin/env node
/**
 * 一键构建并启动 AI风向标 · 创作工作台
 * - 使用项目已内置的 esbuild 极速打包 React/TS 前端（~150ms，零额外 npm 依赖）
 * - 启动 Python 后端服务（默认 http://127.0.0.1:4180）
 * - 传 --build-only 仅打包前端不启动服务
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

async function buildFrontend() {
  fs.mkdirSync(DIST_DIR, { recursive: true });
  // 为静态资源追加构建版本号，避免浏览器缓存旧样式
  const buildId = Date.now().toString(36);
  const html = fs
    .readFileSync(path.join(WEB_DIR, 'index.html'), 'utf8')
    .replace('/styles.css"', `/styles.css?v=${buildId}"`)
    .replace('/app.js"', `/app.js?v=${buildId}"`);
  fs.writeFileSync(path.join(DIST_DIR, 'index.html'), html);
  fs.copyFileSync(path.join(WEB_DIR, 'src', 'styles.css'), path.join(DIST_DIR, 'styles.css'));

  const buildOptions = {
    entryPoints: [path.join(WEB_DIR, 'src', 'main.tsx')],
    bundle: true,
    format: 'esm',
    target: ['es2020'],
    outfile: path.join(DIST_DIR, 'app.js'),
    sourcemap: true,
    define: {
      'process.env.NODE_ENV': watchMode ? '"development"' : '"production"',
    },
  };

  if (watchMode) {
    const ctx = await esbuild.context(buildOptions);
    await ctx.watch();
    console.log('👀 工作台前端热构建监听已开启');
  } else {
    await esbuild.build(buildOptions);
    console.log('✅ 工作台前端打包完成 -> workbench/dist/');
  }
}

await buildFrontend();

function resolvePython() {
  const candidates = [
    process.env.WORKBENCH_PYTHON,
    'python3',
    'python3.13',
    '/opt/homebrew/bin/python3.13',
    'python3.12',
    'python3.11',
  ].filter(Boolean);

  for (const bin of candidates) {
    const res = spawnSync(bin, ['-c', 'import edge_tts'], { stdio: 'ignore' });
    if (res.status === 0) return bin;
  }
  return 'python3';
}

if (!buildOnly) {
  const pythonBin = resolvePython();
  const py = spawn(pythonBin, [SERVER_PY], {
    stdio: 'inherit',
    env: process.env,
  });

  const cleanup = () => {
    if (!py.killed) py.kill('SIGTERM');
    process.exit(0);
  };
  process.on('SIGINT', cleanup);
  process.on('SIGTERM', cleanup);
  py.on('exit', (code) => process.exit(code ?? 0));
}

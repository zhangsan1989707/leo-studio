#!/usr/bin/env node
/**
 * 轻量级抖音 a_bogus 签名执行器（直接复用本机 Node.js，无需安装 Python exejs 依赖）
 * 用法：node signer.mjs <method: sign_datail|sign_reply> <query> <userAgent>
 */
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const [, , method = 'sign_datail', query = '', userAgent = ''] = process.argv;

const jsPath = path.join(__dirname, 'douyin.js');
const code = fs.readFileSync(jsPath, 'utf8');

const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  Math,
  Date,
  String,
  Number,
  Boolean,
  Array,
  Object,
  RegExp,
  JSON,
  Error,
  TypeError,
  Uint8Array,
  Int8Array,
  Uint16Array,
  Int16Array,
  Uint32Array,
  Int32Array,
  ArrayBuffer,
  DataView,
  parseInt,
  parseFloat,
  isNaN,
  isFinite,
  encodeURIComponent,
  decodeURIComponent,
  escape,
  unescape,
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;

const ctx = vm.createContext(sandbox);
vm.runInContext(code, ctx);

const fn = ctx[method];
if (typeof fn !== 'function') {
  console.error(`Sign function not found: ${method}`);
  process.exit(2);
}

const result = fn(query, userAgent);
process.stdout.write(String(result ?? ''));

# ChatGPT + Codex 统一额度省 Token 一键配置包

> 适用对象：ChatGPT Plus / Pro / Business 用户、Codex 与 OpenCode 开发者

## 一、项目根目录 `AGENTS.md` 瘦身模板

```markdown
# AGENTS.md (Token 瘦身版)
- 只扫描 `src/` 与 `tests/`，严禁读取 `dist/`、`build/`、`coverage/`、`*.lock`。
- 修改代码前先给 3 行以内修改计划，确认后再改文件。
- 每次只改当前任务必需的文件，不顺手格式化无关代码。
- 回答保持精简，直接给差异与验证命令，不复述原文件内容。
```

## 二、Ollama 64K 上下文启动与验证命令

```bash
export OLLAMA_CONTEXT_LENGTH=65536
ollama serve
# 另开终端验证 CONTEXT 列是否为 65536
ollama ps
```

## 三、OpenCode 接入本地 Ollama 配置（`~/.config/opencode/opencode.json`）

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "ollama": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Ollama",
      "options": {
        "baseURL": "http://localhost:11434/v1"
      },
      "models": {
        "qwen3.5": {
          "name": "qwen3.5"
        }
      }
    }
  }
}
```

## 四、三层任务分流速查表

| 任务类型 | 入口 | 是否扣共享额度 |
| --- | --- | --- |
| 语法/翻译/短问答 | ChatGPT Instant | 否（官方豁免） |
| 单测/注释/基础重构 | 本地 OpenCode + Ollama 64K | 否（本地免费） |
| 复杂架构/疑难调试 | Codex / 旗舰推理 | 是（核心刀刃） |

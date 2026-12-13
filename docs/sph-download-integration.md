# 工作台集成：微信视频号分享链接下载

## 原理（已验证的开源路径）
sph 分享链接 → 腾讯元宝网页端解析接口（带本人元宝登录态）→ 临时播放凭据 → 视频号 feed 接口 → finder.video.qq.com 明文 mp4 直连下载。不需要抓包、不装根证书、不改系统代理。

## 候选工具
1. ythx-101/sph-download（首选）：纯 Python 标准库 + ffmpeg，下载 mp4 同时存文案/作者/互动数/封面，可选文字稿；MIT。https://github.com/ythx-101/sph-download
2. wx-downloader（PyPI）：uv tool install，扫码登录元宝，批量下载去重。https://pypi.org/project/wx-downloader/
3. Bearshineliu/wechat-channels-downloader：Playwright 匿名 cookie，免登录但依赖浏览器自动化。

## 集成方案（kepu-video workbench）
- 后端新增 routes/sph.py：POST /api/sph/download {url} → 子进程调用 sph 脚本 → 落盘 out/_refs/<短码>/{video.mp4, meta.json, cover.jpg}，任务走现有 tasks 队列，完成后前端可预览/抽帧/一键建复刻分析目录 docs/replication-<slug>/
- 前端：工作台加「视频号下载」入口，粘贴 sph 链接或整段分享文字，显示进度与结果卡片（作者/文案/互动数/封面）
- 登录态：首次由 hang 本人扫码登录元宝一次，cookie 存 ~/.config/sph-download/（0600），失效时接口返回明确提示重新登录，不静默失败
- 边界：仅下载本人作品/已获授权/竞品结构分析用途；清晰度由平台决定（常见上限720p）；付费/私密/已删除无法解析；接口非官方，可能随平台变更失效，脚本独立目录便于替换

## 验收
- 用 https://weixin.qq.com/sph/AUmVqQvLe0 实测：下载 mp4 与 hang 手动下载版时长一致（55.2s），meta 含作者 Suoul 与互动数

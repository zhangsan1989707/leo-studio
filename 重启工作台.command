#!/usr/bin/env bash
# 双击即可重启「AI风向标 · 创作工作台」并在浏览器打开
# 提示：服务已在后台独立运行，重启完成后可直接关闭本终端窗口

set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT" || exit 1

bash "$ROOT/scripts/restart_workbench.sh" --force --open
STATUS=$?

echo ""
if [[ "$STATUS" == "0" ]]; then
  echo "✅ 重启完成！工作台已在后台持续运行，可以直接关闭此窗口。"
else
  echo "❌ 重启遇到问题（退出码 $STATUS），请检查上方报错信息。"
fi
read -r -p "按回车键关闭窗口..." _

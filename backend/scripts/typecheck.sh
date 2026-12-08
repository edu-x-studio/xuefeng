#!/usr/bin/env bash
# mypy 严格检查：检查所有源码中「不在 mypy-baseline.txt 里」的文件。
#
# 背景：工程化改造前存量代码有约 150 处类型债。本脚本的严格度配置是最终的
# （见 pyproject.toml [tool.mypy]），不做宽松过渡；但纳管范围按批次渐进：
#   - mypy-baseline.txt 列出「类型尚未达标」的文件（一次性基线）
#   - 每批改造过的文件从基线移除，立即纳入严格检查
#   - G7 完成后清空基线 = 全量严格（一步到位的终点）
# 这样既保证「每批提交都是 green」，又保证「最终状态 full strict」。
set -euo pipefail
cd "$(dirname "$0")/.."

MYPY="${MYPY:-mypy}"
BASELINE="mypy-baseline.txt"

# 收集所有待检查源码（main.py + routers/db/services/schemas，排除 tests/scripts/rank_sync）
# 注意：不用 mapfile——macOS 自带 bash 3.2 没有该内建，本地 `make check` 会直接报错。
targets=()
while IFS= read -r f; do
  [[ -z "$f" ]] && continue
  if ! grep -qxF "$f" "$BASELINE" 2>/dev/null; then
    targets+=("$f")
  fi
done <<EOF
$(find main.py routers db services schemas -name '*.py' -type f | sort)
EOF

if [[ ${#targets[@]} -eq 0 ]]; then
  echo "typecheck: 无纳管文件（基线覆盖全部）"
  exit 0
fi

echo "typecheck: 检查 ${#targets[@]} 个文件（基线豁免 $(wc -l < "$BASELINE") 个）"
"$MYPY" --follow-imports=silent "${targets[@]}"

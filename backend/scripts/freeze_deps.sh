#!/usr/bin/env bash
# 生成 requirements.lock（G10）。
#
# 为什么需要：requirements.txt 只声明区间（>=x,<y），CI/镜像每次装到的具体版本都可能不同，
# 同一次提交昨天绿今天红。锁文件固定到「实测通过」的一组精确版本，Docker 与 CI 都装它。
#
# 用法：scripts/freeze_deps.sh          # 用 python3.12 生成
#       PYTHON=python3.12 scripts/freeze_deps.sh
# 依赖变更后必须重新生成并一起提交，否则 tests/test_release_consistency.py 会红。
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3.12}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

"$PY" -m venv "$TMP/venv"
"$TMP/venv/bin/pip" install -q --upgrade pip
# 只装运行时清单：锁文件必须反映「生产镜像里真实存在的包」，不含检查工具。
"$TMP/venv/bin/pip" install -q -r requirements.txt
"$TMP/venv/bin/pip" freeze | grep -v '^pip==' | sort > requirements.lock

echo "wrote requirements.lock: $(wc -l < requirements.lock | tr -d ' ') pins"

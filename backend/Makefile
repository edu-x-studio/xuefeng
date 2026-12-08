# 懂分帝后端 · 统一命令入口
# 所有检查本地与 CI 同口径（见 ../.github/workflows/ci.yml）

# 默认用当前环境的解释器/工具；可用 `make check PYTHON=/path/to/python` 覆盖
PYTHON ?= python3
RUFF   ?= ruff
MYPY   ?= mypy
PYTEST ?= $(PYTHON) -m pytest

.PHONY: dev test lint fmt fmt-check typecheck check clean

dev:
	uvicorn main:app --reload --port 8000

test:
	$(PYTEST) -q

test-parallel:
	$(PYTEST) -q -n auto

# 覆盖率：与 CI 同口径（门限 80%，实测 83%）
cov:
	$(PYTEST) -q -n auto --cov=main --cov=routers --cov=services --cov=db --cov=schemas \
		--cov-report=term-missing:skip-covered --cov-fail-under=80

lint:
	$(RUFF) check .

fmt:
	$(RUFF) format .

fmt-check:
	$(RUFF) format --check .

typecheck:
	MYPY=$(MYPY) bash scripts/typecheck.sh

check: lint fmt-check typecheck test
	@echo "✓ 全部检查通过"

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache tests/.bk_tmp
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

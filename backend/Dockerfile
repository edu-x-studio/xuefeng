# 与 .python-version / CI / pyproject / render 保持同一个小版本线（G10）。
# 之前这里是 3.13，而 CI 跑 3.11——CI 绿不代表镜像能跑。
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XUEFENG_DB_PATH=/app/data/xuefeng.db

# 依赖先于代码拷贝：改业务代码不会击穿依赖层缓存。
# 装锁文件（精确版本）而不是区间清单：镜像与 CI 用同一组实测通过的版本（G10）。
COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

COPY . .

# 非 root 运行（G10）：容器逃逸面收窄。
# docker-compose 用绑定挂载时通过 user: "${XUEFENG_UID:-1000}" 对齐宿主机 UID，
# 否则宿主机 data 目录可能对容器用户不可写（SQLite 需要写 WAL）。
RUN useradd --system --uid 10001 --create-home app \
    && mkdir -p /app/data \
    && chown -R app:app /app
USER app

EXPOSE 8000

# 存活探针走 /api/health/live（不查 DB，避免 DB 抖动触发无谓重启）；
# 就绪探针 /api/health/ready 由编排层/网关判断（含 schema 版本校验）。
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/live', timeout=3)"

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port 8000"]

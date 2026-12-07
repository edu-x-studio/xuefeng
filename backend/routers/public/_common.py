"""公开 API 路由共享定义（G5）。"""

from fastapi import APIRouter

"""懂分帝 · Python 后端。

FastAPI 应用，提供：
  - GET  /api/health            健康检查 + 数据源
  - GET  /api/content           单一数据源（版本/问卷）
  - GET  /api/majors            专业图谱（含视图/偏见校正）
  - GET  /api/resources         开源资源中心
  - GET  /api/admission/search  按位次筛 冲/稳/保 可达专业（数据侧）
  - GET  /api/universities      全国普通高等学校静态总表（2868 所：本科 1308 + 专科 1560）
  - POST /api/verify            观点×数据 交叉核验（P2 核心）
  - POST /api/verify/batch      批量交叉核验（P1→P2 打通：画布推荐方向一次算完）
  - GET  /api/equiv/years       等位分换算：某省/科类可用的年份与数据源
  - GET  /api/equiv/curve       等位分换算：某年「位次→分数」锚点曲线
  - GET  /api/equiv/convert     等位分换算：分数/位次 跨年换算（rank / percentile 两法）
  - GET  /api/verdict           结论：位次 → 一句判断 + 放弃/主攻/保底三个动作（决策入口）
  - GET  /api/recommend/schools 院校推荐：按位次给出 冲/稳/保 院校清单（A3）
  - GET  /api/major-groups/universities 院校选择器（按省/层次/985/211/关键字）
  - GET  /api/major-groups     新高考「院校专业组」推导（专业选科要求 × 院校类别专业池）
  - GET  /api/school-lines     院校投档线（逐校真实数据，D1 导入后可用）
  - GET  /api/school-lines/coverage 院校投档线覆盖概况
  - /api/admin/*                管理端：登录、看板、数据浏览、同步、导出
  - /admin                      管理端控制台（Vue3 + Element Plus）

数据默认落库到 SQLite（backend/data/xuefeng.db），由 db/seed.py 从 JSON 幂等播种。

运行：uvicorn main:app --reload --port 8000
文档：http://localhost:8000/docs
"""


from pydantic import BaseModel, Field

from services import admission as A
from services import verify as V

router = APIRouter()

# Pydantic 请求模型（从 main.py 迁入）


class VerifyRequest(BaseModel):
    province: str
    subject: str
    user_rank: int = Field(gt=0, le=A.MAX_USER_RANK, description="高考位次，必须为正整数")
    major_name: str


class VerifyBatchRequest(BaseModel):
    province: str
    subject: str
    user_rank: int = Field(gt=0, le=A.MAX_USER_RANK, description="高考位次，必须为正整数")
    major_names: list[str] = Field(
        default_factory=list, description=f"待核验专业名，最多 {V.MAX_BATCH} 个"
    )


class ClientSyncRequest(BaseModel):
    target: str = Field(..., description="同步目标：rank_table / school_lines / admission")
    province: str = Field("", max_length=16, description="省份（rank_table 必填）")
    year: int | None = Field(None, ge=2015, le=2030, description="年份（rank_table 可选）")

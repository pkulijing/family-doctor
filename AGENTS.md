# 家庭医生（family-doctor）

家庭健康档案管理系统：电子化管理全家的体检报告、就诊记录、体检指标历年趋势、症状日记与用药记录，支持 PDF 在线预览、兼容 OpenAI 协议的 AI/OCR 识别解析，以及单容器 NAS 部署。

## 技术栈与目录结构

- **后端（项目根）**：Python 3.12 + FastAPI + 标准库 `sqlite3`（WAL 模式）+ `pymupdf` + `openai` SDK，依赖与脚本由 `uv` 管理。
- **前端（`frontend/`）**：React 19 + Vite 6 + TypeScript（strict）+ Tailwind CSS v4 + shadcn/ui + Biome + `pdfjs-dist` + Vitest。
- **部署**：单容器提供 `8080` 端口，FastAPI 直接托管 `frontend/dist` 与 `/uploads/*`；SQLite 数据库与附件统一落在 `DATA_DIR`（容器内 `/app/data`）。

```text
family-doctor/
├── pyproject.toml              # Python 项目配置（uv、ruff、pytest）
├── src/family_doctor/          # FastAPI 后端源码
│   ├── config.py               # 配置与 .env.local 加载
│   ├── database.py             # SQLite 连接、自动迁移与热备份
│   ├── schemas.py              # Pydantic 请求/响应模型
│   ├── routers/                # REST API 路由
│   ├── services/               # 文件存储、PDF 提取、AI 解析、指标归并、设置
│   ├── app.py                  # FastAPI 应用装配与静态托管
│   └── main.py                 # 启动入口
├── tests/                      # pytest 单测与端到端集成测试
├── frontend/                   # React 前端工程（独立 .gitignore 与配置）
├── docs/                       # 需求/计划文档（仅中文）
├── Dockerfile                  # 多阶段单容器构建
└── docker-compose.yml          # NAS 一键部署配置
```

## 常用命令

```bash
# 后端开发（默认 http://127.0.0.1:8080）
uv run uvicorn family_doctor.main:app --reload --host 0.0.0.0 --port 8080

# 后端门禁
uv run ruff check .
uv run ruff format --check .
uv run pytest

# 前端开发（代理 /api 与 /uploads 到 http://127.0.0.1:8080）
cd frontend && npm run dev

# 前端门禁
cd frontend && npm run lint && npm run typecheck && npm run test && npm run build
```

## 约定与环境变量

- `.gitignore` 按目录拆分：根目录维护 Python / 根目录规则，`frontend/.gitignore` 维护前端规则。
- 环境变量模板见 `.env.example`（新增、删除或改名环境变量时同步更新该文件），本地真实配置放 `.env.local`（不提交到 git）。AI 接口也可直接在网页“系统设置”中配置，网页配置优先于环境变量默认值；API Key 返回前端时始终脱敏，JSON 导出备份不包含密钥。
- 本项目面向家庭内网 / Tailscale 隔离环境，默认免登录鉴权。
- 历史文档 `docs/0-初始化/` 仅作早期背景保留，不再作为当前规范来源。

> 读者：项目维护者与后续开发 Agent · 了解本轮从 0 重建的技术选型、数据模型、模块划分与验收标准
> 来源：用户对话需求（2026-12-21），将旧项目按全局规范从 0 重建为可 NAS 单容器部署的家庭健康档案系统

# 实现计划：项目复活与 NAS 部署改造

## 现状与目标

旧项目（`0-初始化`）强依赖外部 Supabase 实例、缺少容器化部署配置、前端硬编码 `http://localhost:3001`、不支持 PDF 在线预览与结构化体检指标管理。本轮仅保留 `docs/0-初始化/` 历史文档作背景参考，按全局 `AGENTS.md` 与 `python` / `frontend` / `llm-app` playbook 从 0 重建家庭健康档案系统，实现全家体检报告与就诊记录的长期电子化管理，并支持 NAS 单容器部署。

## 关键决策及理由

| 决策项 | 选型 | 理由 |
| --- | --- | --- |
| 后端栈 | Python 3.12 + FastAPI + 标准库 `sqlite3`（`python-uv` 栈） | 对齐全局双栈模板，零外部数据库容器、零 C 编译依赖，原生兼容 x86_64/ARM64 NAS |
| 前端栈 | React 19 + Vite 6 + TypeScript strict + Tailwind v4 + shadcn/ui + Biome（落 `frontend/`） | 对齐全局 `react-vite` 模板；默认深色主题，支持 light/dark/system 切换并持久化 |
| 部署与存储 | 单容器，FastAPI 托管 `frontend/dist` 与 `/uploads`，单一端口 `8080`；SQLite WAL + 附件统一存 `DATA_DIR`（`/app/data`） | 挂载单一目录即可持久化与备份，避免跨域与多容器编排负担 |
| 访问安全 | 纯家庭内网 / Tailscale 使用，免登录鉴权 | 按用户确认的家庭内网隔离场景设计，简化家庭成员使用门槛 |
| PDF 处理与预览 | 服务端 `pymupdf`（文本提取 + 扫描件渲染 PNG）；前端 `pdfjs-dist` 分页渲染 | 跨移动端与桌面端一致体验，不依赖系统自带 PDF 插件 |
| AI / OCR 识别 | 官方 `openai` Python SDK（`AsyncOpenAI`），兼容 OpenAI 及局域网 Ollama；文本型 PDF 走文本通道，扫描 PDF/图片走视觉通道 | 识别结果回填表单供人工校对入库，未配置 AI 时全部手动流程 100% 可用 |
| 指标归并与趋势 | `checkup_indicators` 结构化表 + 60+ 常见中文指标别名归并表 + 轻量响应式 SVG 折线图 | 支持跨医院历年连续对比、正常区间阴影带、异常点高亮与原报告回跳 |
| 响应式布局 | 移动端（`< md`）底部 Tab 导航；桌面端（`>= md`）左侧导航 + 宽屏多栏（记录详情/编辑并排看 PDF） | 兼顾手机随手查/拍与电脑批量上传整理 PDF |

## 数据模型（SQLite WAL + 外键）

启动时自动执行内置建表与迁移（`schema_migrations` 跟踪版本）：

- `members`：家庭成员档案（姓名、关系、性别、生日、血型、过敏史、慢性病、头像）
- `medical_records`：医疗记录与体检报告（类型、标题、医院、科室、医生、日期、内容、`ai_summary`、`ocr_raw`、`attachments` JSON、`tags` JSON）
- `checkup_indicators`：体检与检验指标（`record_id` / `member_id` 外键级联、分类、`name`、`canonical_name`、`code`、`value_num`、`value_text`、`unit`、`ref_low`/`ref_high`/`ref_range`、`status`、`measured_at`、`notes`）
- `symptom_logs`：症状日记（症状、严重程度 1-10、部位 JSON、详情、诱因、缓解方法、时间）
- `medications`：用药记录（药名、剂量、频次、起止日期、备注、是否在用）
- `app_settings`：系统设置（AI 参数，读取时 API Key 脱敏，环境变量作默认值）

## 实施提纲

1. **阶段一：仓库骨架清理、规范与文档对齐**
   - 移除旧 `client/`、`server/`、`supabase/`、根 `package.json` 与 `package-lock.json`
   - 保留 `docs/0-初始化/`，新建根 `AGENTS.md`，`CLAUDE.md` 改为 `@AGENTS.md`
   - 配置 `.vscode/settings.json`、分目录 `.gitignore` 与 `.env.example`
2. **阶段二：Python FastAPI 后端（TDD 先行）**
   - 初始化 `pyproject.toml`（清华源、`python-preference = "only-managed"`、ruff、pytest、`uv_build`）
   - 先写红测再实现：`config`、`indicator_normalizer`、`file_storage`、`pdf_service`、`ai_parser`、`database`、`settings_service`
   - 实现 REST API 路由（`health` / `members` / `records` / `indicators` / `symptoms` / `medications` / `ai` / `settings` / `backup`）与静态托管 SPA fallback
   - 编写端到端 `test_api_integration.py` 并通过 `ruff check .`、`pytest` 与 `/review-loop`
3. **阶段三：React 19 前端（`frontend/`）**
   - 按 `react-vite` 模板初始化工程（npmmirror、Biome、Tailwind v4、shadcn/ui、`ThemeProvider`、Vitest）
   - 实现强类型 API 客户端、`AppShell` 响应式导航、`PdfViewer`（含挂载/卸载与切换 URL 清理）、`ImageLightbox`、`IndicatorTrendChart`、`IndicatorEditor`
   - 实现全部页面：首页、成员列表/表单/详情（含 4 Tab）、记录列表（多维筛选与搜索）、记录新增/编辑（PDF+图片上传+AI 识别回填）、记录详情（双栏预览+指标编辑+AI 重解析）、健康指标趋势、症状录入、系统设置与备份
   - 编写组件与页面冒烟测试，通过 `lint`、`typecheck`、`test`、`build` 与 `/review-loop`
4. **阶段四：NAS 容器化打包与全链路联调**
   - 编写多阶段 `Dockerfile`、`docker-compose.yml`、`.dockerignore` 与 `README.md`
   - 使用临时 `DATA_DIR` 启动真实后端托管 `frontend/dist`，用 `curl` 实测完整业务链路与热备份下载
   - 验证 `docker build`（若当前环境支持），复跑全部门禁、审查并提交

## 验收方式

- 后端门禁：`uv run ruff check .` 与 `uv run pytest` 全绿
- 前端门禁：`cd frontend && npm run lint && npm run typecheck && npm run test && npm run build` 全绿
- 端到端联调：单端口同时提供前端页面、`/api/*` 与 `/uploads/*`；验证成员 CRUD、上传真实 PDF 体检报告及指标、搜索与趋势接口、附件删除磁盘清理、`VACUUM INTO` 热备份导出可读
- 交付前每个独立单元均经 `/review-loop` 审查后以中文 semantic commit 提交
- 未验证范围：当前开发环境未提供真实 `AI_API_KEY` 与真实多页中文体检报告 PDF 样本，`AsyncOpenAI` 对接真实云端/本地 Ollama 的模型提取效果与耗时需由用户在部署后通过网页“系统设置 → 测试连接”及真实报告验收

# 家庭医生（family-doctor）

面向家庭内网 / Tailscale 隔离环境的家庭健康档案管理系统：统一电子化管理全家的体检报告、就诊记录、历年体检指标趋势、症状日记与用药记录，支持 PDF 在线分页预览、兼容 OpenAI 协议的 AI / OCR 智能解析与单容器 NAS 部署。

## 核心能力

- **单容器零外部依赖**：Python FastAPI + 内置 SQLite（WAL 模式）+ React 19 前端同源托管，只需挂载一个 `data/` 目录即可持久化数据库与全部附件。
- **体检报告 PDF 全流程**：支持多文件上传（图片 + 最大 50MB PDF），移动端与桌面端均通过 `pdfjs-dist` 一致分页预览、缩放与下载；编辑或删除记录时同步清理磁盘文件。
- **AI / OCR 双通道识别**：兼容 OpenAI Chat Completions 协议（OpenAI / 通义千问 / DeepSeek / 局域网 Ollama 等）。文字型 PDF 提取正文走文本通道，扫描型 PDF 渲染图片走视觉通道，识别后回填表单供人工校对入库。未配置 AI 时全部手动录入与查看功能完整可用。
- **体检指标归并与历年趋势**：内置 60+ 常见中文体检指标别名归并表，跨医院连续对比历年曲线（含正常参考区间阴影带、异常点高亮与原报告回跳）。
- **自适应交互与深色主题**：手机端底部 5 Tab 导航，桌面端（≥768px）左侧导航 + 宽屏双栏对照预览 PDF；默认深色主题，支持浅色 / 跟随系统切换。
- **便捷备份**：系统设置页支持 SQLite `VACUUM INTO` 一致性热备份 `.db` 下载，以及不含任何 API Key 的 JSON 数据导出。

## 部署

### 极空间 NAS 自动更新部署（推荐）

生产环境使用 **GitHub Actions（`master` 测试 + 双架构构建）→ 阿里云 ACR 公开仓库 → 极空间 Compose + Watchtower** 自动更新流水线，宿主机端口 `9898:8080`，无需上传源码或手动 build。完整 Compose YAML、Watchtower 复用说明与 Tailscale HTTPS 可选配置见 [docs/部署指南-极空间NAS.md](./docs/部署指南-极空间NAS.md)。

### 本地 Docker Compose 调试

根目录下 [docker-compose.yml](./docker-compose.yml) 面向本机源码构建调试（`build: .` + `./data:/app/data`，默认端口 `8080`，不含生产密钥）：

1. 构建并启动容器：

   ```bash
   docker compose up -d --build
   ```

2. 浏览器访问：`http://127.0.0.1:8080`
3. 数据与备份：
   - 全部数据位于挂载目录 `./data/`：包含 `family-doctor.db` 与 `uploads/`（图片与 PDF 原件）。
   - 定期复制 `./data/` 或在网页「系统设置」点击下载 `.db` 热备份即可完成备份与迁移。
4. AI 接口配置（可选）：
   - 推荐直接打开网页「系统设置」选择预设模板填写并测试连接（网页配置优先于环境变量，API Key 始终脱敏显示）。
   - 也可在 `docker-compose.yml` 的 `environment` 中取消注释 `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` 等变量。

> [!NOTE]
> 本项目默认面向家庭局域网 / Tailscale 等隔离网络，未开启登录鉴权，请勿直接暴露至公网。

## 本地开发

```bash
# 1. 后端（默认 http://127.0.0.1:8080）
uv sync
uv run uvicorn family_doctor.main:app --reload --host 0.0.0.0 --port 8080

# 2. 前端（开发态代理 /api 与 /uploads 到 127.0.0.1:8080）
cd frontend
npm install
npm run dev
```

### 质量门禁

```bash
# 后端
uv run ruff check .
uv run pytest

# 前端
cd frontend
npm run lint && npm run typecheck && npm run test && npm run build
```

## 环境变量

模板见 [`.env.example`](./.env.example)，本地真实配置放 `.env.local`（已被 `.gitignore` 忽略）。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATA_DIR` | `./data` | SQLite 数据库与上传附件根目录 |
| `HOST` | `0.0.0.0` | 监听地址 |
| `PORT` | `8080` | 监听端口 |
| `STATIC_DIR` | 自动探测 `frontend/dist` | 前端构建产物目录 |
| `AI_BASE_URL` | 空 | OpenAI 兼容接口地址 |
| `AI_API_KEY` | 空 | API 密钥（网页返回时始终脱敏） |
| `AI_MODEL` | 空 | 文本/主模型名称 |
| `AI_VISION_MODEL` | 空 | 视觉模型名称（留空沿用主模型） |
| `AI_TIMEOUT_SECONDS` | `90` | 单次 AI 请求超时秒数（5–600） |
| `AI_MAX_PDF_PAGES` | `12` | 扫描型 PDF 最大渲染解析页数（1–100） |

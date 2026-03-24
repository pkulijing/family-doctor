# 家庭医生 - 项目说明

家庭医疗记录管理系统。管理家庭成员信息，记录就诊处方/检查结果/体检报告（拍照+OCR识别），随时记录不适症状，方便看病时提供给医生参考。

## 核心开发模式

人类开发者与 Coding Agent 合作，分为需求 - 计划 - 执行 - 总结四步

### 开发模式详解

- 需求：结合当前现状，针对一个待解决的问题，给出明确详细的开发需求。人类主导，提供需求内容
- 计划：结合项目现状，分析需求，给出可行的详细计划。Agent 主导，人类 Review，在 Plan 模式下输出。
- 执行：按照计划，完成开发。Agent 主导，人类适当干预辅助。**执行前必须先完成 PROMPT.md 和 PLAN.md 的撰写并确认，再开始写代码。**
- 总结：开发完成后，总结开发项，输出总结文档，Agent 主导。包含以下内容：
  - 开发项背景
    - 针对BUG：BUG的表现和影响
    - 针对正向开发：希望解决的问题或实现的功能
  - 实现方案
    - 关键设计
      - 针对BUG：最终发现的关键问题
      - 针对正向开发：设计方案中的关键点（简要概括，详细方案在PLAN.md里）
    - 开发内容概括
    - 额外产物：除核心代码外的额外贡献，如测试用例、调试脚本、样例文件
  - 局限性：当前方案的遗留问题
  - 后续TODO：可以针对上面的遗留问题，也可以是发现的新问题、启发的新方向

### 文档记录规范

基于以上开发模式，每个由人类发起的开发需求，都要在 `docs` 文件夹下做文档记录。具体规范如下：

- **所有文档一律用中文撰写**
- 文件夹名称：用数字前缀+中文描述便于排序（如 `0-项目初始化`、`1-OCR识别功能`），数字代表开发的轮次，文字简要描述开发内容。
- 文件夹内容：
  - `PROMPT.md`：需求文档，如果人类直接提供了，就直接使用，否则生成一个简要的文档描述。
  - `PLAN.md`：Agent 生成的实现计划
  - `SUMMARY.md`: Agent 生成的开发总结
  - 其他补充文档：如数据库设计、API 设计等后续需要参考的重要信息
  - 如果需要图片等资源辅助，把图片放到 `assets` 文件夹下

## 开发指南

### 技术栈

- **前端**: React 18 + TypeScript + Vite 5
- **UI 框架**: Ant Design Mobile 5（移动端优先）
- **状态管理**: Zustand
- **路由**: React Router 6
- **后端**: Node.js + Express 4（ESM 模式）
- **数据库**: Supabase（本地 Docker 开发，共用 luoyangchan 项目的 Supabase 实例）
- **文件上传**: Multer（图片暂存本地 `server/uploads/`）

### 项目结构

```
family-doctor/
├── client/                    # 前端（Vite + React）
│   └── src/
│       ├── api/              # API 请求封装
│       ├── components/       # 通用组件
│       ├── pages/            # 页面组件
│       ├── stores/           # Zustand 状态管理
│       └── types/            # TypeScript 类型定义
├── server/                    # 后端（Express）
│   ├── models/               # Supabase 客户端初始化
│   ├── routes/               # API 路由
│   ├── services/             # 业务逻辑（OCR 等）
│   └── uploads/              # 上传文件存储
├── supabase/
│   └── migrations/           # SQL 迁移文件
└── docs/                      # 开发文档
```

### 本地开发

前提：luoyangchan 项目的 Supabase 实例已启动（`supabase start`）

```bash
npm run dev      # concurrently 同时启动前后端
# 或分别启动：
# cd server && npm run dev   → http://localhost:3001
# cd client && npm run dev   → http://localhost:5173
```

### 数据库

共用 luoyangchan 项目的本地 Supabase 实例（同一个 PostgreSQL），表名独立不冲突。

- **Supabase Studio**: http://127.0.0.1:54323
- 迁移文件放在 `supabase/migrations/` 下
- 执行迁移：`docker exec -i supabase_db_luoyangchan psql -U postgres < supabase/migrations/xxx.sql`

数据库表：`members`、`medical_records`、`symptom_logs`、`medications`

### 环境变量

`.env.local`（不提交到 git）：

```
NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:54321
NEXT_PUBLIC_SUPABASE_ANON_KEY=<publishable key>
SUPABASE_SERVICE_ROLE_KEY=<secret key>
```

新增、删除、改名环境变量时，需要在 .env.example 中做相同处理，以便开发者参考。

### API 接口

后端运行在 `http://localhost:3001`，前端通过 Vite proxy 或直接请求。

- `GET/POST /api/members` — 成员列表 / 添加成员
- `GET/PUT/DELETE /api/members/:id` — 成员详情 / 更新 / 删除
- `GET /api/members/:id/records` — 成员的医疗记录
- `GET/POST /api/records` — 记录列表 / 添加记录（支持图片上传）
- `GET/DELETE /api/records/:id` — 记录详情 / 删除
- `GET/POST /api/symptoms` — 症状日志列表 / 添加
- `DELETE /api/symptoms/:id` — 删除症状日志

## 项目约定

### git 规则

- `.gitignore` 按目录拆分：每个目录维护自己的 `.gitignore`，不要把子目录的忽略规则写到根目录的 `.gitignore` 里。

- commit message: 由 AI 协助完成的提交，commit message 末尾必须包含 `Co-authored-by` trailer：

  ```
  Co-authored-by: Claude Sonnet <noreply@anthropic.com>
  Co-authored-by: GitHub Copilot <github-copilot[bot]@users.noreply.github.com>
  ```

  commit message 的内容遵循 semantic commit message 规则

### 调试页面惯例

- **`/example/*`**：遇到第三方 API（OCR 服务、图片处理等）不确定的用法时，先在 `client/src/pages/example/<功能名>.tsx` 下创建最小化 demo 页面验证，再移植到业务组件。demo 页面应包含实时日志面板，便于观察执行步骤和返回结果。这些页面仅用于开发调试，不对外暴露功能入口。

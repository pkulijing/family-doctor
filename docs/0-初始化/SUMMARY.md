# 开发总结：项目初始化

## 开发项背景

家人看病后的病历、处方、检查结果等纸质单据容易丢失，需要一个工具将医疗信息电子化管理。本次开发完成项目从零搭建，实现基础的家庭成员管理、医疗记录管理和症状日记功能。

## 实现方案

### 关键设计

- **前后端分离架构**：前端 Vite + React 负责 UI，后端 Express 负责 API 和文件处理，为后续 OCR 等服务端功能预留空间
- **数据库复用**：共用 luoyangchan 项目的本地 Supabase 实例，表名独立不冲突，避免额外维护数据库服务
- **移动端优先**：使用 Ant Design Mobile 组件库，500px 最大宽度居中布局，模拟手机体验

### 开发内容概括

**后端（Express + Supabase）**
- Supabase 客户端初始化，从 `.env.local` 读取配置
- 成员管理 API：CRUD + 关联记录/症状/用药查询
- 医疗记录 API：CRUD + 图片上传（Multer）+ 关联成员名称查询
- 症状日志 API：增删查 + 关联成员名称

**前端（React + TypeScript）**
- 7 个页面组件：首页、成员列表、成员表单、成员详情、记录列表、记录表单、记录详情、症状表单
- Zustand 状态管理：统一管理成员/记录/症状的数据获取和操作
- 底部 TabBar 导航，详情/表单页自动隐藏

**数据库**
- 4 张 PostgreSQL 表：members、medical_records、symptom_logs、medications
- UUID 主键、外键级联删除、自动 updated_at 触发器
- 适当的索引（member_id、type）

### 额外产物

- `supabase/migrations/001_init.sql` — 数据库迁移文件，可重复执行
- `CLAUDE.md` — 项目开发规范文档
- `.env.example` — 环境变量模板

### 开发过程中的调整

1. **数据库方案变更**：最初使用 lowdb（JSON 文件存储），后改为 Supabase PostgreSQL，获得更好的查询能力和数据可靠性
2. **better-sqlite3 编译失败**：本地环境缺少 C++ 编译工具链，先用 lowdb 过渡，最终迁移到 Supabase 彻底解决
3. **Vite 版本**：最新版 Vite 的 rolldown 打包器与 npm 版本兼容性问题，降级到 Vite 5 解决

## 局限性

- **OCR 功能未实现**：需要接入第三方 OCR 服务（腾讯云/百度云），本次未集成
- **图片存储在本地磁盘**：`server/uploads/` 目录，未使用 Supabase Storage，不支持多设备访问
- **无用户认证**：目前无登录机制，任何人都可访问 API
- **前端未做代理配置**：前端直接请求 `localhost:3001`，跨域依赖后端 CORS 中间件

## 后续 TODO

- [ ] 接入 OCR 服务，实现医疗单据拍照识别
- [ ] 将图片上传迁移到 Supabase Storage
- [ ] 添加用药记录的前端页面
- [ ] 评估是否需要用户认证（家庭内网使用可能不需要）
- [ ] 考虑使用 Taro 框架将 H5 转为微信小程序

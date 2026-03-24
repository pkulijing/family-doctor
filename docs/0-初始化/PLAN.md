# 实现计划：项目初始化

## 技术选型

| 部分 | 方案 | 理由 |
|------|------|------|
| 前端框架 | Vite 5 + React 18 + TypeScript | 用户偏好 React，Vite 构建快 |
| UI 组件库 | Ant Design Mobile 5 | 移动端优先，组件丰富，中文友好 |
| 状态管理 | Zustand | 轻量，API 简洁，无 boilerplate |
| 路由 | React Router 6 | React 生态标准路由方案 |
| 后端 | Express 4 (ESM) | 轻量，处理文件上传和后续 OCR 逻辑 |
| 数据库 | Supabase (PostgreSQL) | 复用本地已有实例，SQL 关系型适合结构化医疗数据 |
| 文件上传 | Multer | Express 生态标准方案 |

## 数据库设计

四张表，通过 `member_id` 关联：

- `members` — 家庭成员基本信息
- `medical_records` — 医疗记录（处方/检查/诊断/体检报告/症状），支持图片数组
- `symptom_logs` — 症状日记，含严重程度(1-10)、部位、诱因、缓解方法
- `medications` — 用药记录，关联到具体医疗记录

所有主键使用 UUID，`created_at`/`updated_at` 自动管理。成员删除时级联删除关联记录。

## 前端页面规划

| 页面 | 路由 | 功能 |
|------|------|------|
| 首页 | `/` | 成员概览 + 最近记录 + 快捷操作 |
| 成员列表 | `/members` | 所有成员，左滑删除 |
| 添加/编辑成员 | `/members/add`, `/members/:id/edit` | 表单 |
| 成员详情 | `/members/:id` | 个人信息 + Tab 切换（记录/症状） |
| 记录列表 | `/records` | 全部记录，按类型 Tab 筛选 |
| 添加记录 | `/records/add` | 表单 + 图片上传 |
| 记录详情 | `/records/:id` | 完整信息 + 图片查看 |
| 记录症状 | `/symptoms/add` | 症状表单，含严重程度滑块和部位选择 |

## 实施步骤

1. 搭建前端项目（Vite + React + 依赖安装）
2. 搭建后端项目（Express + Supabase 客户端）
3. 设计数据库表结构并执行迁移
4. 实现后端 CRUD API
5. 实现前端页面和组件
6. 联调测试

## 架构说明

初版采用前后端分离架构：前端 Vite dev server (5173) + 后端 Express (3001)。后端负责：
- API 路由和数据操作（通过 Supabase JS Client）
- 文件上传处理（Multer → 本地磁盘）
- 后续 OCR 服务集成

未选择前端直连 Supabase，是因为后续 OCR 等功能需要服务端处理逻辑。

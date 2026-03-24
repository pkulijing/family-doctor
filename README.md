# 家庭医生 - 家庭医疗记录管理系统

一个用于管理家庭成员医疗记录的应用，支持记录就诊信息、上传医疗单据、记录症状等功能。

## 功能特点

- **家庭成员管理**: 添加、编辑家庭成员信息（姓名、关系、血型、过敏史等）
- **医疗记录**: 记录处方、检查结果、诊断报告、体检报告等
- **图片上传**: 拍照上传医疗单据
- **症状日记**: 随时记录不适症状，包含严重程度、部位等
- **时间线视图**: 按时间查看每个成员的医疗记录

## 技术栈

- **前端**: React 18 + TypeScript + Vite + Ant Design Mobile
- **后端**: Node.js + Express
- **数据库**: JSON 文件存储 (lowdb)

## 快速开始

### 1. 安装依赖

```bash
# 一键安装所有依赖
npm run install:all

# 或分别安装
cd server && npm install
cd ../client && npm install
```

### 2. 启动开发服务器

```bash
# 同时启动前后端
npm run dev

# 或分别启动
# 终端1 - 后端 (端口 3001)
cd server && npm run dev

# 终端2 - 前端 (端口 5173)
cd client && npm run dev
```

### 3. 访问应用

打开浏览器访问: http://localhost:5173

## 项目结构

```
family-doctor/
├── client/                 # 前端代码
│   ├── src/
│   │   ├── api/           # API 请求
│   │   ├── components/    # 通用组件
│   │   ├── pages/         # 页面组件
│   │   ├── stores/        # 状态管理 (Zustand)
│   │   └── types/         # TypeScript 类型定义
│   └── package.json
├── server/                 # 后端代码
│   ├── models/            # 数据模型
│   ├── routes/            # API 路由
│   ├── uploads/           # 上传文件存储
│   └── package.json
└── package.json
```

## API 接口

### 成员管理
- `GET /api/members` - 获取所有成员
- `POST /api/members` - 添加成员
- `PUT /api/members/:id` - 更新成员
- `DELETE /api/members/:id` - 删除成员
- `GET /api/members/:id/records` - 获取成员的医疗记录

### 医疗记录
- `GET /api/records` - 获取所有记录
- `POST /api/records` - 添加记录（支持图片上传）
- `GET /api/records/:id` - 获取记录详情
- `DELETE /api/records/:id` - 删除记录

### 症状日志
- `GET /api/symptoms` - 获取症状日志
- `POST /api/symptoms` - 添加症状记录
- `DELETE /api/symptoms/:id` - 删除症状记录

## 后续开发计划

### OCR 识别功能
需要接入 OCR API 来识别医疗单据。推荐方案:
- **腾讯云 OCR**: 有医疗票据识别专用接口
- **百度云 OCR**: 通用文字识别

### 转为微信小程序
1. 安装 Taro CLI: `npm install -g @tarojs/cli`
2. 使用 Taro 重构前端代码（支持 React 语法）
3. 注册微信小程序账号获取 AppID
4. 使用微信开发者工具编译和发布

### 数据同步
- 可以接入云数据库实现多设备同步
- 或使用微信云开发

## 许可证

MIT

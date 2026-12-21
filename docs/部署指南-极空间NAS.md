# 极空间 NAS 部署与自动更新指南

本文说明如何通过 **GitHub Actions → 阿里云 ACR（公开仓库）→ 极空间 Docker Compose + Watchtower** 部署并自动更新 `family-doctor`。

## 一、整体架构与安全原则

```text
GitHub master 推送（或手动触发）
  └─▶ GitHub Actions：先跑后端/前端测试门禁（test）
        └─▶ 通过后构建 linux/amd64 + linux/arm64 双架构镜像（build-and-push）
              └─▶ 推送至阿里云 ACR 公开仓库（latest + sha-<短哈希>）
                    └─▶ 极空间 Watchtower 每 300s 检测到新镜像后自动拉取并重建容器
                          └─▶ ./data 持久化数据保留，SIGTERM 触发 SQLite WAL 安全刷盘
```

- **镜像仓库**：`crpi-yv7aerydikiw3lai.cn-beijing.personal.cr.aliyuncs.com/pkulijing-dev/family-doctor`
- **零密码拉取**：镜像仅含前后端纯应用代码，不包含业务数据或密钥；ACR 设为**公开仓库**后，NAS 端与 Watchtower 均无需配置 `REPO_USER` / `REPO_PASS`。
- **凭据隔离**：具有 push 权限的阿里云 ACR 固定密码**只**存放在 GitHub Actions Secrets（`ACR_USERNAME` / `ACR_PASSWORD`），不进入代码仓库或 NAS。
- **网络边界**：应用默认免登录鉴权，请仅在家庭局域网或 Tailscale 内网访问，不要将端口直接映射到公网。

## 二、首次前置准备（一次性）

1. **GitHub 仓库**：`https://github.com/pkulijing/family-doctor`（默认监听分支 `master`）。
2. **配置 GitHub Actions Secrets**：在 GitHub 仓库打开 `Settings → Secrets and variables → Actions`，新增：
   - `ACR_USERNAME`：阿里云 ACR 访问用户名
   - `ACR_PASSWORD`：阿里云 ACR 固定密码
3. **确认 ACR 仓库权限**：在阿里云容器镜像服务控制台确认 `pkulijing-dev/family-doctor` 命名空间与仓库存在，并将仓库类型设为**公开**。
4. **首次触发构建**：推送到 `master`（命中 `src/**`、`tests/**`、`frontend/**`、`pyproject.toml`、`uv.lock`、`Dockerfile`、`.dockerignore` 或 workflow 本身；纯 `docs/**` 改动不会触发构建），或在 Actions 页面手动运行 `Build and Push Docker Image`。确认 `test` 与 `build-and-push` 均通过，且 ACR 已生成 `latest` 与 `sha-<短哈希>` 标签。

## 三、极空间 Docker → Compose 生产 YAML（推荐：复用现有 Watchtower）

如果极空间上**已经**运行了开启 `WATCHTOWER_LABEL_ENABLE=true` 的 Watchtower 容器，直接给 `family-doctor` 加上 `com.centurylinklabs.watchtower.enable=true` 标签即可自动纳入监控，**不要再启动第二个 Watchtower 容器**。

在极空间 **Docker → Compose** 中新建项目并粘贴以下 YAML（无需上传源码，无需 `build`）：

```yaml
services:
  family-doctor:
    image: crpi-yv7aerydikiw3lai.cn-beijing.personal.cr.aliyuncs.com/pkulijing-dev/family-doctor:latest
    container_name: family-doctor
    restart: unless-stopped
    stop_grace_period: 15s
    ports:
      - "9898:8080"
    environment:
      - TZ=Asia/Shanghai
      - DATA_DIR=/app/data
      - STATIC_DIR=/app/frontend/dist
      - HOST=0.0.0.0
      - PORT=8080
    volumes:
      - ./data:/app/data
    labels:
      - "com.centurylinklabs.watchtower.enable=true"
```

关键说明：
- 端口 `9898:8080` 将宿主机 `9898` 映射到容器内 `8080`（避开 NAS 常用端口如 `9696`）。
- 挂载路径统一使用相对路径 `./data:/app/data`，不要硬编码具体盘符路径；Compose 创建容器时会解析为项目目录下的宿主机绝对路径，Watchtower 重建容器时会原样复用。
- `stop_grace_period: 15s` 与容器主进程 `SIGTERM` 配合，保证更新重建时 Uvicorn 正常收尾并执行 SQLite `PRAGMA wal_checkpoint(TRUNCATE)` 将 WAL 日志刷回主库。
- GitHub Actions 已显式关闭 `provenance: false` 与 `sbom: false`，避免多架构 attestation 干扰极空间或 Watchtower 识别镜像。

## 四、独立部署 Watchtower 备选片段（仅在无现有 Watchtower 时使用）

若未来迁移到一台尚未部署 Watchtower 的新设备，可在上面的 `services:` 下追加以下服务（公开 ACR 仓库下无需配置 `REPO_USER` / `REPO_PASS`）：

> [!WARNING]
> 必须使用持续维护的 **`nickfedor/watchtower:latest`**（备选镜像 `ghcr.io/nicholas-fedor/watchtower:latest`）。**不要使用已归档停止维护的 `containrrr/watchtower`**。

```yaml
  watchtower:
    image: nickfedor/watchtower:latest
    # 备选：ghcr.io/nicholas-fedor/watchtower:latest
    container_name: watchtower
    restart: unless-stopped
    environment:
      - TZ=Asia/Shanghai
      - WATCHTOWER_LABEL_ENABLE=true
      - WATCHTOWER_POLL_INTERVAL=300
      - WATCHTOWER_CLEANUP=true
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
```

## 五、启动后验收与日常使用

1. **网页与健康检查**：
   - 浏览器访问：`http://<极空间IP>:9898`
   - 接口健康检查：

     ```bash
     curl http://<极空间IP>:9898/api/health
     ```

     预期返回包含 `"status":"ok"`、`"db_ok":true`、`"data_dir":"/app/data"`。
2. **容器状态与日志验收**（极空间 Docker 面板或 SSH）：

   ```bash
   docker ps --filter name=family-doctor
   docker logs --tail 50 family-doctor
   ```

   确认状态为 `healthy`，日志中出现 `Uvicorn running on http://0.0.0.0:8080` 且无异常堆栈。
3. **数据目录验收**：确认 Compose 项目目录下的 `./data/` 中已生成 `family-doctor.db` 与 `uploads/`。
4. **Watchtower 验收**：查看现有 Watchtower 容器日志，确认其能正常扫描到 `family-doctor`（不会再提示认证错误）。
5. **配置 AI / OCR 与备份**：
   - 无需修改 Compose 或重启容器，直接在网页「系统设置」选择预设模板填写并测试连接（API Key 仅存 `./data/family-doctor.db`，接口返回前端时始终脱敏）。
   - 日常备份只需定期备份 `./data/` 目录，或在网页「系统设置」一键下载 SQLite `.db` 热备份与无密钥 JSON 导出。

## 六、可选：Tailscale HTTPS 暴露（备查）

当前默认通过家庭内网 / Tailscale IP 访问 `http://<极空间IP>:9898`。后续若需要通过 Tailscale HTTPS 域名访问，可按以下步骤开启：

1. 先查看当前 `443` 根路径是否已被其他服务占用：

   ```bash
   tailscale serve status
   ```

2. 因为本项目前端页面与 `/api`、`/uploads` 均挂在根路径，不适合使用子路径前缀：
   - **若 `443` 已被其他服务占用（推荐多服务共存）**：使用独立 HTTPS 端口（例如 `8443`）：

     ```bash
     tailscale serve --bg --https=8443 9898
     ```

     之后访问 `https://<极空间名>.<tailnet>.ts.net:8443`。
   - **若确认 `443` 根路径完全空闲**：可直接使用默认端口：

     ```bash
     tailscale serve --bg 9898
     ```

     之后访问 `https://<极空间名>.<tailnet>.ts.net`。
3. 再次执行 `tailscale serve status` 确认代理规则生效，并用浏览器访问对应 HTTPS 地址完成验证。

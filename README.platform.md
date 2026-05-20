# Video Analysis Platform MVP

这个目录现在同时包含两套东西：

- 原有的 `video-copy-analyzer` skill 脚本
- 新增的视频分析平台 MVP 骨架

## 新增结构

```text
web/        Next.js 前端 + API
worker/     Python worker，复用下载 / 字幕提取 / 结构化分析流程
shared/     前后端统一数据契约与本地文件存储层
app_data/   本地开发数据目录（项目、合集、任务队列）
db/         PostgreSQL schema 草案
```

## 关键能力

- 项目级结构化分析：
  - `TranscriptSegment[]`
  - `Chapter[]`
  - `TopicCluster[]`
  - `Highlight[]`
  - `KeyQuote[]`
  - `ProjectSummaryView`
- 左右联动项目页：
  - 左侧视频播放器 + 字幕脚本
  - 右侧全文总结 / 按主题 / 按时间线 / 原文细读
  - 点击时间线、主题、字幕跳转到对应时间点
- 合集级数据结构：
  - `CollectionViewModel`
  - `ProjectInsightBundle`

## 本地运行建议

### Docker 运行（推荐）

```bash
cp .env.example .env
docker compose up --build
```

启动后：
- Web: `http://localhost:3000`
- Worker: 常驻消费 `app_data/jobs`
- 首次启动后会自动生成样例项目

### 本地运行

1. 安装前端依赖

```bash
cd /Users/lijing/haier/video-copy-analyzer/web
npm install
```

2. 生成样例项目数据

```bash
cd /Users/lijing/haier/video-copy-analyzer
npm run bootstrap:sample
```

3. 启动前端

```bash
cd /Users/lijing/haier/video-copy-analyzer
npm run dev
```

4. 处理导入任务

```bash
cd /Users/lijing/haier/video-copy-analyzer
npm run worker:process

本地运行 worker 时会固定使用项目内的 `.venv`：

```bash
./.venv/bin/python worker/scripts/process_jobs.py --watch
```
```

## 当前实现边界

- 样例项目已经能被结构化并供页面消费。
- URL 导入、文件上传、任务队列、合集接口都已经落了本地文件存储版本。
- 真实的“多视频批量处理、云存储、数据库落地、LLM 稳定编排”仍然属于下一轮增强。

## Docker 说明

- Web 和 worker 都在容器里运行。
- `ffmpeg / ffprobe / yt-dlp / faster-whisper / FunASR / OCR` 依赖由镜像统一锁定。
- 当前 worker 跑到 `raw.srt` 字幕产出和基础结构解析即可，不需要配置 LLM key。
- `app_data` 默认绑定到当前项目的 `./app_data`，可通过 `.env` 的 `APP_DATA_BIND=/your/path` 改到其他磁盘。
- 模型、OCR、Hugging Face、ModelScope、临时缓存统一写到容器内 `/data/model_cache` 或 `/tmp/video-copy-analyzer`，避免迁移后写入 `/root`、用户目录或不可写路径。
- 模型缓存通过 Docker named volume `model_cache` 持久化；首次运行会下载模型，之后复用缓存。
- 容器内部代理默认不启用。只有 Dockerfile `RUN` 步骤或运行中的容器确实需要代理时，才在 `.env` 中设置 `CONTAINER_HTTP_PROXY / CONTAINER_HTTPS_PROXY / CONTAINER_ALL_PROXY`，例如 `http://host.docker.internal:7890`。
- worker 默认使用 `WORKER_PLATFORM=linux/amd64`，这是为了避开 PaddleOCR/PyTorch 在不同 CPU 架构上的 wheel 兼容问题；如果你确认新电脑原生架构依赖可用，可以在 `.env` 中改成对应平台。
- 基础镜像默认使用官方 `node:22-bookworm-slim` 和 `python:3.11-slim-bookworm`；如果 Docker Hub 直连超时，请用下面的代理方式构建。
- 构建默认使用国内镜像源：
  - `APT_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian`
  - `APT_SECURITY_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian-security`
  - `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`
  - `TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu`
  - `NPM_REGISTRY=https://registry.npmmirror.com`
- 这些值可以在 `.env` 里覆盖；重建指定服务时只会影响对应镜像。

### 迁移到新电脑

```bash
git clone <repo-url>
cd video-copy-analyzer
cp .env.example .env
mkdir -p app_data
docker compose up --build
```

如果要迁移已有任务和视频数据，把旧电脑的 `app_data` 目录复制到新电脑项目根目录即可。模型缓存不必复制，Docker 会在新电脑首次运行时重新下载；如果想复用缓存，可以迁移 Docker volume `model_cache`。

### Docker Hub 超时

如果构建停在 `load metadata for docker.io/library/...`，并出现 `failed to fetch anonymous token`、`auth.docker.io` 或 registry 超时，说明 Docker/BuildKit 拉基础镜像时没有走可用代理。

```bash
chmod +x scripts/docker_compose_proxy.sh
DOCKER_CLIENT_PROXY=http://127.0.0.1:7890 ./scripts/docker_compose_proxy.sh build --pull --no-cache
DOCKER_CLIENT_PROXY=http://127.0.0.1:7890 ./scripts/docker_compose_proxy.sh up
```

注意这里分两层代理：

- `DOCKER_CLIENT_PROXY=http://127.0.0.1:7890` 给宿主机 Docker CLI / BuildKit 拉基础镜像用。
- `.env` 里的 `CONTAINER_HTTP_PROXY=http://host.docker.internal:7890` 只在容器或 Dockerfile `RUN` 阶段需要代理时再设置；如果 apt/pip/npm 走国内镜像能成功，可以保持为空。

你也可以不用脚本，直接临时给 Docker 命令加代理：

```bash
HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890 docker compose build --pull --no-cache
```

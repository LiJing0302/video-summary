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
- `ffmpeg / ffprobe / yt-dlp / FunASR / OCR` 依赖由镜像统一锁定。
- `app_data` 和模型缓存通过 volume 持久化。
- 构建默认使用国内镜像源：
  - `APT_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian`
  - `APT_SECURITY_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian-security`
  - `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`
  - `NPM_REGISTRY=https://registry.npmmirror.com`
- 这些值可以在 `.env` 里覆盖；重建指定服务时只会影响对应镜像。

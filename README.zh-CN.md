# 视频文案分析工具

[English](README.md) | 中文文档

<div align="center">

**🤖 Claude Skill** | AI 驱动的视频分析工具

[![Claude 4.5 Opus](https://img.shields.io/badge/测试环境-Claude%204.5%20Opus-blue)](https://claude.ai)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

> 🎬 一站式视频内容提取与文案分析工具。下载视频后优先提取字幕流，其次使用 faster-whisper 生成字幕，最后再用 PaddleOCR 兜底识别烧录字幕。

## ✨ 功能特性

| 阶段 | 功能 | 说明 |
|------|------|------|
| 1️⃣ | **视频下载** | 支持 B站/YouTube/抖音（yt-dlp + 专用下载器） |
| 2️⃣ | **智能字幕提取** | 三层优先级：字幕流 → faster-whisper → OCR 兜底 |
| 3️⃣ | **智能校正** | 基于上下文自动校正转录错误 |
| 4️⃣ | **三维度分析** | TextContent + Viral + Brainstorming |

## 🚀 快速开始

### 环境要求

```bash
# 1. yt-dlp（视频下载器）
pip install yt-dlp

# 2. FFmpeg（必须安装并添加到 PATH）
ffmpeg -version

# 3. Python 基础依赖
pip install pysrt python-dotenv

# 4. faster-whisper（主 ASR 方案）
pip install faster-whisper

# 5. PaddleOCR（用于烧录字幕识别）
pip install paddleocr==2.10.0 paddlepaddle

# 6. FunASR（历史备选方案）
pip install funasr modelscope

# 7. requests（抖音下载需要）
pip install requests
```

### 使用方法

这是一个 **Claude Skill**，专为 AI 代理设计。将其安装到 `.agent/skills/` 目录：

```bash
git clone https://github.com/ALBEDO-TABAI/video-copy-analyzer.git .agent/skills/video-copy-analyzer
```

然后与 Claude 对话使用：

> "分析这个视频：https://www.bilibili.com/video/BV1xxxxx"

## 🎯 智能字幕提取（三层优先级）

Skill 会自动选择最佳提取方案：

```
视频输入
    ↓
[1️⃣ 字幕流检测] ──→ 检测到字幕流 ──→ 直接提取（准确度最高）
    ↓ 未检测到
[2️⃣ 语音转录] ──→ faster-whisper ──→ 生成 SRT
    ↓ 未检测到
[3️⃣ 烧录字幕检测] ──→ PaddleOCR 采样帧识别 ──→ 检测到文字 ──→ 全视频 OCR 提取
    ↓
输出 SRT 字幕
```

### 提取方式对比

| 层级 | 方法 | 适用场景 | 准确度 | 速度 |
|------|------|---------|--------|------|
| **L1** | 字幕流提取 | 视频自带字幕流 | ⭐⭐⭐⭐⭐ | ⚡ 极快 |
| **L2** | faster-whisper | 无字幕流时的语音转字幕 | ⭐⭐⭐⭐ | 🚀 快 |
| **L3** | PaddleOCR 烧录识别 | 字幕烧录在画面中 | ⭐⭐⭐ | 🐢 慢 |

### 技术栈说明

- **字幕流提取**：有就优先用
  - 🎯 准确度最高：直接使用容器里的字幕时间轴
  - ⚡ 速度最快：无需 OCR 或 ASR 推理

- **faster-whisper**：主 ASR 引擎
  - 🎯 时间戳成熟：句段时间轴稳定，适合生成字幕
  - 💻 本地友好：CPU 和 Apple Silicon MPS 都可运行
  - 🧩 工程化简单：比外部云 ASR 更容易接入本地流程

- **PaddleOCR**：烧录字幕兜底
  - 🎯 适合画面中已烧录文字的情况
  - 📦 OCR 生态成熟
  - ⏱️ 因为要反复抽帧，整体会比 ASR 更慢

## 📊 三维度分析框架

### 1. TextContent Analysis（文本内容分析）
- 叙事结构拆解
- 修辞手法识别
- 关键词提取

### 2. Viral-Abstract-Script（病毒传播框架）
- **Viral-5D 诊断**：Hook / Emotion / 爆点 / CTA / 社交货币
- 风格定位
- 优化建议

### 3. Brainstorming（头脑风暴框架）
- 核心价值拆解
- 2-3 种创意方向探索
- 增量验证点

## 📁 项目结构

```
video-copy-analyzer/
├── SKILL.md                          # 核心技能说明
├── scripts/
│   ├── download_douyin.py            # 抖音视频下载（无水印）
│   ├── extract_subtitle_funasr.py    # 智能字幕提取（字幕流 + faster-whisper + PaddleOCR）
│   ├── extract_subtitle.py           # 基于 Whisper 的提取
│   ├── transcribe_audio.py           # 音频转录脚本
│   └── check_environment.py          # 环境检测脚本
└── references/
    └── analysis-frameworks.md        # 分析框架详解
```

## 🔧 配置说明

首次使用时，skill 会引导你设置默认输出目录：

- **选项 A**：使用默认目录 `~/video-analysis/`
- **选项 B**：每次手动指定
- **选项 C**：设置一个固定的自定义目录

## 📄 输出文件

分析完成后，你将获得：

| 文件 | 内容 |
|------|------|
| `{视频ID}.mp4` | 原始视频 |
| `{视频ID}.srt` | 原始字幕 |
| `{视频ID}_文字稿.md` | 校正后文字稿 |
| `{视频ID}_分析报告.md` | 三维度分析报告 |

## 🎯 支持环境

这是一个 **Claude Skill**，可在以下 AI 编程助手中使用：

| 环境 | 模型 | 状态 |
|------|------|------|
| **Antigravity** | Gemini 3 Pro | ✅ 支持 |
| **Cursor** | Claude 4.5 Opus | ✅ **已测试，推荐** |
| **Claude Code** | Claude 4.5 Opus | ✅ 支持 |
| **Windsurf** | 任意 Claude 模型 | ✅ 支持 |
| **Trae** | Claude 3.5/4 | ✅ 支持 |

> 💡 **最佳效果**：在 **Claude 4.5 Opus** 下测试，转录校正和三维度分析效果理想。

## 📝 许可证

MIT License

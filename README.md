# Video Copy Analyzer

[中文文档](README.zh-CN.md) | English

<div align="center">

**🤖 Claude Skill** | AI-Powered Video Analysis

[![Claude 4.5 Opus](https://img.shields.io/badge/Tested%20on-Claude%204.5%20Opus-blue)](https://claude.ai)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

> 🎬 One-stop video content extraction and copywriting analysis tool. Download videos, extract subtitle streams first, then fall back to faster-whisper audio transcription and PaddleOCR burned subtitle recognition.

## ✨ Features

| Stage | Function | Description |
|-------|----------|-------------|
| 1️⃣ | **Video Download** | Download from Bilibili/YouTube/Douyin (yt-dlp + custom downloader) |
| 2️⃣ | **Smart Subtitle Extraction** | Three-tier priority: Subtitle Stream → faster-whisper → OCR (PaddleOCR fallback) |
| 3️⃣ | **Smart Correction** | Context-based auto-correction of transcription errors |
| 4️⃣ | **Three-Dimensional Analysis** | TextContent + Viral + Brainstorming |

## 🚀 Quick Start

### Prerequisites

```bash
# 1. yt-dlp (video downloader)
pip install yt-dlp

# 2. FFmpeg (must be installed and in PATH)
ffmpeg -version

# 3. Python dependencies
pip install pysrt python-dotenv

# 4. faster-whisper (main ASR path)
pip install faster-whisper

# 5. PaddleOCR (for burned subtitle detection)
pip install paddleocr==2.10.0 paddlepaddle

# 6. Optional: FunASR (legacy alternative)
pip install funasr modelscope

# 7. requests (for Douyin download)
pip install requests
```

### Usage

This is a **Claude Skill** designed for AI agents. Install it in your `.agent/skills/` directory:

```bash
git clone https://github.com/ALBEDO-TABAI/video-copy-analyzer.git .agent/skills/video-copy-analyzer
```

Then use it with Claude:

> "Analyze this video: https://www.bilibili.com/video/BV1xxxxx"

## 🎯 Smart Subtitle Extraction (3-Tier Priority)

The skill automatically selects the best extraction method:

```
Video Input
    ↓
[1️⃣ Subtitle Stream] ──→ Detected ──→ Direct Extract (Highest Accuracy)
    ↓ Not detected
[2️⃣ Audio Transcription] ──→ faster-whisper ──→ Generated → Output SRT
    ↓ Not detected
[3️⃣ Burned Subtitle OCR] ──→ PaddleOCR Frame Sampling ──→ Detected ──→ Full Video OCR
    ↓
Output SRT Subtitles
```

### Extraction Methods Comparison

| Tier | Method | Use Case | Accuracy | Speed |
|------|--------|----------|----------|-------|
| **L1** | Subtitle Stream Extract | Video has subtitle stream | ⭐⭐⭐⭐⭐ | ⚡ Fastest |
| **L2** | faster-whisper | No subtitle stream, speech-driven subtitle generation | ⭐⭐⭐⭐ | 🚀 Fast |
| **L3** | PaddleOCR | Subtitles burned into video | ⭐⭐⭐ | 🐢 Slow |

### Tech Stack

- **Subtitle Stream Extract**: Best source when present
  - 🎯 Highest accuracy: Uses the container's own subtitle timing
  - ⚡ Fastest: No OCR or ASR inference required

- **faster-whisper**: Main ASR engine
  - 🎯 Mature timestamps: Stable segment timing for subtitle generation
  - 💻 Good local performance: Works well on CPU and Apple Silicon MPS
  - 🧩 Simple deployment: Easier than full cloud ASR integration

- **PaddleOCR**: OCR fallback for burned subtitles
  - 🎯 Useful when text is already on screen
  - 📦 Mature OCR ecosystem
  - ⏱️ Slower than ASR because it needs repeated frame sampling

## �📊 Three-Dimensional Analysis Framework

### 1. TextContent Analysis
- Narrative structure breakdown
- Rhetorical device identification
- Keyword extraction

### 2. Viral-Abstract-Script Framework
- **Viral-5D Diagnosis**: Hook / Emotion / Peaks / CTA / Social Currency
- Style positioning
- Optimization suggestions

### 3. Brainstorming Framework
- Core value decomposition
- 2-3 creative direction exploration
- Incremental verification points

## 📁 Project Structure

```
video-copy-analyzer/
├── SKILL.md                          # Core skill instructions
├── scripts/
│   ├── download_douyin.py            # Douyin video downloader (watermark-free)
│   ├── extract_subtitle_funasr.py    # Smart subtitle extraction (stream + faster-whisper + PaddleOCR)
│   ├── extract_subtitle.py           # Whisper-based extraction
│   ├── transcribe_audio.py           # Audio transcription script
│   └── check_environment.py          # Environment verification
└── references/
    └── analysis-frameworks.md        # Analysis framework details
```

## 🔧 Configuration

On first use, the skill will prompt you to set a default output directory:

- **Option A**: Use default `~/video-analysis/`
- **Option B**: Specify each time
- **Option C**: Set a fixed custom directory

## 📄 Output Files

After analysis, you'll receive:

| File | Content |
|------|---------|
| `{video_id}.mp4` | Original video |
| `{video_id}.srt` | Raw subtitles |
| `{video_id}_transcript.md` / `{video_id}_文字稿.md` | Corrected transcript |
| `{video_id}_analysis.md` / `{video_id}_分析报告.md` | Three-dimensional analysis report |

## 🎯 Supported Environments

This is a **Claude Skill** that works with AI coding assistants:

| Environment | Model | Status |
|-------------|-------|--------|
| **Antigravity** | Gemini 3 Pro | ✅ Supported |
| **Cursor** | Claude 4.5 Opus | ✅ **Tested & Recommended** |
| **Claude Code** | Claude 4.5 Opus | ✅ Supported |
| **Windsurf** | Any Claude model | ✅ Supported |
| **Trae** | Claude 3.5/4 | ✅ Supported |

> 💡 **Best Performance**: Tested with **Claude 4.5 Opus**, achieving optimal results in transcription correction and three-dimensional analysis.

## 📝 License

MIT License

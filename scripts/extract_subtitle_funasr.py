#!/usr/bin/env python3
"""
智能字幕提取脚本 - 字幕流 + faster-whisper + PaddleOCR 版本
流程：字幕流提取 → faster-whisper 语音转录 → 烧录字幕 OCR 兜底

技术栈：
- 字幕流提取: ffprobe / ffmpeg
- faster-whisper: 主语音转录方案
- PaddleOCR: 烧录字幕识别兜底方案
"""

import subprocess
import sys
import os
import re
import tempfile
import time
from pathlib import Path
import json
from difflib import SequenceMatcher
from typing import Optional, Union


# ============================================================
# L0: 历史 B站 API 字幕获取（默认流程不使用）
# ============================================================

def extract_bvid(video_url_or_path: str) -> str:
    """从 URL 或文件名中提取 B站 BV 号"""
    # 匹配 BV 号模式（BV + 10位字母数字）
    match = re.search(r'(BV[a-zA-Z0-9]{10})', video_url_or_path)
    if match:
        return match.group(1)
    return ""


def get_bilibili_subtitle(bvid: str, output_srt: str) -> bool:
    """
    通过 B站 API 获取字幕
    自动从浏览器读取 cookies，无需手动配置

    优先级: yt-dlp cookies > browser_cookie3 > 配置文件/环境变量
    """
    # 调用独立的字幕获取脚本
    script_dir = os.path.dirname(os.path.abspath(__file__))
    fetch_script = os.path.join(script_dir, "fetch_bilibili_subtitle.py")

    if os.path.exists(fetch_script):
        try:
            cmd = [sys.executable, fetch_script, bvid, output_srt]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            print(result.stdout)
            if result.stderr:
                print(result.stderr)

            if result.returncode == 0 and os.path.exists(output_srt):
                # 检查文件是否有实际内容
                if os.path.getsize(output_srt) > 10:
                    return True
            return False
        except subprocess.TimeoutExpired:
            print("   ⚠️ 字幕获取超时")
            return False
        except Exception as e:
            print(f"   ⚠️ 调用字幕获取脚本失败: {e}")
            return False
    else:
        print(f"   ⚠️ 未找到 fetch_bilibili_subtitle.py 脚本")
        # 回退到简单的无 cookies 尝试
        return _simple_bilibili_fetch(bvid, output_srt)


def _simple_bilibili_fetch(bvid: str, output_srt: str) -> bool:
    """简单的 B站字幕获取（无 cookies，通常会失败但不影响流程）"""
    try:
        import requests
    except ImportError:
        return False

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.bilibili.com",
    }

    try:
        resp = requests.get(
            f"https://api.bilibili.com/x/player/pagelist?bvid={bvid}",
            headers=headers, timeout=10
        )
        data = resp.json()
        if data.get("code") != 0 or not data.get("data"):
            return False

        cid = data["data"][0]["cid"]
        resp = requests.get(
            f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
            headers=headers, timeout=10
        )
        aid = resp.json()["data"]["aid"]

        resp = requests.get(
            f"https://api.bilibili.com/x/player/wbi/v2?aid={aid}&cid={cid}",
            headers=headers, timeout=10
        )
        subtitles = resp.json().get("data", {}).get("subtitle", {}).get("subtitles", [])

        if not subtitles:
            return False

        sub_url = subtitles[0].get("subtitle_url", "")
        if sub_url.startswith("//"):
            sub_url = "https:" + sub_url

        resp = requests.get(sub_url, headers=headers, timeout=10)
        body = resp.json().get("body", [])

        if not body:
            return False

        with open(output_srt, 'w', encoding='utf-8') as f:
            for i, item in enumerate(body, 1):
                start = format_timestamp(item.get("from", 0))
                end = format_timestamp(item.get("to", 0))
                content = item.get("content", "").strip()
                if content:
                    f.write(f"{i}\n{start} --> {end}\n{content}\n\n")

        return True
    except Exception:
        return False


# ============================================================
# L1: 内嵌字幕检测
# ============================================================

def check_embedded_subtitle(video_path: str) -> tuple[bool, str]:
    """
    检查视频是否包含内嵌字幕流
    返回: (是否有内嵌字幕, 字幕文件路径或错误信息)
    """
    try:
        cmd = [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_streams", video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)

        streams = data.get("streams", [])
        subtitle_streams = [s for s in streams if s.get("codec_type") == "subtitle"]

        if subtitle_streams:
            output_srt = video_path.rsplit(".", 1)[0] + "_embedded.srt"
            cmd = [
                "ffmpeg", "-y", "-i", video_path,
                "-map", f"0:s:0", output_srt
            ]
            subprocess.run(cmd, capture_output=True, check=True)
            return True, output_srt
        else:
            return False, "无内嵌字幕流"
    except Exception as e:
        return False, f"检测失败: {e}"


# ============================================================
# L2: 烧录字幕检测与提取 (PaddleOCR)
# ============================================================

SUBTITLE_CROP_TOP_RATIO = 0.68
SUBTITLE_CROP_HEIGHT_RATIO = 0.28
OCR_SAMPLE_INTERVAL_SECONDS = 0.25
OCR_MIN_CONFIDENCE = 0.55
OCR_SIMILARITY_THRESHOLD = 0.84
OCR_BLANK_TOLERANCE_FRAMES = 2
OCR_PROGRESS_LOG_EVERY_FRAMES = 20


def capture_frame(video_path: str, timestamp: str = "00:00:05") -> str:
    """截取视频指定时间的原始帧"""
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            frame_path = tmp.name

        cmd = [
            "ffmpeg", "-y", "-ss", timestamp, "-i", video_path,
            "-vframes", "1", "-q:v", "2", frame_path
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return frame_path
    except Exception as e:
        return ""


def _format_elapsed(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    remain = seconds % 60
    return f"{minutes}m {remain:.1f}s"


def _print_stage_timing(stage: str, started_at: float, extra: str = "") -> None:
    elapsed = _format_elapsed(time.perf_counter() - started_at)
    suffix = f" | {extra}" if extra else ""
    print(f"   ⏱️ {stage}: {elapsed}{suffix}")


def capture_subtitle_frame(video_path: str, timestamp_seconds: float) -> str:
    """截取底部字幕区域，并做轻量预处理后输出图片"""
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            frame_path = tmp.name

        timestamp = format_timestamp(timestamp_seconds).replace(",", ".")
        vf = (
            f"crop=w=iw:h=ih*{SUBTITLE_CROP_HEIGHT_RATIO}:x=0:y=ih*{SUBTITLE_CROP_TOP_RATIO},"
            "scale=iw*2:ih*2:flags=lanczos,"
            "format=gray,"
            "eq=contrast=1.35:brightness=0.03"
        )
        cmd = [
            "ffmpeg", "-y", "-ss", timestamp, "-i", video_path,
            "-vf", vf,
            "-frames:v", "1",
            frame_path
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return frame_path
    except Exception:
        return ""


def _format_time_hms(seconds: int) -> str:
    """将秒数格式化为 HH:MM:SS 格式（用于 ffmpeg 时间戳）"""
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def get_video_duration(video_path: str) -> float:
    """获取视频时长（秒）"""
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(result.stdout.strip())


def _normalize_subtitle_text(text: str) -> str:
    text = re.sub(r"\s+", "", text or "")
    text = re.sub(r"[|¦_~`·•▪◦]+", "", text)
    text = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9%:：，。！？、,.!?“”\"'()（）+-]", "", text)
    return text.strip()


def _subtitle_text_similarity(text_a: str, text_b: str) -> float:
    normalized_a = _normalize_subtitle_text(text_a)
    normalized_b = _normalize_subtitle_text(text_b)
    if not normalized_a or not normalized_b:
        return 0.0
    if normalized_a == normalized_b:
        return 1.0
    return SequenceMatcher(None, normalized_a, normalized_b).ratio()


def _create_paddle_ocr():
    from paddleocr import PaddleOCR

    return PaddleOCR(
        use_angle_cls=True,
        lang="ch",
        show_log=False,
        use_gpu=False,
    )


def _extract_ocr_text_lines(result: Optional[Union[tuple, list]]) -> list[dict]:
    """从 PaddleOCR 结果中筛选更像字幕的文本行"""
    if not result or not result[0]:
        return []

    lines = []
    for line in result[0]:
        if not line or len(line) < 2:
            continue
        points = line[0]
        text_info = line[1]
        if not isinstance(text_info, (list, tuple)) or len(text_info) < 2:
            continue
        text = str(text_info[0]).strip()
        confidence = text_info[1]
        try:
            conf = float(confidence)
        except (TypeError, ValueError):
            conf = 0.0
        if conf < OCR_MIN_CONFIDENCE or not text:
            continue
        if not isinstance(points, (list, tuple)) or len(points) < 4:
            continue
        xs = [point[0] for point in points if isinstance(point, (list, tuple)) and len(point) >= 2]
        ys = [point[1] for point in points if isinstance(point, (list, tuple)) and len(point) >= 2]
        if not xs or not ys:
            continue

        width = max(xs) - min(xs)
        height = max(ys) - min(ys)
        if width <= 0 or height <= 0:
            continue

        normalized = _normalize_subtitle_text(text)
        if len(normalized) < 2:
            continue

        # 字幕通常是横向、较宽、较矮的文本框。
        if width < height * 1.8:
            continue

        lines.append({
            "text": text,
            "normalized": normalized,
            "confidence": conf,
            "left": min(xs),
            "top": min(ys),
            "width": width,
            "height": height,
        })

    lines.sort(key=lambda item: (item["top"], item["left"]))
    return lines


def _join_subtitle_lines(lines: list[dict]) -> str:
    texts = [line["text"] for line in lines if line.get("text")]
    return re.sub(r"\s+", " ", " ".join(texts)).strip()


def _looks_like_subtitle_text(text: str) -> bool:
    normalized = _normalize_subtitle_text(text)
    if len(normalized) < 4:
        return False
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", normalized))
    latin_count = len(re.findall(r"[A-Za-z]", normalized))
    digit_count = len(re.findall(r"\d", normalized))
    return cjk_count + latin_count >= 4 or (cjk_count >= 2 and digit_count >= 1)


def check_burned_subtitle(video_path: str, duration: Optional[float] = None) -> bool:
    """多点采样检测是否存在烧录字幕"""
    try:
        stage_started = time.perf_counter()
        print("   初始化 PaddleOCR 检测器...")
        ocr_init_started = time.perf_counter()
        ocr = _create_paddle_ocr()
        _print_stage_timing("PaddleOCR 初始化完成", ocr_init_started)
        duration = duration if duration is not None else get_video_duration(video_path)
        if duration <= 1:
            return False

        sample_points = []
        candidate_offsets = [0.1, 0.22, 0.36, 0.52, 0.7, 0.84]
        for ratio in candidate_offsets:
            sample_time = max(0.0, min(duration - 0.1, duration * ratio))
            sample_points.append(round(sample_time, 3))

        print(
            "   抽样检测烧录字幕: "
            f"视频时长 {duration:.2f}s, 抽样 {len(sample_points)} 帧, 采样点 {sample_points}"
        )
        positive_frames = 0
        for index, sample_time in enumerate(sample_points, start=1):
            sample_started = time.perf_counter()
            frame_path = capture_subtitle_frame(video_path, sample_time)
            if not frame_path:
                print(f"   [{index}/{len(sample_points)}] {sample_time:.2f}s 截帧失败")
                continue
            try:
                result = ocr.ocr(frame_path, cls=True)
                lines = _extract_ocr_text_lines(result)
                text = _join_subtitle_lines(lines)
                if lines and _looks_like_subtitle_text(text):
                    positive_frames += 1
                    print(
                        f"   [{index}/{len(sample_points)}] {sample_time:.2f}s 命中字幕 "
                        f"(lines={len(lines)}, text={text[:40]!r})"
                    )
                else:
                    print(f"   [{index}/{len(sample_points)}] {sample_time:.2f}s 未命中字幕")
            finally:
                if os.path.exists(frame_path):
                    os.unlink(frame_path)
            _print_stage_timing(f"抽样帧 {index} 完成", sample_started)

        _print_stage_timing(
            "烧录字幕检测完成",
            stage_started,
            f"命中 {positive_frames}/{len(sample_points)} 帧"
        )
        return positive_frames >= 2
        return False
    except ImportError:
        print("⚠️ PaddleOCR 未安装，跳过烧录字幕检测")
        print("   安装命令: pip install paddleocr==2.10.0 paddlepaddle")
        return False
    except Exception as e:
        print(f"⚠️ OCR 检测失败: {e}")
        return False


def extract_burned_subtitle_ocr(video_path: str, output_srt: str) -> bool:
    """使用 PaddleOCR 提取烧录字幕"""
    try:
        print("🔍 使用 PaddleOCR 提取烧录字幕...")
        stage_started = time.perf_counter()
        duration = get_video_duration(video_path)

        print("   初始化 PaddleOCR 识别器...")
        ocr_init_started = time.perf_counter()
        ocr = _create_paddle_ocr()
        _print_stage_timing("PaddleOCR 初始化完成", ocr_init_started)

        subtitles = []
        current_subtitle = None
        blank_streak = 0
        sample_interval = OCR_SAMPLE_INTERVAL_SECONDS
        frame_count = max(1, int(duration / sample_interval) + 1)
        progress_every = max(1, min(OCR_PROGRESS_LOG_EVERY_FRAMES, frame_count))
        subtitle_hit_frames = 0
        frame_failures = 0

        print(
            "   OCR 参数: "
            f"视频时长 {duration:.2f}s, 抽帧间隔 {sample_interval:.2f}s, "
            f"预计处理 {frame_count} 帧"
        )

        for frame_index in range(frame_count):
            t = min(duration, round(frame_index * sample_interval, 3))
            frame_started = time.perf_counter()
            should_log_progress = (
                frame_index == 0
                or frame_index == frame_count - 1
                or (frame_index + 1) % progress_every == 0
            )
            frame_path = capture_subtitle_frame(video_path, t)
            if not frame_path:
                frame_failures += 1
                lines = []
                text = ""
            else:
                try:
                    result = ocr.ocr(frame_path, cls=True)
                    lines = _extract_ocr_text_lines(result)
                    text = _join_subtitle_lines(lines)
                finally:
                    if os.path.exists(frame_path):
                        os.unlink(frame_path)

            if lines and _looks_like_subtitle_text(text):
                subtitle_hit_frames += 1
                blank_streak = 0
                if current_subtitle is None:
                    current_subtitle = {
                        "start": t,
                        "end": min(duration, t + sample_interval),
                        "text": text,
                    }
                else:
                    similarity = _subtitle_text_similarity(current_subtitle["text"], text)
                    if similarity >= OCR_SIMILARITY_THRESHOLD:
                        current_subtitle["end"] = min(duration, t + sample_interval)
                        if len(_normalize_subtitle_text(text)) > len(_normalize_subtitle_text(current_subtitle["text"])):
                            current_subtitle["text"] = text
                    else:
                        subtitles.append(current_subtitle)
                        current_subtitle = {
                            "start": t,
                            "end": min(duration, t + sample_interval),
                            "text": text,
                        }
            elif current_subtitle is not None:
                blank_streak += 1
                if blank_streak <= OCR_BLANK_TOLERANCE_FRAMES:
                    current_subtitle["end"] = min(duration, t + sample_interval)
                else:
                    subtitles.append(current_subtitle)
                    current_subtitle = None
                    blank_streak = 0

            if should_log_progress:
                elapsed = time.perf_counter() - stage_started
                processed = frame_index + 1
                avg_per_frame = elapsed / processed if processed else 0.0
                remaining = max(0, frame_count - processed)
                eta = remaining * avg_per_frame
                active_text = current_subtitle["text"][:24] if current_subtitle else ""
                print(
                    f"   进度 {processed}/{frame_count} | t={t:.2f}s | "
                    f"已命中 {subtitle_hit_frames} 帧 | "
                    f"暂存字幕 {len(subtitles)} 条 | "
                    f"当前片段 {'有' if current_subtitle else '无'}"
                    f"{f'({active_text!r})' if active_text else ''} | "
                    f"平均 {avg_per_frame:.2f}s/帧 | ETA {_format_elapsed(eta)}"
                )
                _print_stage_timing("最近一帧耗时", frame_started)

        if current_subtitle is not None:
            subtitles.append(current_subtitle)

        merge_started = time.perf_counter()
        merged_subtitles = []
        for subtitle in subtitles:
            text = subtitle["text"].strip()
            if not text:
                continue
            if merged_subtitles:
                previous = merged_subtitles[-1]
                similarity = _subtitle_text_similarity(previous["text"], text)
                gap = subtitle["start"] - previous["end"]
                if similarity >= OCR_SIMILARITY_THRESHOLD and gap <= sample_interval * 2:
                    previous["end"] = max(previous["end"], subtitle["end"])
                    if len(_normalize_subtitle_text(text)) > len(_normalize_subtitle_text(previous["text"])):
                        previous["text"] = text
                    continue
            merged_subtitles.append(subtitle)
        _print_stage_timing(
            "字幕片段合并完成",
            merge_started,
            f"原始 {len(subtitles)} 条, 合并后 {len(merged_subtitles)} 条"
        )

        # 写入 SRT 文件
        write_started = time.perf_counter()
        with open(output_srt, 'w', encoding='utf-8') as f:
            subtitle_count = 0
            for sub in merged_subtitles:
                text = sub["text"].strip()
                if not text:
                    continue
                start = max(0.0, float(sub["start"]))
                end = max(start + 0.05, float(sub["end"]))
                subtitle_count += 1
                f.write(f"{subtitle_count}\n")
                f.write(f"{format_timestamp(start)} --> {format_timestamp(end)}\n")
                f.write(f"{text}\n\n")
        _print_stage_timing("SRT 写入完成", write_started, output_srt)

        _print_stage_timing(
            "OCR 提取完成",
            stage_started,
            f"输出 {subtitle_count} 条字幕, 命中 {subtitle_hit_frames} 帧, 截帧失败 {frame_failures} 次"
        )
        print(f"✅ OCR 提取完成: {subtitle_count} 条字幕")
        return subtitle_count > 0

    except Exception as e:
        print(f"❌ OCR 提取失败: {e}")
        return False


# ============================================================
# L3: faster-whisper / 历史 FunASR
# ============================================================

def extract_audio(video_path: str, audio_path: str) -> bool:
    """从视频中提取音频"""
    try:
        cmd = [
            "ffmpeg", "-y", "-i", video_path,
            "-vn", "-acodec", "pcm_s16le",
            "-ar", "16000", "-ac", "1",
            audio_path
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ 音频提取失败: {e}")
        return False


def format_timestamp(seconds: float) -> str:
    """格式化时间戳为 SRT 格式"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _split_text_by_punctuation(text: str, timestamps: list) -> list:
    """
    按标点符号切分带字级时间戳的文本为自然句
    timestamps: [[start_ms, end_ms], ...] 每个字/词的时间戳
    返回: [{'text': str, 'start_ms': int, 'end_ms': int}, ...]
    """
    # 句末标点
    sentence_endings = set('。！？!?；;…')
    # 次级切分标点（逗号等，仅在句子过长时切）
    clause_breaks = set('，,、')

    sentences = []
    current_chars = []
    current_start_idx = 0
    ts_len = len(timestamps)
    text_len = len(text)

    for char_idx, char in enumerate(text):
        current_chars.append(char)

        # 映射字符位置到时间戳位置
        ts_idx = min(int(char_idx / text_len * ts_len), ts_len - 1) if ts_len > 0 else 0

        is_end = char in sentence_endings
        is_clause = char in clause_breaks and len(current_chars) > 25  # 逗号切分仅在 >25 字时
        is_last = char_idx == text_len - 1

        if is_end or is_clause or is_last:
            sent_text = ''.join(current_chars).strip()
            if sent_text:
                start_ts_idx = min(int(current_start_idx / text_len * ts_len), ts_len - 1) if ts_len > 0 else 0
                end_ts_idx = ts_idx

                start_ms = timestamps[start_ts_idx][0] if ts_len > 0 else 0
                end_ms = timestamps[end_ts_idx][1] if ts_len > 0 else 0

                sentences.append({
                    'text': sent_text,
                    'start_ms': start_ms,
                    'end_ms': end_ms,
                })

            current_chars = []
            current_start_idx = char_idx + 1

    return sentences


def _detect_whisper_device() -> tuple[str, str, str]:
    """
    为 faster-whisper 选择可用设备。

    注意：faster-whisper 基于 ctranslate2，在 macOS / Apple Silicon 上
    目前不支持 `mps`，所以这里明确回退到 CPU，避免误判后直接失败。
    """
    try:
        import platform

        machine = platform.machine().lower()
        system = platform.system().lower()
        if system == "darwin" and machine in {"arm64", "aarch64"}:
            return "cpu", "int8", "Apple Silicon 检测到 MPS，但 faster-whisper 当前不支持 MPS，已回退到 CPU"
    except Exception:
        pass

    try:
        import torch

        if torch.cuda.is_available():
            return "cuda", "float16", "检测到 CUDA，可使用 GPU 推理"
    except Exception:
        pass
    return "cpu", "int8", "未检测到可用 GPU，使用 CPU 推理"


def _write_srt_segments(segments: list[dict], output_srt: str) -> int:
    subtitle_count = 0
    with open(output_srt, 'w', encoding='utf-8') as f:
        for segment in segments:
            text = str(segment.get("text", "")).strip()
            if not text:
                continue
            start = max(0.0, float(segment.get("start", 0.0)))
            end = max(start + 0.05, float(segment.get("end", start + 0.05)))
            subtitle_count += 1
            f.write(f"{subtitle_count}\n")
            f.write(f"{format_timestamp(start)} --> {format_timestamp(end)}\n")
            f.write(f"{text}\n\n")
    return subtitle_count


def extract_with_faster_whisper(video_path: str, output_srt: str) -> bool:
    """使用 faster-whisper 生成带时间戳的 SRT。"""
    try:
        from faster_whisper import WhisperModel

        print("🎤 使用 faster-whisper 进行语音转录...")
        device, compute_type, device_message = _detect_whisper_device()
        print(f"   设备: {device}")
        print(f"   精度: {compute_type}")
        print("   模型: small")
        print(f"   说明: {device_message}")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            audio_path = tmp.name

        extract_started = time.perf_counter()
        if not extract_audio(video_path, audio_path):
            return False
        _print_stage_timing("音频提取完成", extract_started, audio_path)

        model_init_started = time.perf_counter()
        model = WhisperModel("small", device=device, compute_type=compute_type)
        _print_stage_timing("faster-whisper 初始化完成", model_init_started)

        transcribe_started = time.perf_counter()
        segments_iter, info = model.transcribe(
            audio_path,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350},
            beam_size=5,
            word_timestamps=False,
            language="zh",
        )
        print(
            "   转录参数: "
            f"language={info.language}, probability={info.language_probability:.3f}, "
            f"duration={info.duration:.2f}s"
        )

        segments = []
        for segment in segments_iter:
            text = str(segment.text).strip()
            if not text:
                continue
            segments.append(
                {
                    "start": float(segment.start),
                    "end": float(segment.end),
                    "text": text,
                }
            )
        _print_stage_timing("faster-whisper 转录完成", transcribe_started, f"原始 {len(segments)} 段")

        write_started = time.perf_counter()
        subtitle_count = _write_srt_segments(segments, output_srt)
        _print_stage_timing("SRT 写入完成", write_started, output_srt)

        print(f"✅ faster-whisper 转录完成: {subtitle_count} 条字幕")
        return subtitle_count > 0

    except ImportError as exc:
        print(f"❌ faster-whisper 导入失败: {exc}")
        print("   如未安装，请执行: ./.venv/bin/pip install faster-whisper")
        return False
    except ValueError as exc:
        message = str(exc)
        if "unsupported device" in message:
            print(f"❌ faster-whisper 设备不支持: {message}")
            print("   当前环境将回退到 CPU，请确认日志里的设备选择是否为 cpu")
            return False
        print(f"❌ faster-whisper 转录失败: {exc}")
        import traceback
        traceback.print_exc()
        return False
    except Exception as e:
        print(f"❌ faster-whisper 转录失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        try:
            if 'audio_path' in locals() and os.path.exists(audio_path):
                os.unlink(audio_path)
        except Exception:
            pass


def extract_with_funasr(video_path: str, output_srt: str) -> bool:
    """
    使用 FunASR 进行语音转录
    配合 VAD 分段模型 + 标点模型，正确处理长音频

    调用方式参照 FunASR 官方 demo:
    https://github.com/modelscope/FunASR/blob/main/examples/industrial_data_pretraining/paraformer/demo.py
    """
    try:
        from funasr import AutoModel

        print("🎤 使用 FunASR 进行语音转录...")
        print("   ASR 模型: paraformer-zh (含 VAD + 标点)")
        print("   ⚠️ 首次运行需下载约 2-3GB 模型文件，请耐心等待")

        # 提取音频
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            audio_path = tmp.name

        if not extract_audio(video_path, audio_path):
            return False

        # 加载 FunASR 模型（官方推荐的短名称 + VAD + 标点）
        model = AutoModel(
            model="paraformer-zh",
            vad_model="fsmn-vad",
            vad_kwargs={"max_single_segment_time": 60000},
            punc_model="ct-punc",
            disable_update=True,
        )

        # 转录（VAD 自动分段，标点自动恢复，cache={} 是官方推荐参数）
        result = model.generate(
            input=audio_path,
            batch_size_s=300,
            cache={},
        )

        # 生成 SRT
        subtitle_count = 0
        with open(output_srt, 'w', encoding='utf-8') as f:
            for res in result:
                text = res.get('text', '').strip()
                timestamps = res.get('timestamp', [])
                sentence_info = res.get('sentence_info', [])

                if sentence_info:
                    # 方案A: 使用句级时间戳（最佳，如果模型返回了）
                    for sent in sentence_info:
                        sent_text = sent.get('text', '').strip()
                        if sent_text:
                            subtitle_count += 1
                            start = format_timestamp(sent.get('start', 0) / 1000)
                            end = format_timestamp(sent.get('end', 0) / 1000)
                            f.write(f"{subtitle_count}\n{start} --> {end}\n{sent_text}\n\n")

                elif timestamps and text:
                    # 方案B: 按标点符号切分 + 字级时间戳映射
                    sentences = _split_text_by_punctuation(text, timestamps)
                    for sent in sentences:
                        subtitle_count += 1
                        start = format_timestamp(sent['start_ms'] / 1000)
                        end = format_timestamp(sent['end_ms'] / 1000)
                        f.write(f"{subtitle_count}\n{start} --> {end}\n{sent['text']}\n\n")

                elif text:
                    # 方案C: 无时间戳，仅输出文本
                    subtitle_count += 1
                    f.write(f"{subtitle_count}\n00:00:00,000 --> 00:00:00,000\n{text}\n\n")

        # 清理临时文件
        os.unlink(audio_path)

        print(f"✅ FunASR 转录完成: {subtitle_count} 条字幕")
        return subtitle_count > 0

    except ImportError:
        print("❌ FunASR 未安装")
        print("   安装命令: pip install funasr modelscope torchaudio")
        return False
    except Exception as e:
        print(f"❌ FunASR 转录失败: {e}")
        import traceback
        traceback.print_exc()
        return False


# ============================================================
# 主流程
# ============================================================

def smart_subtitle_extraction(video_path: str, output_srt: str, video_url: str = "") -> tuple[bool, str]:
    """
    智能字幕提取主函数
    流程: 字幕流提取 → faster-whisper 语音转录 → 烧录字幕 OCR 兜底

    返回: (是否成功, 使用的模式)
    """
    print("=" * 50)
    print("🎬 智能字幕提取 (字幕流 + faster-whisper + PaddleOCR)")
    print("=" * 50)
    print(f"视频: {video_path}")
    print()

    # 步骤1: 检查字幕流
    print("步骤 1/3: 检查字幕流...")
    has_embedded, result = check_embedded_subtitle(video_path)
    if has_embedded:
        print(f"✅ 发现字幕流，已提取: {result}")
        if result != output_srt:
            import shutil
            shutil.copy(result, output_srt)
        return True, "embedded"
    else:
        print(f"⚠️ {result}")

    # 步骤2: faster-whisper 主转录
    print("\n步骤 2/3: 使用 faster-whisper 语音转录...")
    if extract_with_faster_whisper(video_path, output_srt):
        return True, "faster_whisper"

    # 步骤3: PaddleOCR 兜底
    print("\n步骤 3/3: 检测并提取烧录字幕 (PaddleOCR)...")
    try:
        duration = get_video_duration(video_path)
    except Exception:
        duration = None

    has_burned = check_burned_subtitle(video_path, duration)
    if has_burned:
        print("✅ 检测到烧录字幕，使用 PaddleOCR 提取...")
        if extract_burned_subtitle_ocr(video_path, output_srt):
            return True, "ocr"
    else:
        print("⚠️ 未检测到烧录字幕")

    return False, "failed"


def main():
    if len(sys.argv) < 3:
        print("用法: python extract_subtitle_funasr.py <视频路径> <输出SRT路径> [视频URL]")
        print()
        print("参数说明:")
        print("  视频路径  - 本地视频文件路径")
        print("  输出SRT   - 输出的 SRT 字幕文件路径")
        print("  视频URL   - 可选，原始视频URL（用于B站API字幕获取）")
        sys.exit(1)

    video_path = sys.argv[1]
    output_srt = sys.argv[2]
    video_url = sys.argv[3] if len(sys.argv) > 3 else ""

    if not os.path.exists(video_path):
        print(f"❌ 视频文件不存在: {video_path}")
        sys.exit(1)

    success, mode = smart_subtitle_extraction(video_path, output_srt, video_url)

    if success:
        print(f"\n✅ 字幕提取成功！")
        print(f"   模式: {mode}")
        print(f"   输出: {output_srt}")
        sys.exit(0)
    else:
        print(f"\n❌ 字幕提取失败")
        sys.exit(1)


if __name__ == "__main__":
    main()

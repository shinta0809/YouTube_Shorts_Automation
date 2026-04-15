import os
from typing import Any

from moviepy import AudioFileClip, ColorClip, CompositeVideoClip, TextClip, VideoFileClip, concatenate_videoclips
from PIL import ImageFont


class VideoEngine:
    WIDTH = 1080
    HEIGHT = 1920

    def __init__(self):
        self.default_font_path = "assets/fonts/Pretendard-SemiBold.otf"
        self.output_dir = "outputs"

        if not os.path.exists(self.default_font_path):
            print(f"Warning: Font not found at {self.default_font_path}. Using Arial fallback.")
            self.default_font_path = "Arial"

        os.makedirs(self.output_dir, exist_ok=True)

    def create_shorts(
        self,
        video_path: str | list[str],
        audio_path: str,
        subtitle_segments: list[dict[str, Any]],
        subtitle_settings: dict[str, Any],
        output_filename: str = "final_shorts.mp4",
    ) -> str:
        """배경 영상, TTS 음성, 확정 자막으로 최종 쇼츠를 생성합니다."""
        audio = AudioFileClip(audio_path)
        duration = min(audio.duration, 60)

        video = self._prepare_backgrounds(video_path, subtitle_segments, duration)
        subtitle_clips = self._build_subtitle_clips(subtitle_segments, subtitle_settings)

        final_video = CompositeVideoClip([video, *subtitle_clips]).with_audio(audio.subclipped(0, duration))

        save_path = os.path.join(self.output_dir, output_filename)
        final_video.write_videofile(
            save_path,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            threads=4,
            logger=None,
        )
        return save_path

    def create_preview_image(
        self,
        subtitle_segments: list[dict[str, Any]],
        subtitle_settings: dict[str, Any],
        output_filename: str = "subtitle_preview.png",
    ) -> str:
        """정적인 샘플 이미지 기반 자막 검수용 미리보기를 생성합니다."""
        background = ColorClip(size=(self.WIDTH, self.HEIGHT), color=(236, 232, 225)).with_duration(1)
        accent = ColorClip(size=(self.WIDTH - 120, 420), color=(210, 206, 198)).with_opacity(0.9).with_duration(1)
        accent = accent.with_position(("center", 180))

        preview_segments = subtitle_segments[:1] if subtitle_segments else []
        subtitle_clips = self._build_subtitle_clips(preview_segments, subtitle_settings, clip_duration=1)
        preview = CompositeVideoClip([background, accent, *subtitle_clips], size=(self.WIDTH, self.HEIGHT))

        save_path = os.path.join(self.output_dir, output_filename)
        preview.save_frame(save_path, t=0)
        return save_path

    def create_slide_preview_image(
        self,
        subtitle_segment: dict[str, Any],
        subtitle_settings: dict[str, Any],
        output_filename: str = "subtitle_slide_preview.png",
    ) -> str:
        """단일 씬 자막을 9:16 샘플 이미지 위에 렌더링합니다."""
        background = ColorClip(size=(self.WIDTH, self.HEIGHT), color=(236, 232, 225)).with_duration(1)
        accent = ColorClip(size=(self.WIDTH - 120, 420), color=(210, 206, 198)).with_opacity(0.9).with_duration(1)
        accent = accent.with_position(("center", 180))

        slide_clip = self._build_subtitle_clips([subtitle_segment], subtitle_settings, clip_duration=1)
        preview = CompositeVideoClip([background, accent, *slide_clip], size=(self.WIDTH, self.HEIGHT))

        save_path = os.path.join(self.output_dir, output_filename)
        preview.save_frame(save_path, t=0)
        return save_path

    def get_audio_duration(self, audio_path: str) -> float:
        audio = AudioFileClip(audio_path)
        return min(audio.duration, 60)

    def get_segments_duration(self, subtitle_segments: list[dict[str, Any]]) -> float:
        if not subtitle_segments:
            return 1.0
        end_times = [float(segment.get("end", 0)) for segment in subtitle_segments]
        return max(1.0, min(60.0, max(end_times)))

    def scale_segments_to_duration(
        self,
        subtitle_segments: list[dict[str, Any]],
        target_duration: float,
    ) -> list[dict[str, Any]]:
        current_duration = self.get_segments_duration(subtitle_segments)
        if current_duration <= 0:
            return subtitle_segments

        ratio = target_duration / current_duration
        scaled_segments = []
        for segment in subtitle_segments:
            scaled_segments.append(
                {
                    **segment,
                    "start": round(float(segment.get("start", 0)) * ratio, 2),
                    "end": round(float(segment.get("end", 0)) * ratio, 2),
                }
            )
        return self._normalize_segments(scaled_segments, target_duration)

    def build_segments_from_scenes(
        self,
        scenes: list[str],
        total_duration: float,
        default_position: str = "bottom",
    ) -> list[dict[str, Any]]:
        clean_scenes = [scene.strip() for scene in scenes if scene and scene.strip()]
        if not clean_scenes:
            clean_scenes = ["자막이 없습니다."]

        total_duration = max(1.0, min(60.0, float(total_duration)))
        count = len(clean_scenes)
        segments = []
        for index, scene in enumerate(clean_scenes):
            start = round(total_duration * index / count, 2)
            end = round(total_duration * (index + 1) / count, 2)
            segments.append(
                {
                    "text": " ".join(str(scene).replace("\n", " ").split()),
                    "start": start,
                    "end": end,
                    "position": default_position,
                }
            )
        return segments

    def format_subtitle_text(self, text: str, chars_per_line: int = 12, max_lines: int = 0) -> str:
        """검수 단계와 렌더링 단계에서 같은 규칙으로 2줄 자막을 강제합니다."""
        normalized_text = " ".join(str(text).replace("\n", " ").split())
        return self._wrap_caption_text(normalized_text, chars_per_line=chars_per_line, max_lines=max_lines)

    def _prepare_background(self, video_path: str, duration: float) -> VideoFileClip:
        video = VideoFileClip(video_path).without_audio()
        if video.duration < duration:
            video = video.with_duration(duration)
        else:
            video = video.subclipped(0, duration)
        return self._resize_to_vertical(video)

    def _prepare_backgrounds(
        self,
        video_source: str | list[str],
        subtitle_segments: list[dict[str, Any]],
        duration: float,
    ) -> VideoFileClip:
        if isinstance(video_source, list):
            clips = []
            for index, segment in enumerate(subtitle_segments):
                scene_duration = max(0.1, float(segment.get("end", 0)) - float(segment.get("start", 0)))
                path = video_source[index] if index < len(video_source) else video_source[-1]
                if not path or not os.path.exists(path):
                    continue
                clips.append(self._prepare_background(path, scene_duration))
            if clips:
                return concatenate_videoclips(clips, method="compose").with_duration(duration)

        return self._prepare_background(str(video_source), duration)

    def _resize_to_vertical(self, video: VideoFileClip) -> VideoFileClip:
        resized = video.resized(height=self.HEIGHT)
        width, height = resized.size
        if width < self.WIDTH:
            resized = video.resized(width=self.WIDTH)
            width, height = resized.size
        return resized.cropped(
            x_center=width / 2,
            y_center=height / 2,
            width=self.WIDTH,
            height=self.HEIGHT,
        )

    def _build_subtitle_clips(
        self,
        subtitle_segments: list[dict[str, Any]],
        subtitle_settings: dict[str, Any],
        clip_duration: float | None = None,
    ) -> list[Any]:
        font_size = int(subtitle_settings.get("font_size", 80))
        chars_per_line = int(subtitle_settings.get("chars_per_line", 0) or 0)
        max_lines = int(subtitle_settings.get("max_lines", 0) or 0)
        font_path = subtitle_settings.get("font_path") or self.default_font_path
        clips = []

        for segment in subtitle_segments:
            wrapped_text = self._wrap_caption_text(
                str(segment.get("text", "")),
                chars_per_line=chars_per_line,
                max_lines=max_lines,
                font_path=font_path,
                font_size=font_size,
                max_width=860,
            )
            if not wrapped_text:
                continue

            y_ratio = self._resolve_y_ratio(segment.get("position") or subtitle_settings.get("position_mode", "bottom"))
            y_position = int((self.HEIGHT - 220) * y_ratio)
            start = 0.0 if clip_duration is not None else float(segment.get("start", 0))
            end = clip_duration if clip_duration is not None else float(segment.get("end", start + 1))

            text_clip = TextClip(
                text=wrapped_text,
                font=font_path,
                font_size=font_size,
                color="white",
                method="caption",
                size=(860, None),
                text_align="center",
                stroke_color="black",
                stroke_width=2,
            ).with_start(start).with_end(end).with_position(("center", y_position))

            background_clip = ColorClip(
                size=(min(self.WIDTH - 120, text_clip.w + 80), text_clip.h + 50),
                color=(0, 0, 0),
            ).with_opacity(0.45).with_start(start).with_end(end).with_position(("center", y_position - 20))

            clips.extend([background_clip, text_clip])

        return clips

    def _resolve_y_ratio(self, position_mode: str) -> float:
        if position_mode == "top":
            return 0.14
        if position_mode == "center":
            return 0.44
        return 0.72

    def _normalize_segments(
        self,
        subtitle_segments: list[dict[str, Any]],
        max_duration: float,
    ) -> list[dict[str, Any]]:
        normalized = []
        current_start = 0.0

        for segment in subtitle_segments:
            start = max(0.0, float(segment.get("start", current_start)))
            end = max(start + 0.1, float(segment.get("end", start + 1.0)))
            if normalized and start < normalized[-1]["end"]:
                start = normalized[-1]["end"]
                end = max(start + 0.1, end)
            normalized.append(
                {
                    "text": " ".join(str(segment.get("text", "")).replace("\n", " ").split()),
                    "start": round(start, 2),
                    "end": round(min(end, max_duration), 2),
                    "position": segment.get("position", "bottom"),
                }
            )
            current_start = normalized[-1]["end"]

        return [segment for segment in normalized if segment["text"] and segment["end"] > segment["start"]]

    def _wrap_caption_text(
        self,
        text: str,
        chars_per_line: int = 0,
        max_lines: int = 0,
        font_path: str | None = None,
        font_size: int = 80,
        max_width: int = 860,
    ) -> str:
        normalized = " ".join(text.replace("\n", " ").split())
        if not normalized:
            return ""

        pending_words = normalized.split()
        if chars_per_line <= 0:
            return self._wrap_keep_all_by_width(
                pending_words,
                max_lines=max_lines,
                font_path=font_path or self.default_font_path,
                font_size=font_size,
                max_width=max_width,
            )

        lines = []
        current_line = ""

        while pending_words:
            word = pending_words.pop(0)
            candidate = word if not current_line else f"{current_line} {word}"
            if len(candidate) <= chars_per_line:
                current_line = candidate
                continue

            if current_line:
                lines.append(current_line)
                current_line = word
            else:
                # 단어를 잘라서 줄바꿈하지 않고, 긴 단어는 한 줄에 그대로 둡니다.
                lines.append(word)
                current_line = ""

            if max_lines > 0 and len(lines) == max_lines:
                break

        if current_line and (max_lines <= 0 or len(lines) < max_lines):
            lines.append(current_line)

        if max_lines > 0:
            lines = lines[:max_lines]
        lines = [line.strip() for line in lines if line.strip()]
        return "\n".join(lines)

    def _wrap_keep_all_by_width(
        self,
        words: list[str],
        max_lines: int,
        font_path: str,
        font_size: int,
        max_width: int,
    ) -> str:
        if not words:
            return ""

        try:
            font = ImageFont.truetype(font_path, font_size)
        except Exception:
            return self._join_lines_by_count(words, max_lines=max_lines, chars_per_line=12)

        lines = []
        current_line = ""

        for word in words:
            candidate = word if not current_line else f"{current_line} {word}"
            if self._measure_text_width(candidate, font) <= max_width:
                current_line = candidate
                continue

            if current_line:
                lines.append(current_line)
                current_line = word
            else:
                lines.append(word)
                current_line = ""

            if max_lines > 0 and len(lines) >= max_lines:
                break

        if current_line and (max_lines <= 0 or len(lines) < max_lines):
            lines.append(current_line)

        if max_lines > 0:
            lines = lines[:max_lines]
        return "\n".join(line.strip() for line in lines if line.strip())

    def _join_lines_by_count(self, words: list[str], max_lines: int, chars_per_line: int) -> str:
        if not words:
            return ""

        lines = []
        current_line = ""

        for word in words:
            candidate = word if not current_line else f"{current_line} {word}"
            if len(candidate) <= chars_per_line:
                current_line = candidate
                continue

            if current_line:
                lines.append(current_line)
                current_line = word
            else:
                lines.append(word)
                current_line = ""

            if max_lines > 0 and len(lines) >= max_lines:
                break

        if current_line and (max_lines <= 0 or len(lines) < max_lines):
            lines.append(current_line)

        if max_lines > 0:
            lines = lines[:max_lines]
        return "\n".join(line.strip() for line in lines if line.strip())

    def _measure_text_width(self, text: str, font: ImageFont.FreeTypeFont) -> int:
        left, _, right, _ = font.getbbox(text)
        return max(0, right - left)

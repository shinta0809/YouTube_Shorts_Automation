import os
from typing import Any

import numpy as np
from moviepy import AudioFileClip, ColorClip, CompositeVideoClip, ImageClip, VideoFileClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageFont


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
        overlay_elements: list[dict[str, Any]] | None = None,
        output_filename: str = "final_shorts.mp4",
    ) -> str:
        """배경 영상, TTS 음성, 확정 자막으로 최종 쇼츠를 생성합니다."""
        audio = AudioFileClip(audio_path)
        duration = min(audio.duration, 60)

        video = self._prepare_backgrounds(video_path, subtitle_segments, duration)
        overlay_clips = self._build_overlay_clips(overlay_elements or [], duration)
        subtitle_clips = self._build_subtitle_clips(subtitle_segments, subtitle_settings)

        final_video = CompositeVideoClip([video, *overlay_clips, *subtitle_clips]).with_audio(audio.subclipped(0, duration))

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
        overlay_elements: list[dict[str, Any]] | None = None,
        output_filename: str = "subtitle_preview.png",
    ) -> str:
        """정적인 샘플 이미지 기반 자막 검수용 미리보기를 생성합니다."""
        background = ColorClip(size=(self.WIDTH, self.HEIGHT), color=(236, 232, 225)).with_duration(1)
        accent = ColorClip(size=(self.WIDTH - 120, 420), color=(210, 206, 198)).with_opacity(0.9).with_duration(1)
        accent = accent.with_position(("center", 180))

        preview_segments = subtitle_segments[:1] if subtitle_segments else []
        overlay_clips = self._build_overlay_clips(overlay_elements or [], 1)
        subtitle_clips = self._build_subtitle_clips(preview_segments, subtitle_settings, clip_duration=1)
        preview = CompositeVideoClip([background, accent, *overlay_clips, *subtitle_clips], size=(self.WIDTH, self.HEIGHT))

        save_path = os.path.join(self.output_dir, output_filename)
        preview.save_frame(save_path, t=0)
        return save_path

    def create_slide_preview_image(
        self,
        subtitle_segment: dict[str, Any],
        subtitle_settings: dict[str, Any],
        overlay_elements: list[dict[str, Any]] | None = None,
        output_filename: str = "subtitle_slide_preview.png",
    ) -> str:
        """단일 씬 자막을 9:16 샘플 이미지 위에 렌더링합니다."""
        background = ColorClip(size=(self.WIDTH, self.HEIGHT), color=(236, 232, 225)).with_duration(1)
        accent = ColorClip(size=(self.WIDTH - 120, 420), color=(210, 206, 198)).with_opacity(0.9).with_duration(1)
        accent = accent.with_position(("center", 180))

        overlay_clips = self._build_overlay_clips(overlay_elements or [], 1)
        slide_clip = self._build_subtitle_clips([subtitle_segment], subtitle_settings, clip_duration=1)
        preview = CompositeVideoClip([background, accent, *overlay_clips, *slide_clip], size=(self.WIDTH, self.HEIGHT))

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

    def rebalance_segments_by_text_length(
        self,
        subtitle_segments: list[dict[str, Any]],
        target_duration: float,
    ) -> list[dict[str, Any]]:
        cleaned_segments = [segment for segment in subtitle_segments if str(segment.get("text", "")).strip()]
        if not cleaned_segments:
            return []

        total_duration = max(1.0, min(60.0, float(target_duration)))
        weights = []
        for segment in cleaned_segments:
            text = "".join(str(segment.get("text", "")).split())
            weights.append(max(1, len(text)))

        total_weight = sum(weights) or len(cleaned_segments)
        balanced = []
        cursor = 0.0
        for index, (segment, weight) in enumerate(zip(cleaned_segments, weights)):
            start = cursor
            if index == len(cleaned_segments) - 1:
                end = total_duration
            else:
                end = cursor + (total_duration * weight / total_weight)
            balanced.append(
                {
                    **segment,
                    "start": round(start, 2),
                    "end": round(end, 2),
                }
            )
            cursor = end

        return self._normalize_segments(balanced, total_duration)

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
                    "text": str(scene).strip(),
                    "start": start,
                    "end": end,
                    "position": default_position,
                }
            )
        return segments

    def format_subtitle_text(self, text: str, max_lines: int = 0, letter_spacing: int = 0) -> str:
        """검수 단계와 렌더링 단계에서 같은 규칙으로 자막 줄바꿈을 계산합니다."""
        return self._wrap_caption_text(
            str(text),
            max_lines=max_lines,
            font_path=self.default_font_path,
            font_size=80,
            max_width=860,
            letter_spacing=letter_spacing,
        )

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
        max_lines = int(subtitle_settings.get("max_lines", 0) or 0)
        letter_spacing = int(subtitle_settings.get("letter_spacing", 0) or 0)
        font_path = subtitle_settings.get("font_path") or self.default_font_path
        clips = []

        for segment in subtitle_segments:
            wrapped_text = self._wrap_caption_text(
                str(segment.get("text", "")),
                max_lines=max_lines,
                font_path=font_path,
                font_size=font_size,
                max_width=860,
                letter_spacing=letter_spacing,
            )
            if not wrapped_text:
                continue

            y_ratio = self._resolve_y_ratio(segment.get("position") or subtitle_settings.get("position_mode", "bottom"))
            y_position = int((self.HEIGHT - 220) * y_ratio)
            start = 0.0 if clip_duration is not None else float(segment.get("start", 0))
            end = clip_duration if clip_duration is not None else float(segment.get("end", start + 1))

            subtitle_image = self._render_subtitle_image(
                wrapped_text=wrapped_text,
                font_path=font_path,
                font_size=font_size,
                letter_spacing=letter_spacing,
                max_width=860,
            )
            subtitle_clip = (
                ImageClip(np.array(subtitle_image))
                .with_start(start)
                .with_end(end)
                .with_position(("center", y_position - 20))
            )

            clips.append(subtitle_clip)

        return clips

    def _build_overlay_clips(
        self,
        overlay_elements: list[dict[str, Any]],
        clip_duration: float,
    ) -> list[Any]:
        clips = []
        for element in sorted(overlay_elements, key=lambda item: int(item.get("layer_order", 0))):
            if not element.get("enabled", True):
                continue

            element_type = element.get("type")
            if element_type == "full_frame_image":
                path = str(element.get("path", "")).strip()
                if not path or not os.path.exists(path):
                    continue
                image = self._load_rgba_image(path).resize((self.WIDTH, self.HEIGHT))
                clips.append(
                    ImageClip(np.array(self._apply_opacity_to_image(image, float(element.get("opacity", 1.0)))))
                    .with_start(0)
                    .with_end(clip_duration)
                    .with_position((0, 0))
                )
                continue

            if element_type == "placed_image":
                path = str(element.get("path", "")).strip()
                if not path or not os.path.exists(path):
                    continue
                base_image = self._load_rgba_image(path)
                width = max(1, int(element.get("width", base_image.width)))
                height = max(1, round(base_image.height * (width / max(1, base_image.width))))
                resized = base_image.resize((width, height))
                clips.append(
                    ImageClip(np.array(self._apply_opacity_to_image(resized, float(element.get("opacity", 1.0)))))
                    .with_start(0)
                    .with_end(clip_duration)
                    .with_position((int(element.get("x", 0)), int(element.get("y", 0))))
                )
                continue

            if element_type == "text_overlay":
                text = str(element.get("text", "")).strip()
                if not text:
                    continue
                text_image = self._render_overlay_text_image(
                    text=text,
                    font_path=str(element.get("font_path", self.default_font_path)),
                    font_size=int(element.get("font_size", 56)),
                    color=str(element.get("color", "#FFFFFF")),
                    opacity=float(element.get("opacity", 1.0)),
                )
                clips.append(
                    ImageClip(np.array(text_image))
                    .with_start(0)
                    .with_end(clip_duration)
                    .with_position((int(element.get("x", 0)), int(element.get("y", 0))))
                )

        return clips

    def _load_rgba_image(self, path: str) -> Image.Image:
        return Image.open(path).convert("RGBA")

    def _apply_opacity_to_image(self, image: Image.Image, opacity: float) -> Image.Image:
        normalized_opacity = max(0.0, min(1.0, float(opacity)))
        if normalized_opacity >= 0.999:
            return image
        output = image.copy()
        alpha = output.getchannel("A")
        alpha = alpha.point(lambda value: int(value * normalized_opacity))
        output.putalpha(alpha)
        return output

    def _render_overlay_text_image(
        self,
        text: str,
        font_path: str,
        font_size: int,
        color: str,
        opacity: float,
    ) -> Image.Image:
        font = self._load_font(font_path, font_size)
        lines = [line.strip() for line in str(text).splitlines() if line.strip()] or [str(text).strip()]
        line_gap = max(8, int(font_size * 0.16))
        padding = 8
        stroke_width = 2
        fill_rgba = self._hex_to_rgba(color, opacity)
        stroke_rgba = (0, 0, 0, fill_rgba[3])

        line_widths = [self._measure_text_width(line, font) for line in lines]
        line_height = self._measure_line_height(font)
        width = max(line_widths or [1]) + padding * 2
        height = line_height * len(lines) + line_gap * max(0, len(lines) - 1) + padding * 2
        image = Image.new("RGBA", (max(1, width), max(1, height)), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)

        y_cursor = padding
        for line in lines:
            draw.text(
                (padding, y_cursor),
                line,
                font=font,
                fill=fill_rgba,
                stroke_fill=stroke_rgba,
                stroke_width=stroke_width,
            )
            y_cursor += line_height + line_gap

        return image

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
                    "text": str(segment.get("text", "")).strip(),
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
        max_lines: int = 0,
        font_path: str | None = None,
        font_size: int = 80,
        max_width: int = 860,
        letter_spacing: int = 0,
    ) -> str:
        raw_lines = [line.strip() for line in str(text).splitlines()]
        explicit_lines = [line for line in raw_lines if line]
        if not explicit_lines:
            explicit_lines = [" ".join(str(text).split())]
        explicit_lines = [line for line in explicit_lines if line]
        if not explicit_lines:
            return ""

        lines = []
        for explicit_line in explicit_lines:
            pending_words = explicit_line.split()
            if not pending_words:
                continue

            wrapped_line = self._wrap_keep_all_by_width(
                pending_words,
                max_lines=0,
                font_path=font_path or self.default_font_path,
                font_size=font_size,
                max_width=max_width,
                letter_spacing=letter_spacing,
            )

            lines.extend([line.strip() for line in wrapped_line.splitlines() if line.strip()])

            if max_lines > 0 and len(lines) >= max_lines:
                break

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
        letter_spacing: int = 0,
    ) -> str:
        if not words:
            return ""

        font = self._load_font(font_path, font_size)

        lines = []
        current_line = ""

        for word in words:
            candidate = word if not current_line else f"{current_line} {word}"
            if self._measure_text_width(candidate, font, letter_spacing=letter_spacing) <= max_width:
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

    def _render_subtitle_image(
        self,
        wrapped_text: str,
        font_path: str,
        font_size: int,
        letter_spacing: int,
        max_width: int,
    ) -> Image.Image:
        font = self._load_font(font_path, font_size)
        lines = [line for line in wrapped_text.splitlines() if line.strip()]
        line_gap = max(12, int(font_size * 0.18))
        padding_x = 40
        padding_y = 25
        stroke_width = 2

        line_widths = [self._measure_text_width(line, font, letter_spacing=letter_spacing) for line in lines] or [0]
        line_height = self._measure_line_height(font)
        text_height = line_height * len(lines) + line_gap * max(0, len(lines) - 1)
        box_width = min(self.WIDTH - 120, max(line_widths) + padding_x * 2)
        box_height = text_height + padding_y * 2

        image = Image.new("RGBA", (box_width, box_height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            [(0, 0), (box_width - 1, box_height - 1)],
            radius=24,
            fill=(0, 0, 0, int(255 * 0.45)),
        )

        y_cursor = padding_y
        for line, line_width in zip(lines, line_widths):
            x_cursor = max(0, (box_width - line_width) / 2)
            self._draw_text_with_spacing(
                draw=draw,
                text=line,
                x=x_cursor,
                y=y_cursor,
                font=font,
                letter_spacing=letter_spacing,
                fill=(255, 255, 255, 255),
                stroke_fill=(0, 0, 0, 255),
                stroke_width=stroke_width,
            )
            y_cursor += line_height + line_gap

        return image

    def _draw_text_with_spacing(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: float,
        y: float,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int,
        fill: tuple[int, int, int, int],
        stroke_fill: tuple[int, int, int, int],
        stroke_width: int,
    ):
        cursor = x
        for index, char in enumerate(text):
            draw.text(
                (cursor, y),
                char,
                font=font,
                fill=fill,
                stroke_fill=stroke_fill,
                stroke_width=stroke_width,
            )
            cursor += self._measure_text_width(char, font)
            if index < len(text) - 1:
                cursor += letter_spacing

    def _load_font(self, font_path: str, font_size: int) -> ImageFont.FreeTypeFont:
        try:
            return ImageFont.truetype(font_path, font_size)
        except Exception:
            return ImageFont.load_default()

    def _measure_line_height(self, font: ImageFont.FreeTypeFont) -> int:
        left, top, right, bottom = font.getbbox("가Ay")
        return max(1, bottom - top)

    def _hex_to_rgba(self, color: str, opacity: float) -> tuple[int, int, int, int]:
        raw = str(color).strip().lstrip("#")
        if len(raw) == 3:
            raw = "".join(char * 2 for char in raw)
        if len(raw) != 6:
            raw = "FFFFFF"
        try:
            red = int(raw[0:2], 16)
            green = int(raw[2:4], 16)
            blue = int(raw[4:6], 16)
        except ValueError:
            red, green, blue = 255, 255, 255
        alpha = max(0, min(255, int(255 * max(0.0, min(1.0, opacity)))))
        return red, green, blue, alpha

    def _measure_text_width(self, text: str, font: ImageFont.FreeTypeFont, letter_spacing: int = 0) -> int:
        if not text:
            return 0
        total_width = 0
        for index, char in enumerate(text):
            left, _, right, _ = font.getbbox(char)
            total_width += max(0, right - left)
            if index < len(text) - 1:
                total_width += letter_spacing
        return max(0, total_width)

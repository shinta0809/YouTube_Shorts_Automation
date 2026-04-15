import asyncio
import os
import random
import sys
from datetime import datetime

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from scripts.generator import ContentGenerator
from scripts.pexels_downloader import PexelsDownloader
from scripts.uploader import YouTubeUploader
from scripts.video_engine import VideoEngine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

load_dotenv()

st.set_page_config(
    page_title="YouTube Shorts 자동화 관리자",
    page_icon="🎬",
    layout="wide",
)

OUTPUT_DIR = "outputs"
UPLOAD_DIR = os.path.join("data", "uploads")
SCRIPT_DIR = os.path.join("data", "scripts")
OVERLAY_DIR = os.path.join("data", "overlays")
DUMMY_BG_PATH = os.path.join("assets", "backgrounds", "test_bg.mp4")
QUALITY_LABELS = {
    "hook_strength": "훅",
    "empathy_specificity": "공감 구체성",
    "reframe_clarity": "시선 전환",
    "solution_naturalness": "해결 제안",
    "cta_naturalness": "CTA 자연스러움",
    "emotional_density": "감정 밀도",
    "redundancy": "반복 최소화",
    "timing_fit": "60초 적합성",
}
PERSONA_OPTIONS = {
    "지친 직장인": "업무와 감정 소모가 큰 직장인. 공감과 안도감이 먼저 필요한 사람.",
    "번아웃 직전 직장인": "버티는 힘이 거의 남지 않은 상태. 과한 열정보다 휴식과 회복이 필요한 사람.",
    "완벽주의 직장인": "자기검열이 심하고 실수에 예민한 사람. 자기비난을 덜어주는 방향이 필요함.",
    "사회초년생": "일과 인간관계가 모두 낯선 사람. 위축감을 덜고 현실적인 안심을 주는 톤이 필요함.",
    "감정 숨기는 팀장": "책임 때문에 약한 모습을 못 보이는 사람. 무게를 인정해주는 말이 필요한 사람.",
}
FORMAT_OPTIONS = {
    "위로 한마디": "짧지만 밀도 있는 감성 위로형. 정서적 여운 중심.",
    "현실 공감 독백": "직장인의 속마음을 대신 말해주는 독백형. 구체적 상황 묘사 중심.",
    "편지형": "누군가가 조용히 건네는 편지처럼 따뜻한 2인칭 문체.",
    "리프레임형": "현재 상황을 다른 시선으로 다시 보게 만드는 전환 중심.",
    "자기확언형": "스스로에게 건네는 문장처럼 차분하고 단단한 톤.",
}
TOPIC_OPENERS = [
    "{day_label} 아침이 유독 버거운 사람에게",
    "야근하고 돌아온 사람에게 해주고 싶은 말",
    "오늘도 괜찮은 척한 사람에게",
    "퇴근길 지하철에서 지친 마음을 달래고 싶은 사람에게",
    "성과 압박에 숨이 막히는 사람에게",
    "열심히 했는데도 스스로를 탓하는 사람에게",
    "비교 때문에 자꾸 작아지는 사람에게",
    "상사 한마디에 하루가 무너진 사람에게",
    "번아웃 직전인 사람에게 건네는 위로",
    "주말이 끝나기 전에 마음을 다독이고 싶은 사람에게",
]
TOPIC_MODIFIERS = [
    "따뜻한 위로 한마디",
    "조용히 힘이 되는 말",
    "마음을 조금 가볍게 하는 대본",
    "스스로를 덜 미워하게 되는 문장",
    "오늘을 버틴 나를 위한 위로",
    "억지 조언보다 현실적인 다독임",
    "작지만 진심 어린 응원",
    "마음이 풀리는 한마디",
]


def has_env(name: str) -> bool:
    return bool(os.getenv(name))


def get_day_label() -> str:
    day_of_week = datetime.now().strftime("%A")
    days_kr = {
        "Monday": "월요일",
        "Tuesday": "화요일",
        "Wednesday": "수요일",
        "Thursday": "목요일",
        "Friday": "금요일",
        "Saturday": "토요일",
        "Sunday": "일요일",
    }
    return days_kr.get(day_of_week, "오늘")


def build_topic_suggestions(day_label: str, persona_label: str, format_label: str, count: int = 6) -> list[str]:
    suggestions = set()
    target_count = max(1, count)
    attempts = 0
    while len(suggestions) < target_count and attempts < 80:
        opener = random.choice(TOPIC_OPENERS).format(day_label=day_label)
        modifier = random.choice(TOPIC_MODIFIERS)
        suggestions.add(f"{persona_label}을 위한 {format_label} | {opener} {modifier}")
        attempts += 1
    return list(suggestions)[:target_count]


def ensure_dirs():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(SCRIPT_DIR, exist_ok=True)
    os.makedirs(OVERLAY_DIR, exist_ok=True)


def init_state():
    default_font_path = os.path.join("assets", "fonts", "Pretendard-SemiBold.otf")
    defaults = {
        "current_step": 1,
        "script_data": None,
        "subtitle_segments": [],
        "subtitle_settings": {
            "font_size": 80,
            "max_lines": 0,
            "letter_spacing": 0,
            "position_mode": "center",
            "font_path": default_font_path,
            "font_label": "Pretendard",
            "font_weight": "SemiBold",
        },
        "overlay_template": {"elements": [], "next_id": 1},
        "preview_video_path": None,
        "preview_image_path": None,
        "tts_audio_path": None,
        "tts_duration": None,
        "selected_background_path": None,
        "background_mode_value": "단일 배경 선택",
        "final_video_path": None,
        "final_video_approved": False,
        "approved_at": None,
        "title_input": "",
        "description_input": "",
        "metadata_source_text": "",
        "metadata_generated_at": None,
        "saved_script_path": None,
        "subtitle_slide_index": 0,
        "topic_suggestions": [],
        "pending_topic_selection": None,
        "pending_persona_selection": None,
        "pending_format_selection": None,
        "persona_input": "지친 직장인",
        "format_input": "위로 한마디",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def clear_state(keys: list[str]):
    for key in keys:
        if key == "subtitle_segments":
            st.session_state[key] = []
        elif key == "final_video_approved":
            st.session_state[key] = False
        elif key == "subtitle_slide_index":
            st.session_state[key] = 0
        else:
            st.session_state[key] = None


def reset_from(stage: str):
    reset_map = {
        "script": [
            "subtitle_segments",
            "preview_video_path",
            "preview_image_path",
            "tts_audio_path",
            "tts_duration",
            "selected_background_path",
            "final_video_path",
            "final_video_approved",
            "approved_at",
            "title_input",
            "description_input",
            "metadata_source_text",
            "metadata_generated_at",
            "saved_script_path",
        ],
        "subtitles": [
            "preview_video_path",
            "preview_image_path",
            "tts_audio_path",
            "tts_duration",
            "selected_background_path",
            "final_video_path",
            "final_video_approved",
            "approved_at",
            "metadata_source_text",
            "metadata_generated_at",
        ],
        "tts": [
            "selected_background_path",
            "final_video_path",
            "final_video_approved",
            "approved_at",
        ],
        "background": [
            "final_video_path",
            "final_video_approved",
            "approved_at",
        ],
        "render": [
            "final_video_approved",
            "approved_at",
        ],
    }
    clear_state(reset_map.get(stage, []))


def build_subtitle_dataframe(segments: list[dict]) -> pd.DataFrame:
    if not segments:
        return pd.DataFrame(columns=["text", "start", "end", "position"])
    return pd.DataFrame(
        [
            {
                "text": segment["text"],
                "start": float(segment["start"]),
                "end": float(segment["end"]),
                "position": segment.get("position", "bottom"),
            }
            for segment in segments
        ]
    )


def normalize_multiline_text(text: str) -> str:
    lines = [" ".join(str(line).split()) for line in str(text).splitlines()]
    cleaned_lines = [line for line in lines if line]
    return "\n".join(cleaned_lines).strip()


def save_uploaded_background(uploaded_file) -> str:
    ext = os.path.splitext(uploaded_file.name)[1] or ".mp4"
    filename = f"uploaded_bg_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
    save_path = os.path.join(UPLOAD_DIR, filename)
    with open(save_path, "wb") as file:
        file.write(uploaded_file.getbuffer())
    return save_path


def save_overlay_asset(uploaded_file, prefix: str) -> str:
    ext = os.path.splitext(uploaded_file.name)[1] or ".png"
    filename = f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{ext}"
    save_path = os.path.join(OVERLAY_DIR, filename)
    with open(save_path, "wb") as file:
        file.write(uploaded_file.getbuffer())
    return save_path


def save_script_snapshot(script_data: dict) -> str:
    os.makedirs(SCRIPT_DIR, exist_ok=True)
    filename = f"script_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    save_path = os.path.join(SCRIPT_DIR, filename)
    payload = {
        **script_data,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    import json

    with open(save_path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    return save_path


def load_script_snapshot(path: str) -> dict:
    import json

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def list_saved_script_snapshots() -> list[dict]:
    if not os.path.exists(SCRIPT_DIR):
        return []

    snapshots = []
    for name in sorted(os.listdir(SCRIPT_DIR), reverse=True):
        if not name.endswith(".json"):
            continue
        path = os.path.join(SCRIPT_DIR, name)
        if not os.path.isfile(path):
            continue
        try:
            payload = load_script_snapshot(path)
        except Exception:
            continue
        snapshots.append(
            {
                "path": path,
                "saved_at": str(payload.get("saved_at", "")).strip(),
                "topic": str(payload.get("topic", "")).strip(),
                "title": str(payload.get("title", "")).strip(),
                "full_script": str(payload.get("full_script", "")).strip(),
                "estimated_duration_seconds": int(payload.get("estimated_duration_seconds", 45) or 45),
                "scenes": payload.get("scenes") or [],
                "visuals": payload.get("visuals") or [],
                "persona": str(payload.get("persona", "")).strip(),
                "format": str(payload.get("format", "")).strip(),
                "quality_report": payload.get("quality_report") or {},
                "generation_notes": payload.get("generation_notes") or {},
            }
        )
    return snapshots


def delete_saved_script(path: str | None):
    if path and os.path.exists(path):
        os.remove(path)


def restore_script_snapshot(snapshot: dict, engine: VideoEngine):
    script_data = {
        "title": snapshot["title"] or "제목 없음",
        "topic": snapshot["topic"],
        "full_script": snapshot["full_script"],
        "estimated_duration_seconds": max(1, min(60, int(snapshot["estimated_duration_seconds"] or 45))),
        "scenes": [normalize_multiline_text(scene) for scene in snapshot["scenes"] if str(scene).strip()],
        "visuals": [str(item).strip() for item in snapshot["visuals"] if str(item).strip()],
        "persona": snapshot.get("persona") or st.session_state.get("persona_input", "지친 직장인"),
        "format": snapshot.get("format") or st.session_state.get("format_input", "위로 한마디"),
        "quality_report": snapshot.get("quality_report") or {},
        "generation_notes": snapshot.get("generation_notes") or {},
    }
    subtitle_segments = engine.build_segments_from_scenes(
        script_data["scenes"] or [script_data["full_script"] or "자막이 없습니다."],
        script_data["estimated_duration_seconds"],
        default_position=st.session_state.subtitle_settings["position_mode"],
    )
    st.session_state.script_data = script_data
    st.session_state.pending_persona_selection = script_data["persona"]
    st.session_state.pending_format_selection = script_data["format"]
    st.session_state.subtitle_segments = subtitle_segments
    st.session_state.saved_script_path = snapshot["path"]
    st.session_state.title_input = ""
    st.session_state.description_input = ""
    st.session_state.metadata_source_text = ""
    st.session_state.metadata_generated_at = None
    st.session_state.subtitle_slide_index = 0
    reset_from("subtitles")


def collect_segments_from_editor(engine: VideoEngine, edited_df: pd.DataFrame) -> list[dict]:
    segments = edited_df.fillna("").to_dict("records")
    cleaned = []
    for row in segments:
        text = str(row.get("text", "")).strip()
        if not text:
            continue
        cleaned.append(
            {
                "text": normalize_multiline_text(text),
                "start": float(row.get("start", 0.0)),
                "end": float(row.get("end", 0.1)),
                "position": row.get("position") or st.session_state.subtitle_settings["position_mode"],
            }
        )
    return rebalance_segments_by_text_length(engine, cleaned)


def render_quality_report(report: dict | None, generation_notes: dict | None = None, title: str = "대본 진단 요약"):
    if not report:
        return

    st.markdown(f"#### {title}")
    summary = str(report.get("overall_summary", "")).strip()
    if summary:
        st.caption(summary)

    score_rows = []
    scores = report.get("scores") or {}
    for key, label in QUALITY_LABELS.items():
        item = scores.get(key) or {}
        score_rows.append(
            {
                "항목": label,
                "점수": f"{int(item.get('score', 0) or 0)}/10",
                "코멘트": str(item.get("comment", "")).strip() or "-",
            }
        )
    if score_rows:
        st.dataframe(pd.DataFrame(score_rows), use_container_width=True, hide_index=True)

    priority_fixes = [str(item).strip() for item in (report.get("priority_fixes") or []) if str(item).strip()]
    if priority_fixes:
        st.caption("우선 보강 포인트: " + " / ".join(priority_fixes))

    if generation_notes:
        version = str(generation_notes.get("generation_version", "")).strip()
        reference_source = str(generation_notes.get("reference_source", "")).strip()
        rewrite_applied = generation_notes.get("rewrite_applied")
        note_parts = []
        if version:
            note_parts.append(f"버전: {version}")
        if reference_source:
            note_parts.append(f"기준 소스: {reference_source}")
        if rewrite_applied is not None:
            note_parts.append(f"재작성 적용: {'예' if rewrite_applied else '아니오'}")
        if note_parts:
            st.caption(" | ".join(note_parts))


def get_overlay_template() -> dict:
    template = st.session_state.get("overlay_template")
    if not isinstance(template, dict):
        template = {"elements": [], "next_id": 1}
        st.session_state.overlay_template = template
    template.setdefault("elements", [])
    template.setdefault("next_id", 1)
    return template


def next_overlay_element_id() -> str:
    template = get_overlay_template()
    next_id = int(template.get("next_id", 1))
    template["next_id"] = next_id + 1
    return f"overlay_{next_id}"


def mark_overlay_changed():
    reset_from("subtitles")


def upsert_full_frame_overlay(path: str):
    template = get_overlay_template()
    existing = next((item for item in template["elements"] if item.get("type") == "full_frame_image"), None)
    if existing:
        existing.update(
            {
                "path": path,
                "enabled": True,
                "opacity": 1.0,
                "layer_order": 0,
            }
        )
    else:
        template["elements"].append(
            {
                "id": next_overlay_element_id(),
                "type": "full_frame_image",
                "path": path,
                "enabled": True,
                "opacity": 1.0,
                "layer_order": 0,
            }
        )
    mark_overlay_changed()


def add_placed_image_overlay(path: str, x: int, y: int, width: int, opacity: float):
    template = get_overlay_template()
    template["elements"].append(
        {
            "id": next_overlay_element_id(),
            "type": "placed_image",
            "path": path,
            "enabled": True,
            "x": x,
            "y": y,
            "width": width,
            "opacity": opacity,
            "layer_order": len(template["elements"]) + 1,
        }
    )
    mark_overlay_changed()


def add_text_overlay(
    text: str,
    x: int,
    y: int,
    font_size: int,
    color: str,
    opacity: float,
    font_path: str,
    font_weight: str,
):
    template = get_overlay_template()
    template["elements"].append(
        {
            "id": next_overlay_element_id(),
            "type": "text_overlay",
            "text": text,
            "enabled": True,
            "x": x,
            "y": y,
            "font_size": font_size,
            "color": color,
            "opacity": opacity,
            "font_path": font_path,
            "font_weight": font_weight,
            "layer_order": len(template["elements"]) + 1,
        }
    )
    mark_overlay_changed()


def get_background_options() -> list[str]:
    root = os.path.join("assets", "backgrounds")
    if not os.path.exists(root):
        return []
    return sorted(
        [
            os.path.join(root, name)
            for name in os.listdir(root)
            if os.path.isfile(os.path.join(root, name)) and name.lower().endswith((".mp4", ".mov", ".m4v"))
        ]
    )


def get_font_catalog() -> list[dict]:
    font_dir = os.path.join("assets", "fonts")
    if not os.path.exists(font_dir):
        return []

    catalog = []
    for name in sorted(os.listdir(font_dir)):
        full_path = os.path.join(font_dir, name)
        if not os.path.isfile(full_path) or not name.lower().endswith((".otf", ".ttf")):
            continue
        stem = os.path.splitext(name)[0]
        if "-" in stem:
            family, weight = stem.split("-", 1)
        else:
            family, weight = stem, "Regular"
        catalog.append(
            {
                "label": f"{family} / {weight}",
                "family": family,
                "weight": weight,
                "path": full_path,
            }
        )
    return catalog


def render_overlay_template_editor(font_catalog: list[dict]):
    template = get_overlay_template()
    elements = template["elements"]
    st.subheader("템플릿 오버레이")
    st.caption("레이어 순서: 배경 -> 템플릿 -> 자막")

    full_frame_upload = st.file_uploader(
        "풀프레임 1080x1920 PNG 업로드",
        type=["png"],
        key="overlay_full_frame_upload",
    )
    if st.button("풀프레임 템플릿 적용", use_container_width=True):
        if not full_frame_upload:
            st.error("적용할 풀프레임 PNG를 먼저 선택하세요.")
        else:
            saved_path = save_overlay_asset(full_frame_upload, "overlay_full")
            upsert_full_frame_overlay(saved_path)
            st.success("풀프레임 템플릿을 적용했습니다.")
            st.rerun()

    add_image_col1, add_image_col2, add_image_col3, add_image_col4 = st.columns(4)
    placed_upload = add_image_col1.file_uploader(
        "PNG 요소 추가",
        type=["png"],
        key="overlay_placed_image_upload",
    )
    placed_x = add_image_col2.number_input("이미지 X", min_value=0, max_value=1080, value=60, step=10, key="overlay_image_x")
    placed_y = add_image_col3.number_input("이미지 Y", min_value=0, max_value=1920, value=80, step=10, key="overlay_image_y")
    placed_width = add_image_col4.number_input("이미지 너비", min_value=40, max_value=1080, value=240, step=10, key="overlay_image_width")
    placed_opacity = st.slider("이미지 투명도", min_value=0.0, max_value=1.0, value=1.0, step=0.05, key="overlay_image_opacity")
    if st.button("작은 PNG 요소 추가", use_container_width=True):
        if not placed_upload:
            st.error("추가할 PNG 파일을 먼저 선택하세요.")
        else:
            saved_path = save_overlay_asset(placed_upload, "overlay_item")
            add_placed_image_overlay(
                saved_path,
                x=int(placed_x),
                y=int(placed_y),
                width=int(placed_width),
                opacity=float(placed_opacity),
            )
            st.success("PNG 요소를 추가했습니다.")
            st.rerun()

    text_col1, text_col2, text_col3 = st.columns([1.4, 0.8, 0.8])
    overlay_text = text_col1.text_input("텍스트 오버레이", key="overlay_text_value")
    overlay_text_x = text_col2.number_input("텍스트 X", min_value=0, max_value=1080, value=60, step=10, key="overlay_text_x")
    overlay_text_y = text_col3.number_input("텍스트 Y", min_value=0, max_value=1920, value=120, step=10, key="overlay_text_y")
    text_col4, text_col5, text_col6 = st.columns([0.8, 1, 1])
    overlay_text_size = text_col4.number_input("텍스트 크기", min_value=16, max_value=180, value=56, step=2, key="overlay_text_size")
    overlay_text_color = text_col5.text_input("텍스트 색상", value="#FFFFFF", key="overlay_text_color")
    overlay_text_opacity = text_col6.slider("텍스트 투명도", min_value=0.0, max_value=1.0, value=1.0, step=0.05, key="overlay_text_opacity")
    selected_overlay_font = None
    if font_catalog:
        selected_overlay_font = st.selectbox(
            "텍스트 오버레이 폰트 / 굵기",
            font_catalog,
            format_func=lambda item: item["label"],
            key="overlay_text_font_select",
        )
    if st.button("텍스트 요소 추가", use_container_width=True):
        if not overlay_text.strip():
            st.error("추가할 텍스트를 입력하세요.")
        else:
            font_path = selected_overlay_font["path"] if selected_overlay_font else st.session_state.subtitle_settings["font_path"]
            font_weight = selected_overlay_font["weight"] if selected_overlay_font else st.session_state.subtitle_settings["font_weight"]
            add_text_overlay(
                text=overlay_text,
                x=int(overlay_text_x),
                y=int(overlay_text_y),
                font_size=int(overlay_text_size),
                color=overlay_text_color,
                opacity=float(overlay_text_opacity),
                font_path=font_path,
                font_weight=font_weight,
            )
            st.success("텍스트 오버레이를 추가했습니다.")
            st.rerun()

    if not elements:
        st.info("현재 활성 템플릿 요소가 없습니다.")
        return

    st.markdown("#### 현재 템플릿 요소")
    changed = False
    remove_id = None
    for index, element in enumerate(sorted(elements, key=lambda item: int(item.get("layer_order", 0))), start=1):
        element_id = element["id"]
        title = f"{index}. {element['type']}"
        with st.expander(title, expanded=False):
            enabled = st.checkbox("활성화", value=bool(element.get("enabled", True)), key=f"{element_id}_enabled")
            opacity = st.slider("투명도", min_value=0.0, max_value=1.0, value=float(element.get("opacity", 1.0)), step=0.05, key=f"{element_id}_opacity")
            layer_order = st.number_input("레이어 순서", min_value=0, max_value=99, value=int(element.get("layer_order", index - 1)), step=1, key=f"{element_id}_layer")

            updated = {
                "enabled": enabled,
                "opacity": float(opacity),
                "layer_order": int(layer_order),
            }

            if element["type"] == "placed_image":
                updated["x"] = int(st.number_input("X", min_value=0, max_value=1080, value=int(element.get("x", 0)), step=10, key=f"{element_id}_x"))
                updated["y"] = int(st.number_input("Y", min_value=0, max_value=1920, value=int(element.get("y", 0)), step=10, key=f"{element_id}_y"))
                updated["width"] = int(st.number_input("너비", min_value=40, max_value=1080, value=int(element.get("width", 240)), step=10, key=f"{element_id}_width"))
                st.caption(os.path.basename(str(element.get("path", ""))))
            elif element["type"] == "text_overlay":
                updated["text"] = st.text_input("텍스트", value=str(element.get("text", "")), key=f"{element_id}_text")
                updated["x"] = int(st.number_input("X", min_value=0, max_value=1080, value=int(element.get("x", 0)), step=10, key=f"{element_id}_x"))
                updated["y"] = int(st.number_input("Y", min_value=0, max_value=1920, value=int(element.get("y", 0)), step=10, key=f"{element_id}_y"))
                updated["font_size"] = int(st.number_input("폰트 크기", min_value=16, max_value=180, value=int(element.get("font_size", 56)), step=2, key=f"{element_id}_font_size"))
                updated["color"] = st.text_input("텍스트 색상", value=str(element.get("color", "#FFFFFF")), key=f"{element_id}_color")
                if font_catalog:
                    selected_index = next(
                        (i for i, item in enumerate(font_catalog) if item["path"] == element.get("font_path")),
                        0,
                    )
                    selected_font = st.selectbox(
                        "폰트 / 굵기",
                        font_catalog,
                        index=selected_index,
                        format_func=lambda item: item["label"],
                        key=f"{element_id}_font_path",
                    )
                    updated["font_path"] = selected_font["path"]
                    updated["font_weight"] = selected_font["weight"]
            else:
                st.caption(os.path.basename(str(element.get("path", ""))))

            if any(element.get(key) != value for key, value in updated.items()):
                element.update(updated)
                changed = True

            if st.button("이 요소 삭제", key=f"{element_id}_remove", use_container_width=True):
                remove_id = element_id

    if remove_id:
        template["elements"] = [item for item in template["elements"] if item["id"] != remove_id]
        mark_overlay_changed()
        st.success("오버레이 요소를 삭제했습니다.")
        st.rerun()

    if changed:
        mark_overlay_changed()


def build_tts_text(segments: list[dict]) -> str:
    return " ".join(
        " ".join(segment["text"].replace("\n", " ").split())
        for segment in segments
        if str(segment.get("text", "")).strip()
    )


def build_review_script_text(segments: list[dict]) -> str:
    lines = [normalize_multiline_text(segment.get("text", "")) for segment in segments if str(segment.get("text", "")).strip()]
    return "\n\n".join(line for line in lines if line).strip()


def sync_script_data_with_segments():
    if st.session_state.script_data:
        st.session_state.script_data["full_script"] = build_review_script_text(st.session_state.subtitle_segments)
        st.session_state.script_data["scenes"] = [segment["text"] for segment in st.session_state.subtitle_segments]


def get_target_subtitle_duration(engine: VideoEngine, segments: list[dict]) -> float:
    if st.session_state.tts_duration:
        return float(st.session_state.tts_duration)
    if segments:
        return engine.get_segments_duration(segments)
    if st.session_state.script_data:
        return max(
            1.0,
            min(60.0, float(st.session_state.script_data.get("estimated_duration_seconds", 45) or 45)),
        )
    return 45.0


def rebalance_segments_by_text_length(engine: VideoEngine, segments: list[dict]) -> list[dict]:
    target_duration = get_target_subtitle_duration(engine, segments)
    return engine.rebalance_segments_by_text_length(segments, target_duration)


def get_current_script_source_text() -> str:
    subtitle_text = build_review_script_text(st.session_state.subtitle_segments).strip()
    if subtitle_text:
        return subtitle_text
    return str((st.session_state.script_data or {}).get("full_script", "")).strip()


def generate_upload_metadata(day_label: str) -> tuple[bool, str]:
    if not has_env("OPENAI_API_KEY"):
        return False, "OPENAI_API_KEY가 없어 제목과 설명을 자동 생성할 수 없습니다."

    source_text = get_current_script_source_text()
    if not source_text:
        return False, "확정된 대본이 없어 제목과 설명을 생성할 수 없습니다."

    generator = ContentGenerator()
    topic = st.session_state.get("topic_input") or str((st.session_state.script_data or {}).get("topic", "")).strip() or day_label
    scenes = [
        " ".join(str(segment.get("text", "")).replace("\n", " ").split())
        for segment in st.session_state.subtitle_segments
        if str(segment.get("text", "")).strip()
    ]
    try:
        metadata = generator.generate_upload_metadata(
            topic=topic,
            day_of_week=day_label,
            full_script=source_text,
            scenes=scenes,
        )
    except Exception as error:
        return False, f"제목과 설명 자동 생성에 실패했습니다: {error}"
    st.session_state.title_input = metadata["title"]
    st.session_state.description_input = metadata["description"]
    st.session_state.metadata_source_text = source_text
    st.session_state.metadata_generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return True, "현재 확정 대본 기준으로 업로드 제목과 설명을 생성했습니다."


def can_access(step: int) -> bool:
    if step == 1:
        return True
    if step == 2:
        return bool(st.session_state.script_data)
    if step == 3:
        return bool(st.session_state.subtitle_segments)
    if step == 4:
        return bool(st.session_state.tts_audio_path)
    if step == 5:
        return bool(st.session_state.selected_background_path)
    if step == 6:
        return bool(st.session_state.final_video_path)
    if step == 7:
        return bool(st.session_state.final_video_approved)
    return False


def generate_and_store_script(topic: str, day_label: str, engine: VideoEngine, persona_label: str, format_label: str):
    generator = ContentGenerator()
    with st.status("대본과 자막 씬을 생성 중입니다...", expanded=True):
        script_data = generator.generate_script(
            topic=topic,
            day_of_week=day_label,
            persona_label=persona_label,
            format_label=format_label,
        )
        apply_generated_script(script_data, engine, persona_label, format_label)
    st.success("대본 생성이 완료되었습니다.")
    st.session_state.subtitle_slide_index = 0


def apply_generated_script(script_data: dict, engine: VideoEngine, persona_label: str, format_label: str):
    subtitle_segments = engine.build_segments_from_scenes(
        script_data["scenes"],
        script_data["estimated_duration_seconds"],
        default_position=st.session_state.subtitle_settings["position_mode"],
    )
    st.session_state.script_data = script_data
    st.session_state.pending_persona_selection = script_data.get("persona", persona_label)
    st.session_state.pending_format_selection = script_data.get("format", format_label)
    st.session_state.subtitle_segments = subtitle_segments
    st.session_state.title_input = ""
    st.session_state.description_input = ""
    st.session_state.metadata_source_text = ""
    st.session_state.metadata_generated_at = None
    st.session_state.saved_script_path = save_script_snapshot(script_data)
    reset_from("subtitles")
    st.session_state.subtitle_slide_index = 0


def revise_current_script_from_quality_report(day_label: str, engine: VideoEngine):
    script_data = st.session_state.get("script_data") or {}
    quality_report = script_data.get("quality_report") or {}
    if not script_data or not quality_report:
        raise ValueError("수정할 대본 진단 정보가 없습니다.")

    generator = ContentGenerator()
    with st.status("진단 코멘트를 반영해 대본을 다시 작성 중입니다...", expanded=True):
        revised_script = generator.revise_script_from_quality_report(
            script_data=script_data,
            quality_report=quality_report,
            day_of_week=day_label,
        )
        apply_generated_script(
            revised_script,
            engine,
            revised_script.get("persona", script_data.get("persona", "지친 직장인")),
            revised_script.get("format", script_data.get("format", "위로 한마디")),
        )
    st.success("진단 코멘트를 반영해 현재 대본을 다시 작성했습니다.")


def set_step(step: int):
    st.session_state.current_step = step


def render_step_navigation():
    labels = {
        1: "1. 대본 작성",
        2: "2. 자막 검수",
        3: "3. TTS 생성",
        4: "4. 배경 선택",
        5: "5. 영상 편집",
        6: "6. 최종 승인",
        7: "7. 비공개 업로드",
    }
    columns = st.columns(7)
    for index, column in enumerate(columns, start=1):
        if column.button(
            labels[index],
            disabled=not can_access(index),
            use_container_width=True,
            type="primary" if st.session_state.current_step == index else "secondary",
        ):
            set_step(index)


def render_sidebar():
    with st.sidebar:
        st.header("API 상태")
        status_map = {
            "OpenAI": has_env("OPENAI_API_KEY"),
            "ElevenLabs": has_env("ELEVENLABS_API_KEY"),
            "YouTube 세션": os.path.exists("data/browser_session"),
        }
        for name, enabled in status_map.items():
            if enabled:
                st.success(f"{name} 연결됨")
            else:
                st.warning(f"{name} 설정 필요")
        st.markdown("---")
        st.caption("출력 규격: 9:16 / 1080x1920 / 60초 이내")


def render_step_script(day_label: str, engine: VideoEngine):
    st.header("1. 대본 작성")
    pending_topic = st.session_state.pop("pending_topic_selection", None)
    if pending_topic:
        st.session_state.topic_input = pending_topic
    pending_persona = st.session_state.pop("pending_persona_selection", None)
    if pending_persona:
        st.session_state.persona_input = pending_persona
    pending_format = st.session_state.pop("pending_format_selection", None)
    if pending_format:
        st.session_state.format_input = pending_format

    persona_col, format_col = st.columns(2)
    selected_persona = persona_col.selectbox(
        "페르소나",
        list(PERSONA_OPTIONS.keys()),
        key="persona_input",
        help="누구를 위한 대본인지에 따라 공감 포인트와 말투를 바꿉니다.",
    )
    selected_format = format_col.selectbox(
        "형식",
        list(FORMAT_OPTIONS.keys()),
        key="format_input",
        help="같은 주제라도 전개 방식과 문체를 다르게 만듭니다.",
    )
    persona_col.caption(PERSONA_OPTIONS[selected_persona])
    format_col.caption(FORMAT_OPTIONS[selected_format])

    suggestions_signature = f"{day_label}|{selected_persona}|{selected_format}"
    if st.session_state.get("topic_suggestions_signature") != suggestions_signature or not st.session_state.topic_suggestions:
        st.session_state.topic_suggestions = build_topic_suggestions(day_label, selected_persona, selected_format)
        st.session_state.topic_suggestions_signature = suggestions_signature

    topic = st.text_input(
        "대본 주제",
        value=f"{day_label}에 어울리는 직장인 위로 한마디",
        key="topic_input",
    )
    suggestion_header_col1, suggestion_header_col2 = st.columns([1.3, 0.7])
    suggestion_header_col1.caption("페르소나와 형식에 맞는 추천 주제를 고르면 입력칸에 반영되거나 바로 대본 생성까지 할 수 있습니다.")
    if suggestion_header_col2.button("추천 주제 새로고침", use_container_width=True):
        st.session_state.topic_suggestions = build_topic_suggestions(day_label, selected_persona, selected_format)
        st.session_state.topic_suggestions_signature = suggestions_signature
        st.rerun()

    for index, suggestion in enumerate(st.session_state.topic_suggestions, start=1):
        suggestion_col1, suggestion_col2 = st.columns([1.8, 1])
        suggestion_col1.markdown(f"`추천 {index}` {suggestion}")
        if suggestion_col1.button(f"이 주제 사용", key=f"use_topic_suggestion_{index}", use_container_width=True):
            st.session_state.pending_topic_selection = suggestion
            st.rerun()
        if suggestion_col2.button(f"바로 대본 생성", key=f"generate_topic_suggestion_{index}", use_container_width=True):
            if not has_env("OPENAI_API_KEY"):
                st.error("OPENAI_API_KEY가 설정되어 있지 않습니다.")
                return
            generate_and_store_script(suggestion, day_label, engine, selected_persona, selected_format)
            break

    if st.button("OpenAI로 대본 생성", type="primary"):
        if not has_env("OPENAI_API_KEY"):
            st.error("OPENAI_API_KEY가 설정되어 있지 않습니다.")
            return

        generate_and_store_script(topic, day_label, engine, selected_persona, selected_format)

    snapshots = list_saved_script_snapshots()
    if snapshots:
        st.subheader("생성 히스토리")
        options = {f"{item['saved_at'] or '시각 없음'} | {item['title'] or '제목 없음'}": item for item in snapshots}
        selected_label = st.selectbox(
            "이전 생성본 선택",
            list(options.keys()),
            key="script_history_select",
        )
        history_col1, history_col2 = st.columns(2)
        if history_col1.button("선택한 대본 복원", use_container_width=True):
            restore_script_snapshot(options[selected_label], engine)
            st.success("선택한 생성본을 현재 작업본으로 복원했습니다.")
            st.rerun()
        selected_snapshot = options[selected_label]
        preview_text = selected_snapshot["full_script"] or "대본 내용이 없습니다."
        history_col2.caption(f"주제: {selected_snapshot['topic'] or '없음'}")
        if selected_snapshot.get("persona") or selected_snapshot.get("format"):
            st.caption(
                f"페르소나: {selected_snapshot.get('persona') or '-'} | 형식: {selected_snapshot.get('format') or '-'}"
            )
        st.text_area("선택한 히스토리 미리보기", value=preview_text, height=140, disabled=True)
        render_quality_report(
            selected_snapshot.get("quality_report"),
            selected_snapshot.get("generation_notes"),
            title="선택한 대본 진단",
        )

    if st.session_state.script_data:
        st.subheader("생성 결과")
        st.caption(
            f"페르소나: {st.session_state.script_data.get('persona', selected_persona)} | 형식: {st.session_state.script_data.get('format', selected_format)}"
        )
        st.text_input("제목 초안", value=st.session_state.script_data["title"], disabled=True)
        st.text_area("전체 대본", value=st.session_state.script_data["full_script"], height=180, disabled=True)
        render_quality_report(
            st.session_state.script_data.get("quality_report"),
            st.session_state.script_data.get("generation_notes"),
        )
        if st.session_state.saved_script_path:
            st.caption(f"자동 저장됨: {st.session_state.saved_script_path}")
        revision_notes = (
            st.session_state.script_data.get("generation_notes", {}).get("revision_instructions", "") or ""
        )
        if revision_notes:
            st.caption(f"최근 수정 요청: {revision_notes}")

        col1, col2, col3 = st.columns(3)
        if col1.button("자막 검수 페이지로 이동", type="primary"):
            set_step(2)
            st.rerun()
        if col2.button(
            "진단 코멘트로 대본 수정",
            disabled=not bool(st.session_state.script_data.get("quality_report")),
            use_container_width=True,
        ):
            revise_current_script_from_quality_report(day_label, engine)
            st.rerun()
        if col3.button("현재 작업본 삭제"):
            delete_saved_script(st.session_state.saved_script_path)
            st.session_state.saved_script_path = None
            st.session_state.script_data = None
            st.session_state.subtitle_segments = []
            reset_from("script")
            st.success("현재 작업본을 삭제했습니다.")
            st.rerun()


def render_step_subtitles(engine: VideoEngine):
    st.header("2. 자막 검수")
    st.write("샘플 이미지 위에 자막을 얹어 문구, 타이밍, 위치를 검수한 뒤 확정합니다.")

    font_catalog = get_font_catalog()
    current_font_path = st.session_state.subtitle_settings.get("font_path")
    current_font_index = 0
    for index, item in enumerate(font_catalog):
        if item["path"] == current_font_path:
            current_font_index = index
            break

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.session_state.subtitle_settings["font_size"] = st.number_input(
            "폰트 크기(px)",
            min_value=40,
            max_value=120,
            value=int(st.session_state.subtitle_settings["font_size"]),
            step=2,
        )
    with col2:
        st.session_state.subtitle_settings["letter_spacing"] = st.number_input(
            "자간(px)",
            min_value=-10,
            max_value=40,
            value=int(st.session_state.subtitle_settings.get("letter_spacing", 0)),
            step=1,
            help="양수면 글자 간격이 넓어지고, 음수면 좁아집니다.",
        )
    with col3:
        current_position = st.session_state.subtitle_settings["position_mode"]
        st.session_state.subtitle_settings["position_mode"] = st.selectbox(
            "기본 자막 위치",
            ["bottom", "center", "top"],
            index=["bottom", "center", "top"].index(current_position),
        )
    with col4:
        if font_catalog:
            selected_font = st.selectbox(
                "폰트 / 굵기",
                font_catalog,
                index=current_font_index,
                format_func=lambda item: item["label"],
            )
            st.session_state.subtitle_settings["font_path"] = selected_font["path"]
            st.session_state.subtitle_settings["font_label"] = selected_font["family"]
            st.session_state.subtitle_settings["font_weight"] = selected_font["weight"]
            if len(font_catalog) == 1:
                st.caption("현재 설치된 폰트 굵기는 1개입니다. `assets/fonts`에 다른 weight 파일을 추가하면 선택지가 늘어납니다.")
        else:
            st.caption("선택 가능한 폰트가 없습니다.")

    render_overlay_template_editor(font_catalog)

    editor_df = build_subtitle_dataframe(st.session_state.subtitle_segments)
    edited_df = st.data_editor(
        editor_df,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "text": st.column_config.TextColumn("씬 원문", required=True),
            "start": st.column_config.NumberColumn("시작", min_value=0.0, step=0.1, format="%.1f"),
            "end": st.column_config.NumberColumn("종료", min_value=0.1, step=0.1, format="%.1f"),
            "position": st.column_config.SelectboxColumn("위치", options=["bottom", "center", "top"]),
        },
        key="subtitle_editor",
    )

    live_segments = collect_segments_from_editor(engine, edited_df)
    current_scene_key = "subtitle_current_scene_text"
    current_scene_index_key = "subtitle_current_scene_index"
    pending_scene_index = st.session_state.get(current_scene_index_key)
    if (
        live_segments
        and pending_scene_index is not None
        and 0 <= pending_scene_index < len(live_segments)
        and current_scene_key in st.session_state
    ):
        pending_scene_text = normalize_multiline_text(st.session_state.get(current_scene_key, ""))
        if pending_scene_text:
            live_segments[pending_scene_index]["text"] = pending_scene_text
            live_segments = rebalance_segments_by_text_length(engine, live_segments)

    if live_segments:
        max_index = len(live_segments) - 1
        current_index = min(st.session_state.subtitle_slide_index, max_index)
        st.session_state.subtitle_slide_index = current_index
    else:
        st.session_state.subtitle_slide_index = 0

    save_requested = st.button("자막 수정사항 저장")

    st.subheader("슬라이드 검수")
    if live_segments:
        nav_col1, nav_col2, nav_col3 = st.columns([1, 2, 1])
        if nav_col1.button("이전 씬", disabled=st.session_state.subtitle_slide_index <= 0, use_container_width=True):
            st.session_state.subtitle_segments = live_segments
            sync_script_data_with_segments()
            st.session_state.subtitle_slide_index -= 1
            st.rerun()
        nav_col2.markdown(
            f"<div style='text-align:center;padding-top:0.5rem;'>씬 {st.session_state.subtitle_slide_index + 1} / {len(live_segments)}</div>",
            unsafe_allow_html=True,
        )
        if nav_col3.button(
            "다음 씬",
            disabled=st.session_state.subtitle_slide_index >= len(live_segments) - 1,
            use_container_width=True,
        ):
            st.session_state.subtitle_segments = live_segments
            sync_script_data_with_segments()
            st.session_state.subtitle_slide_index += 1
            st.rerun()

        current_segment = live_segments[st.session_state.subtitle_slide_index]
        if (
            current_scene_key not in st.session_state
            or st.session_state.get(current_scene_index_key) != st.session_state.subtitle_slide_index
        ):
            st.session_state[current_scene_key] = current_segment["text"]
            st.session_state[current_scene_index_key] = st.session_state.subtitle_slide_index

        edit_col, preview_col = st.columns([0.95, 0.7])
        with edit_col:
            current_scene_text = st.text_area(
                "현재 씬 원문 / 줄바꿈 편집",
                key=current_scene_key,
                height=220,
                help="여기서 Enter로 줄바꿈을 직접 조정하면 오른쪽 미리보기에 바로 반영됩니다.",
            )
            current_segment["text"] = normalize_multiline_text(current_scene_text) or current_segment["text"]
            live_segments = rebalance_segments_by_text_length(engine, live_segments)
            current_segment = live_segments[st.session_state.subtitle_slide_index]
            st.caption("줄바꿈은 미리보기에 바로 반영됩니다. 별도 적용 버튼 없이 저장 또는 씬 이동을 하면 유지됩니다.")

        if save_requested:
            st.session_state.subtitle_segments = live_segments
            sync_script_data_with_segments()
            reset_from("subtitles")
            st.success("자막 수정사항을 저장했습니다.")
            st.rerun()

        scene_action_col1, scene_action_col2 = st.columns(2)
        is_last_scene = st.session_state.subtitle_slide_index >= len(live_segments) - 1
        if scene_action_col1.button(
            "현재 씬 뒤에 추가",
            key="add_scene_after_current",
            use_container_width=True,
            disabled=False,
        ):
            insertion_index = st.session_state.subtitle_slide_index + 1
            new_start = round(min(59.9, float(current_segment.get("end", 0.0))), 2)
            new_end = round(min(60.0, new_start + 1.0), 2)
            new_segment = {
                "text": "새 씬을 입력하세요",
                "start": new_start,
                "end": max(round(new_start + 0.1, 2), new_end),
                "position": current_segment.get("position", st.session_state.subtitle_settings["position_mode"]),
            }
            if is_last_scene:
                live_segments.append(new_segment)
            else:
                live_segments.insert(insertion_index, new_segment)
            live_segments = rebalance_segments_by_text_length(engine, live_segments)
            st.session_state.subtitle_segments = live_segments
            sync_script_data_with_segments()
            st.session_state.subtitle_slide_index = len(live_segments) - 1 if is_last_scene else insertion_index
            reset_from("subtitles")
            st.rerun()

        if scene_action_col2.button("현재 씬 삭제", use_container_width=True, disabled=len(live_segments) <= 1):
            delete_index = st.session_state.subtitle_slide_index
            live_segments.pop(delete_index)
            live_segments = rebalance_segments_by_text_length(engine, live_segments)
            st.session_state.subtitle_segments = live_segments
            sync_script_data_with_segments()
            st.session_state.subtitle_slide_index = min(delete_index, len(live_segments) - 1)
            reset_from("subtitles")
            st.rerun()

        slide_preview_name = f"subtitle_slide_{st.session_state.subtitle_slide_index + 1}.png"
        slide_preview_path = engine.create_slide_preview_image(
            current_segment,
            st.session_state.subtitle_settings,
            get_overlay_template()["elements"],
            slide_preview_name,
        )
        st.session_state.preview_image_path = slide_preview_path

        with preview_col:
            st.image(
                slide_preview_path,
                caption=f"9:16 쇼츠 비율 미리보기 - 씬 {st.session_state.subtitle_slide_index + 1}",
                width=320,
            )
        st.text_area(
            "현재 씬 전체 원문",
            value=current_segment["text"],
            height=140,
            disabled=True,
            key=f"current_scene_full_text_{st.session_state.subtitle_slide_index}",
        )

        st.subheader("전체 씬 미리보기")
        gallery_columns = st.columns(min(3, len(live_segments)))
        for index, segment in enumerate(live_segments):
            gallery_path = engine.create_slide_preview_image(
                segment,
                st.session_state.subtitle_settings,
                get_overlay_template()["elements"],
                f"subtitle_gallery_{index + 1}.png",
            )
            with gallery_columns[index % len(gallery_columns)]:
                st.image(
                    gallery_path,
                    caption=f"씬 {index + 1}",
                    width=180,
                )
                st.text_area(
                    f"씬 {index + 1} 전체 원문",
                    value=segment["text"],
                    height=140,
                    disabled=True,
                    key=f"gallery_scene_full_text_{index}",
                )
    else:
        st.info("슬라이드 검수를 하려면 자막 문장이 필요합니다.")

    if st.button("자막 검수 확정"):
        if not live_segments:
            st.error("확정할 자막이 없습니다.")
            return
        st.session_state.subtitle_segments = live_segments
        sync_script_data_with_segments()
        reset_from("subtitles")
        st.success("자막 검수가 확정되었습니다. 이제 TTS를 생성할 수 있습니다.")
        set_step(3)
        st.rerun()


def render_step_tts(engine: VideoEngine):
    st.header("3. TTS 생성")
    tts_text = build_tts_text(st.session_state.subtitle_segments)
    if not tts_text and st.session_state.script_data:
        tts_text = " ".join(st.session_state.script_data.get("full_script", "").replace("\n", " ").split()).strip()
    st.text_area("TTS 생성 대상 텍스트", value=tts_text, height=180, disabled=True)

    if st.button("ElevenLabs TTS 생성", type="primary"):
        if not has_env("ELEVENLABS_API_KEY"):
            st.error("ELEVENLABS_API_KEY가 설정되어 있지 않습니다.")
            return

        generator = ContentGenerator()
        audio_path = os.path.join("data", f"tts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3")
        with st.status("TTS를 생성 중입니다...", expanded=True):
            generator.generate_audio(tts_text, audio_path)
            duration = engine.get_audio_duration(audio_path)
            if duration > 60:
                os.remove(audio_path)
                st.error("생성된 TTS 길이가 60초를 초과했습니다. 자막 길이를 줄인 뒤 다시 시도하세요.")
                return
            st.session_state.tts_audio_path = audio_path
            st.session_state.tts_duration = duration
            st.session_state.subtitle_segments = engine.scale_segments_to_duration(
                st.session_state.subtitle_segments,
                duration,
            )
            reset_from("tts")
        st.success(f"TTS 생성 완료: {duration:.1f}초")
        set_step(4)
        st.rerun()

    if st.session_state.tts_audio_path and os.path.exists(st.session_state.tts_audio_path):
        st.audio(st.session_state.tts_audio_path)
        st.caption(f"실제 음성 길이: {st.session_state.tts_duration:.1f}초")


def render_step_background():
    st.header("4. 배경 선택 및 업로드")
    mode = st.radio(
        "배경 영상 소스",
        ["씬별 자동 배경(Pexels)", "프로젝트 배경 선택", "파일 업로드"],
        key="background_mode",
    )

    selected_path = None
    selected_paths = None
    if mode == "씬별 자동 배경(Pexels)":
        visuals = st.session_state.script_data.get("visuals", []) if st.session_state.script_data else []
        if visuals:
            st.write("씬별 배경 검색 기준")
            for index, visual in enumerate(visuals, start=1):
                st.write(f"{index}. {visual}")
        else:
            st.warning("씬별 배경 기준 문장이 없어 자동 배경 매칭이 어렵습니다.")
    elif mode == "프로젝트 배경 선택":
        options = get_background_options()
        if not options:
            st.error("선택 가능한 배경 영상이 없습니다.")
            return
        selected_path = st.selectbox("배경 영상 선택", options, format_func=lambda value: os.path.basename(value))
        st.video(selected_path)
    else:
        uploaded_file = st.file_uploader("배경 영상 업로드", type=["mp4", "mov", "m4v"])
        if uploaded_file:
            selected_path = save_uploaded_background(uploaded_file)
            st.video(selected_path)

    if st.button("배경 영상 확정", type="primary"):
        if mode == "씬별 자동 배경(Pexels)":
            if not has_env("PEXELS_API_KEY"):
                st.error("씬별 자동 배경은 PEXELS_API_KEY가 필요합니다.")
                return
            visuals = st.session_state.script_data.get("visuals", []) if st.session_state.script_data else []
            if not visuals:
                st.error("씬별 배경 기준이 없어 자동 배경을 생성할 수 없습니다.")
                return
            with st.status("씬별 배경 영상을 찾는 중입니다...", expanded=True):
                downloader = PexelsDownloader()
                scene_paths = downloader.search_scene_backgrounds(visuals)
                valid_paths = [path for path in scene_paths if path and os.path.exists(path)]
                if len(valid_paths) != len(visuals):
                    st.error("일부 씬 배경 영상을 찾지 못했습니다. 검색어 또는 API 상태를 확인하세요.")
                    return
                selected_paths = scene_paths
                st.session_state.selected_background_path = selected_paths
        else:
            if not selected_path:
                st.error("배경 영상을 먼저 선택하거나 업로드하세요.")
                return
            st.session_state.selected_background_path = selected_path

        st.session_state.background_mode_value = mode
        reset_from("background")
        st.success("배경 영상이 확정되었습니다.")
        set_step(5)
        st.rerun()


def render_step_render(engine: VideoEngine):
    st.header("5. 영상 자동 편집")
    st.write("확정된 자막, TTS, 배경 영상을 사용해 최종 쇼츠를 렌더링합니다.")

    if isinstance(st.session_state.selected_background_path, list):
        st.text(f"배경 영상: 씬별 자동 배경 {len(st.session_state.selected_background_path)}개")
    else:
        st.text(f"배경 영상: {os.path.basename(st.session_state.selected_background_path)}")
    st.text(f"TTS 길이: {st.session_state.tts_duration:.1f}초")

    if st.button("최종 영상 렌더링", type="primary"):
        with st.status("최종 영상을 렌더링 중입니다...", expanded=True):
            output_name = f"shorts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            final_path = engine.create_shorts(
                st.session_state.selected_background_path,
                st.session_state.tts_audio_path,
                st.session_state.subtitle_segments,
                st.session_state.subtitle_settings,
                get_overlay_template()["elements"],
                output_name,
            )
            st.session_state.final_video_path = final_path
            reset_from("render")
        st.success("최종 영상 렌더링이 완료되었습니다.")
        set_step(6)
        st.rerun()

    if st.session_state.final_video_path and os.path.exists(st.session_state.final_video_path):
        st.video(st.session_state.final_video_path)


def render_step_approve(day_label: str):
    st.header("6. 최종 승인")
    st.write("최종 승인된 영상만 YouTube에 비공개로 업로드됩니다.")

    if st.session_state.final_video_path and os.path.exists(st.session_state.final_video_path):
        st.video(st.session_state.final_video_path)

    current_source_text = get_current_script_source_text()
    metadata_is_stale = bool(current_source_text) and st.session_state.metadata_source_text != current_source_text
    metadata_missing = not st.session_state.title_input.strip() or not st.session_state.description_input.strip()

    if metadata_is_stale or metadata_missing:
        success, message = generate_upload_metadata(day_label)
        if success:
            st.info(message)
        else:
            st.warning(message)
    elif st.session_state.metadata_generated_at:
        st.caption(f"메타데이터 생성 시각: {st.session_state.metadata_generated_at}")

    if metadata_is_stale:
        st.warning("자막 또는 대본이 바뀌어 제목과 설명을 최신 상태로 다시 생성했습니다.")

    col1, col2 = st.columns([1, 1.2])
    if col1.button("제목/설명 다시 생성"):
        success, message = generate_upload_metadata(day_label)
        if success:
            st.success(message)
            st.rerun()
        st.error(message)

    if st.session_state.metadata_generated_at:
        col2.caption(f"최신 생성 시각: {st.session_state.metadata_generated_at}")

    st.text_input("업로드 제목", key="title_input")
    st.text_area("업로드 설명", key="description_input", height=160)
    st.caption("제목과 설명은 현재 확정 대본 기준 초안입니다. 승인 전 자유롭게 수정할 수 있습니다.")

    if st.button("최종 승인", type="primary"):
        st.session_state.final_video_approved = True
        st.session_state.approved_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.success("영상이 최종 승인되었습니다.")
        set_step(7)
        st.rerun()

    if st.session_state.approved_at:
        st.caption(f"승인 시각: {st.session_state.approved_at}")


def render_step_upload():
    st.header("7. 유튜브 비공개 업로드")
    st.info("업로드 공개 상태는 항상 비공개입니다.")

    if st.session_state.final_video_path and os.path.exists(st.session_state.final_video_path):
        st.video(st.session_state.final_video_path)

    if st.button("최종 승인본 비공개 업로드", type="primary"):
        logs = []
        log_container = st.empty()

        def update_log(message: str):
            logs.append(f"- {message}")
            log_container.info("\n".join(logs))

        with st.status("YouTube 비공개 업로드 진행 중...", expanded=True) as status:
            uploader = YouTubeUploader()
            success = uploader.upload_video(
                st.session_state.final_video_path,
                st.session_state.title_input,
                st.session_state.description_input,
                privacy="private",
                log_callback=update_log,
            )
            if success:
                status.update(label="비공개 업로드 완료", state="complete", expanded=False)
                st.success("최종 승인본을 비공개로 업로드했습니다.")
            else:
                status.update(label="업로드 실패", state="error", expanded=True)


def main():
    ensure_dirs()
    init_state()

    engine = VideoEngine()
    day_label = get_day_label()

    st.title("🎬 YouTube Shorts 자동화 관리자")
    st.caption("대본 작성부터 더미 자막 검수, TTS, 편집, 최종 승인, 비공개 업로드까지 단계형으로 진행합니다.")

    render_sidebar()
    render_step_navigation()
    st.markdown("---")

    current_step = st.session_state.current_step
    if current_step == 1:
        render_step_script(day_label, engine)
    elif current_step == 2:
        render_step_subtitles(engine)
    elif current_step == 3:
        render_step_tts(engine)
    elif current_step == 4:
        render_step_background()
    elif current_step == 5:
        render_step_render(engine)
    elif current_step == 6:
        render_step_approve(day_label)
    elif current_step == 7:
        render_step_upload()


if __name__ == "__main__":
    main()

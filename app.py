import asyncio
import os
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
DUMMY_BG_PATH = os.path.join("assets", "backgrounds", "test_bg.mp4")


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


def ensure_dirs():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(SCRIPT_DIR, exist_ok=True)


def init_state():
    default_font_path = os.path.join("assets", "fonts", "Pretendard-SemiBold.otf")
    defaults = {
        "current_step": 1,
        "script_data": None,
        "subtitle_segments": [],
        "subtitle_settings": {
            "font_size": 80,
            "chars_per_line": 0,
            "max_lines": 0,
            "position_mode": "center",
            "font_path": default_font_path,
            "font_label": "Pretendard",
            "font_weight": "SemiBold",
        },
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
        "saved_script_path": None,
        "subtitle_slide_index": 0,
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
            "subtitle_slide_index",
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


def save_uploaded_background(uploaded_file) -> str:
    ext = os.path.splitext(uploaded_file.name)[1] or ".mp4"
    filename = f"uploaded_bg_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
    save_path = os.path.join(UPLOAD_DIR, filename)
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


def delete_saved_script(path: str | None):
    if path and os.path.exists(path):
        os.remove(path)


def collect_segments_from_editor(engine: VideoEngine, edited_df: pd.DataFrame) -> list[dict]:
    segments = edited_df.fillna("").to_dict("records")
    cleaned = []
    for row in segments:
        text = str(row.get("text", "")).strip()
        if not text:
            continue
        cleaned.append(
            {
                "text": " ".join(text.replace("\n", " ").split()),
                "start": float(row.get("start", 0.0)),
                "end": float(row.get("end", 0.1)),
                "position": row.get("position") or st.session_state.subtitle_settings["position_mode"],
            }
        )
    return engine.scale_segments_to_duration(cleaned, engine.get_segments_duration(cleaned))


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


def build_tts_text(segments: list[dict]) -> str:
    return " ".join(segment["text"].strip() for segment in segments if segment["text"].strip())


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
    topic = st.text_input(
        "대본 주제",
        value=f"{day_label}에 어울리는 직장인 위로 한마디",
        key="topic_input",
    )

    if st.button("OpenAI로 대본 생성", type="primary"):
        if not has_env("OPENAI_API_KEY"):
            st.error("OPENAI_API_KEY가 설정되어 있지 않습니다.")
            return

        generator = ContentGenerator()
        with st.status("대본과 자막 씬을 생성 중입니다...", expanded=True):
            if st.session_state.saved_script_path:
                delete_saved_script(st.session_state.saved_script_path)
            script_data = generator.generate_script(topic=topic, day_of_week=day_label)
            subtitle_segments = engine.build_segments_from_scenes(
                script_data["scenes"],
                script_data["estimated_duration_seconds"],
                default_position=st.session_state.subtitle_settings["position_mode"],
            )
            st.session_state.script_data = script_data
            st.session_state.subtitle_segments = subtitle_segments
            st.session_state.title_input = script_data["title"]
            st.session_state.description_input = f"{script_data['full_script']}\n\n#shorts"
            st.session_state.saved_script_path = save_script_snapshot(script_data)
            reset_from("subtitles")
        st.success("대본 생성이 완료되었습니다.")
        st.session_state.subtitle_slide_index = 0

    if st.session_state.script_data:
        st.subheader("생성 결과")
        st.text_input("제목 초안", value=st.session_state.script_data["title"], disabled=True)
        st.text_area("전체 대본", value=st.session_state.script_data["full_script"], height=180, disabled=True)
        if st.session_state.saved_script_path:
            st.caption(f"자동 저장됨: {st.session_state.saved_script_path}")
        col1, col2 = st.columns(2)
        if col1.button("자막 검수 페이지로 이동", type="primary"):
            set_step(2)
            st.rerun()
        if col2.button("저장된 대본 삭제"):
            delete_saved_script(st.session_state.saved_script_path)
            st.session_state.saved_script_path = None
            st.session_state.script_data = None
            st.session_state.subtitle_segments = []
            reset_from("script")
            st.success("저장된 대본과 현재 생성 결과를 삭제했습니다.")
            st.rerun()
        st.write("씬 초안")
        for index, scene in enumerate(st.session_state.script_data["scenes"], start=1):
            visual = ""
            if index - 1 < len(st.session_state.script_data.get("visuals", [])):
                visual = st.session_state.script_data["visuals"][index - 1]
            st.write(f"{index}. {scene}")
            if visual:
                st.caption(f"배경 기준: {visual}")


def render_step_subtitles(engine: VideoEngine):
    st.header("2. 자막 검수")
    st.write("샘플 이미지 위에 자막을 얹어 문구, 타이밍, 위치를 검수한 뒤 확정합니다.")

    source_scenes = [
        " ".join(str(scene).replace("\n", " ").split())
        for scene in (st.session_state.script_data or {}).get("scenes", [])
        if str(scene).strip()
    ]
    current_segments = st.session_state.subtitle_segments or []
    if source_scenes and current_segments and len(source_scenes) == len(current_segments):
        synced_segments = []
        sync_needed = False
        for index, segment in enumerate(current_segments):
            current_text = " ".join(str(segment.get("text", "")).replace("\n", " ").split())
            source_text = source_scenes[index]
            if source_text.startswith(current_text) and current_text != source_text:
                sync_needed = True
                synced_segments.append({**segment, "text": source_text})
            else:
                synced_segments.append({**segment, "text": current_text})
        if sync_needed:
            st.session_state.subtitle_segments = synced_segments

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
        st.session_state.subtitle_settings["chars_per_line"] = st.number_input(
            "한 줄 글자수 제한",
            min_value=0,
            max_value=24,
            value=int(st.session_state.subtitle_settings["chars_per_line"]),
            step=1,
            help="0이면 글자수 제한 없이 캡션 영역에서 단어 단위로 줄바꿈합니다.",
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
        else:
            st.caption("선택 가능한 폰트가 없습니다.")

    editor_df = build_subtitle_dataframe(st.session_state.subtitle_segments)
    edited_df = st.data_editor(
        editor_df,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "text": st.column_config.TextColumn("자막 문구", required=True),
            "start": st.column_config.NumberColumn("시작", min_value=0.0, step=0.1, format="%.1f"),
            "end": st.column_config.NumberColumn("종료", min_value=0.1, step=0.1, format="%.1f"),
            "position": st.column_config.SelectboxColumn("위치", options=["bottom", "center", "top"]),
        },
        key="subtitle_editor",
    )

    live_segments = collect_segments_from_editor(engine, edited_df)
    if live_segments:
        max_index = len(live_segments) - 1
        current_index = min(st.session_state.subtitle_slide_index, max_index)
        st.session_state.subtitle_slide_index = current_index
    else:
        st.session_state.subtitle_slide_index = 0

    if st.button("자막 수정사항 저장"):
        st.session_state.subtitle_segments = live_segments
        reset_from("subtitles")
        st.success("자막 수정사항을 저장했습니다.")
        st.rerun()

    st.subheader("슬라이드 검수")
    if live_segments:
        nav_col1, nav_col2, nav_col3 = st.columns([1, 2, 1])
        if nav_col1.button("이전 씬", disabled=st.session_state.subtitle_slide_index <= 0, use_container_width=True):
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
            st.session_state.subtitle_slide_index += 1
            st.rerun()

        current_segment = live_segments[st.session_state.subtitle_slide_index]
        slide_preview_name = f"subtitle_slide_{st.session_state.subtitle_slide_index + 1}.png"
        slide_preview_path = engine.create_slide_preview_image(
            current_segment,
            st.session_state.subtitle_settings,
            slide_preview_name,
        )
        st.session_state.preview_image_path = slide_preview_path

        _, preview_col, _ = st.columns([1, 0.55, 1])
        with preview_col:
            st.image(
                slide_preview_path,
                caption=f"9:16 쇼츠 비율 미리보기 - 씬 {st.session_state.subtitle_slide_index + 1}",
                width=320,
            )
        st.text_area(
            "현재 씬 전체 원문",
            value=current_segment["text"].replace(chr(10), " "),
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
                    value=segment["text"].replace("\n", " "),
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
        reset_from("subtitles")
        st.success("자막 검수가 확정되었습니다. 이제 TTS를 생성할 수 있습니다.")
        set_step(3)
        st.rerun()


def render_step_tts(engine: VideoEngine):
    st.header("3. TTS 생성")
    tts_text = ""
    if st.session_state.script_data:
        tts_text = st.session_state.script_data.get("full_script", "").strip()
    if not tts_text:
        tts_text = build_tts_text(st.session_state.subtitle_segments)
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
                output_name,
            )
            st.session_state.final_video_path = final_path
            reset_from("render")
        st.success("최종 영상 렌더링이 완료되었습니다.")
        set_step(6)
        st.rerun()

    if st.session_state.final_video_path and os.path.exists(st.session_state.final_video_path):
        st.video(st.session_state.final_video_path)


def render_step_approve():
    st.header("6. 최종 승인")
    st.write("최종 승인된 영상만 YouTube에 비공개로 업로드됩니다.")

    if st.session_state.final_video_path and os.path.exists(st.session_state.final_video_path):
        st.video(st.session_state.final_video_path)

    st.text_input("업로드 제목", key="title_input")
    st.text_area("업로드 설명", key="description_input", height=160)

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
        render_step_approve()
    elif current_step == 7:
        render_step_upload()


if __name__ == "__main__":
    main()

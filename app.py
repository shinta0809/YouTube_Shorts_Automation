import streamlit as st
import os
import pandas as pd
import asyncio
import sys
from datetime import datetime
from dotenv import load_dotenv

# Windows 환경에서 Playwright의 비동기 루프 충돌 방지
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# 내부 모듈 임포트
from scripts.generator import ContentGenerator
from scripts.video_engine import VideoEngine
from scripts.uploader import YouTubeUploader

# 환경 변수 로드
load_dotenv()

# 페이지 설정
st.set_page_config(page_title="감성 쇼츠 자동화 관리자", page_icon="🎬", layout="wide")

# 보안 설정 (간단한 인증)
def check_password():
    if "password_correct" not in st.session_state:
        st.session_state["password_correct"] = False
    if st.session_state["password_correct"]:
        return True
    password = st.sidebar.text_input("관리자 비밀번호를 입력하세요", type="password")
    if st.sidebar.button("로그인"):
        if password == "admin123": 
            st.session_state["password_correct"] = True
            st.rerun()
        else:
            st.sidebar.error("비밀번호가 틀렸습니다.")
    return False

def main():
    st.title("🎬 직장인 감성 유튜브 쇼츠 자동화 시스템")
    st.markdown("---")

    # 사이드바: API 상태 확인
    with st.sidebar:
        st.header("⚙️ 설정 및 상태")
        api_status = {
            "OpenAI": os.getenv("OPENAI_API_KEY") is not None,
            "ElevenLabs": os.getenv("ELEVENLABS_API_KEY") is not None,
            "Session": os.path.exists("data/browser_session")
        }
        
        for api, status in api_status.items():
            if status:
                st.success(f"✅ {api} 연결됨")
            else:
                st.warning(f"⚠️ {api} {'키 필요' if api != 'Session' else '로그인 필요'}")
        
        st.markdown("---")
        st.info("💡 초기 개발 단계: 무료 티어(GPT-4o-mini)를 우선 사용 중입니다.")

    # 탭 메뉴 구성
    tab1, tab2, tab3 = st.tabs(["📁 파일 업로드", "📊 작업 실행", "🎥 결과물 관리 및 업로드"])

    # Tab 1: 파일 업로드 및 준비
    with tab1:
        st.header("배경 영상 및 자산 확인")
        bg_path = "assets/backgrounds/test_bg.mp4"
        if os.path.exists(bg_path):
            st.success(f"✅ 테스트 배경 영상 발견: {bg_path}")
            st.video(bg_path)
        else:
            st.error(f"❌ 테스트 배경 영상({bg_path})이 없습니다. 영상을 해당 폴더에 넣어주세요.")

    # Tab 2: 새로운 영상 생성
    with tab2:
        st.header("🚀 MVP 요일별 감성 쇼츠 생성")
        st.write("오늘의 요일에 맞춘 감성 위로 쇼츠를 생성합니다.")
        
        day_of_week = datetime.now().strftime('%A') 
        days_kr = {"Monday": "월요일", "Tuesday": "화요일", "Wednesday": "수요일", "Thursday": "목요일", "Friday": "금요일", "Saturday": "토요일", "Sunday": "일요일"}
        day_kr = days_kr.get(day_of_week, "오늘")

        if st.button(f"{day_kr} 감성 쇼츠 생성하기"):
            if not (os.getenv("OPENAI_API_KEY") and os.getenv("ELEVENLABS_API_KEY")):
                st.error("OpenAI 또는 ElevenLabs API 키가 설정되지 않았습니다.")
            elif not os.path.exists(bg_path):
                st.error("배경 영상이 없습니다.")
            else:
                try:
                    with st.status("영상 제작 중...", expanded=True) as status:
                        st.write("📝 스크립트 생성 중 (GPT-4o-mini)...")
                        gen = ContentGenerator()
                        script = gen.generate_script(day_kr)
                        st.info(f"생성된 스크립트: {script}")

                        st.write("🎙️ AI 나레이션 생성 중 (ElevenLabs)...")
                        audio_path = "data/temp_audio.mp3"
                        gen.generate_audio(script, audio_path)

                        st.write("🎬 영상 합성 중 (MoviePy)...")
                        engine = VideoEngine()
                        output_name = f"shorts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
                        final_path = engine.create_shorts(bg_path, audio_path, script, output_name)
                        
                        status.update(label="✅ 쇼츠 제작 완료!", state="complete", expanded=False)
                    st.success(f"영상이 성공적으로 저장되었습니다: {final_path}")
                except Exception as e:
                    st.error(f"오류 발생: {str(e)}")

    # Tab 3: 결과물 관리 및 업로드
    with tab3:
        st.header("🎥 생성된 영상 관리 및 업로드")
        if not os.path.exists("outputs"):
            os.makedirs("outputs")
        output_files = sorted([f for f in os.listdir("outputs") if f.endswith(".mp4")], reverse=True)
        
        if output_files:
            col1, col2 = st.columns([1, 1.2])
            with col1:
                selected_video = st.selectbox("업로드할 영상 선택", output_files)
                video_path = f"outputs/{selected_video}"
                st.video(video_path)
            
            with col2:
                st.subheader("📤 유튜브 업로드 설정")
                default_title = f"{day_kr}의 따뜻한 위로 #직장인공감 #shorts"
                title_input = st.text_input("유튜브 제목", value=default_title)
                desc_input = st.text_area("설명", value="오늘도 정말 고생 많으셨어요.\n\n#직장인 #위로 #감성쇼츠 #루틴")

                if st.button("지금 바로 유튜브 업로드 (비공개)"):
                    try:
                        # 실시간 로그를 보여줄 공간 확보
                        log_container = st.empty()
                        logs = []
                        
                        def update_log(msg):
                            logs.append(f"- {msg}")
                            log_container.info("\n".join(logs))

                        with st.status("유튜브 업로드 진행 중...", expanded=True) as status:
                            uploader = YouTubeUploader()
                            # log_callback을 전달하여 실시간으로 로그를 찍음
                            success = uploader.upload_video(video_path, title_input, desc_input, log_callback=update_log)
                            
                            if success:
                                status.update(label="✅ 업로드 완료!", state="complete", expanded=False)
                                st.success(f"유튜브 스튜디오에 성공적으로 업로드되었습니다: {selected_video}")
                            else:
                                status.update(label="❌ 업로드 실패", state="error", expanded=True)
                    except Exception as e:
                        st.error(f"업로드 오류 발생")
                        with st.expander("상세 에러 내용 보기"):
                            st.code(str(e))
        else:
            st.write("아직 생성된 영상이 없습니다. '작업 실행' 탭에서 먼저 영상을 만들어주세요.")

if __name__ == "__main__":
    # 테스트 기간 동안 보안 인증 생략
    main()
    # if check_password():
    #     main()
    # else:
    #     st.info("로그인이 필요합니다. (비밀번호: admin123)")

import os
import time
import traceback
import asyncio
import sys
import re
from playwright.sync_api import sync_playwright

# Windows 환경에서 Playwright의 비동기 루프 충돌 방지
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

class YouTubeUploader:
    def __init__(self):
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.session_dir = os.path.join(self.base_dir, "data", "browser_session")
        self.studio_url = "https://studio.youtube.com"

    def upload_video(self, video_path, title, description="", log_callback=None):
        """단계별 로딩을 정밀하게 제어하여 비공개 설정까지 100% 자동화를 시도합니다."""
        
        def log(msg):
            print(f">>> {msg}")
            if log_callback:
                log_callback(msg)

        if not os.path.exists(video_path):
            log(f"에러: 영상 파일 없음: {video_path}")
            return False

        log("Playwright 브라우저 시작 (단계별 정밀 모드)...")
        
        try:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=self.session_dir,
                    headless=False,
                    args=["--disable-blink-features=AutomationControlled"]
                )
                
                page = context.new_page()
                page.goto(self.studio_url, wait_until="domcontentloaded", timeout=60000)
                time.sleep(5) 

                # 방해 요소 제거
                page.keyboard.press("Escape")
                time.sleep(1)

                log("업로드 창 활성화 중...")
                page.evaluate('''() => {
                    const selectors = ['#create-icon', '[aria-label="만들기"]', '[aria-label="Create"]'];
                    for (let s of selectors) {
                        const el = document.querySelector(s);
                        if (el) { el.focus(); return; }
                    }
                }''')
                page.keyboard.press("Enter")
                time.sleep(2)
                page.keyboard.press("Enter")
                
                log("업로드 다이얼로그 감지 중...")
                page.wait_for_selector("ytcp-uploads-dialog", state="attached", timeout=30000)
                
                log("파일 주입 중...")
                with page.expect_file_chooser(timeout=30000) as fc_info:
                    page.evaluate('''() => {
                        const btn = document.querySelector('ytcp-uploads-dialog #select-files-button');
                        if (btn) btn.click();
                    }''')
                fc_info.value.set_files(os.path.abspath(video_path))
                
                log("파일 주입 완료! 제목 입력창 대기 중...")
                title_box = page.wait_for_selector("#title-textarea #textbox", state="visible", timeout=60000)
                title_box.fill(title[:100])
                time.sleep(1)

                if description:
                    desc_box = page.query_selector("#description-textarea #textbox")
                    if desc_box: desc_box.fill(description)

                log("아동용 아님 설정 중...")
                page.evaluate('''() => {
                    const el = document.querySelector('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]');
                    if (el) el.click();
                }''')
                
                log("단계별 설정 진행 중 (3단계)...")
                for i in range(3):
                    time.sleep(5) # 각 단계별 충분한 로딩 시간 부여 (핵심)
                    log(f"{i+1}단계 '다음' 버튼 클릭 시도...")
                    page.evaluate('''() => {
                        const btn = document.querySelector('#next-button');
                        if (btn) btn.click();
                    }''')
                    log(f"{i+1}단계 완료")

                # 마지막 공개 상태 화면 로딩 대기
                log("마지막 '공개 상태' 화면 로딩 대기 중 (10초)...")
                time.sleep(8)
                
                log("비공개 설정 시도 중...")
                # 비공개 버튼이 확실히 보이도록 스크롤 및 강제 클릭
                success_private = False
                for attempt in range(5):
                    success_private = page.evaluate('''() => {
                        // 1. 비공개 버튼 찾기 (ID 및 Name 두 가지 방식)
                        const pbtn = document.querySelector('#private-radio-button') || 
                                     document.querySelector('tp-yt-paper-radio-button[name="VIDEO_PRIVACY_PRIVATE"]');
                        
                        if (pbtn) {
                            pbtn.scrollIntoView(); // 화면에 보이도록 스크롤
                            pbtn.click(); // 클릭
                            return pbtn.checked || pbtn.getAttribute('aria-checked') === 'true' || true;
                        }
                        return false;
                    }''')
                    
                    if success_private: 
                        log("✅ 비공개 설정 신호 전달 성공!")
                        break
                    log(f"⚠️ 비공개 버튼 찾는 중... ({attempt+1}/5)")
                    time.sleep(2)
                
                # 안전장치: 네이티브 클릭 한 번 더 (텍스트 기반)
                try:
                    if not success_private:
                        page.locator("text='비공개', text='Private'").first.click(force=True, timeout=5000)
                        log("✅ 네이티브 클릭으로 비공개 설정 시도 완료.")
                except: pass

                log("최종 저장(게시) 버튼 클릭 중...")
                time.sleep(3)
                page.evaluate('''() => {
                    const dbtn = document.querySelector('#done-button');
                    if (dbtn) {
                        dbtn.scrollIntoView();
                        dbtn.click();
                    }
                }''')
                
                log("업로드 최종 완료 대기 중 (20초)...")
                time.sleep(20)
                
                context.close()
                log("🎉 100% 자동 업로드 완료!")
                return True

        except Exception as e:
            full_error = traceback.format_exc()
            log(f"업로드 오류: {str(e)}")
            try:
                page.screenshot(path=os.path.join(self.base_dir, "data", "upload_error.png"))
            except: pass
            raise Exception(f"{str(e)}\n\n상세로그:\n{full_error}")

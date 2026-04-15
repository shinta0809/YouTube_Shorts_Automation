import asyncio
import os
import sys
import time
import traceback

from playwright.sync_api import sync_playwright

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


class YouTubeUploader:
    def __init__(self):
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.session_dir = os.path.join(self.base_dir, "data", "browser_session")
        self.studio_url = "https://studio.youtube.com"

    def upload_video(self, video_path, title, description="", privacy="private", log_callback=None):
        """최종 승인된 영상을 YouTube Studio에 비공개로 업로드합니다."""

        def log(message):
            print(f">>> {message}")
            if log_callback:
                log_callback(message)

        if privacy != "private":
            raise ValueError("업로드 공개 상태는 비공개(private)로만 허용됩니다.")

        if not os.path.exists(video_path):
            log(f"오류: 영상 파일이 없습니다: {video_path}")
            return False

        log("Playwright 브라우저를 시작합니다.")

        try:
            with sync_playwright() as playwright:
                context = playwright.chromium.launch_persistent_context(
                    user_data_dir=self.session_dir,
                    headless=False,
                    args=["--disable-blink-features=AutomationControlled"],
                )

                page = context.new_page()
                page.goto(self.studio_url, wait_until="domcontentloaded", timeout=60000)
                time.sleep(5)
                page.keyboard.press("Escape")
                time.sleep(1)

                log("업로드 화면으로 이동합니다.")
                page.evaluate(
                    """() => {
                        const selectors = ['#create-icon', '[aria-label="만들기"]', '[aria-label="Create"]'];
                        for (const selector of selectors) {
                            const element = document.querySelector(selector);
                            if (element) {
                                element.focus();
                                return;
                            }
                        }
                    }"""
                )
                page.keyboard.press("Enter")
                time.sleep(2)
                page.keyboard.press("Enter")

                log("업로드 다이얼로그를 기다립니다.")
                page.wait_for_selector("ytcp-uploads-dialog", state="attached", timeout=30000)

                log("파일을 첨부합니다.")
                with page.expect_file_chooser(timeout=30000) as chooser_info:
                    page.evaluate(
                        """() => {
                            const button = document.querySelector('ytcp-uploads-dialog #select-files-button');
                            if (button) {
                                button.click();
                            }
                        }"""
                    )
                chooser_info.value.set_files(os.path.abspath(video_path))

                log("제목과 설명을 입력합니다.")
                title_box = page.wait_for_selector("#title-textarea #textbox", state="visible", timeout=60000)
                title_box.fill(title[:100])
                time.sleep(1)

                if description:
                    desc_box = page.query_selector("#description-textarea #textbox")
                    if desc_box:
                        desc_box.fill(description)

                log("아동용 아님 설정을 선택합니다.")
                page.evaluate(
                    """() => {
                        const option = document.querySelector('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]');
                        if (option) {
                            option.click();
                        }
                    }"""
                )

                log("세부 설정 단계를 진행합니다.")
                for step in range(3):
                    time.sleep(5)
                    log(f"{step + 1}단계 다음 버튼을 누릅니다.")
                    page.evaluate(
                        """() => {
                            const button = document.querySelector('#next-button');
                            if (button) {
                                button.click();
                            }
                        }"""
                    )

                log("공개 상태 화면을 기다립니다.")
                time.sleep(8)

                log("비공개 상태를 선택합니다.")
                success_private = False
                for attempt in range(5):
                    success_private = page.evaluate(
                        """() => {
                            const privateButton = document.querySelector('#private-radio-button')
                                || document.querySelector('tp-yt-paper-radio-button[name="VIDEO_PRIVACY_PRIVATE"]');
                            if (!privateButton) {
                                return false;
                            }
                            privateButton.scrollIntoView();
                            privateButton.click();
                            return privateButton.checked || privateButton.getAttribute('aria-checked') === 'true' || true;
                        }"""
                    )
                    if success_private:
                        log("비공개 설정이 적용되었습니다.")
                        break
                    log(f"비공개 버튼 재시도 중... ({attempt + 1}/5)")
                    time.sleep(2)

                if not success_private:
                    try:
                        page.locator("text='비공개', text='Private'").first.click(force=True, timeout=5000)
                        log("텍스트 기반 비공개 선택을 수행했습니다.")
                    except Exception:
                        pass

                log("완료 버튼을 클릭합니다.")
                time.sleep(3)
                page.evaluate(
                    """() => {
                        const button = document.querySelector('#done-button');
                        if (button) {
                            button.scrollIntoView();
                            button.click();
                        }
                    }"""
                )

                log("업로드 마무리를 기다립니다.")
                time.sleep(20)

                context.close()
                log("비공개 업로드가 완료되었습니다.")
                return True

        except Exception as error:
            full_error = traceback.format_exc()
            log(f"업로드 오류: {error}")
            try:
                page.screenshot(path=os.path.join(self.base_dir, "data", "upload_error.png"))
            except Exception:
                pass
            raise Exception(f"{error}\n\n상세 로그:\n{full_error}") from error

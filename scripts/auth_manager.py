import os
import sys
from playwright.sync_api import sync_playwright

class AuthManager:
    def __init__(self):
        self.session_dir = os.path.join("data", "browser_session")
        if not os.path.exists(self.session_dir):
            os.makedirs(self.session_dir)

    def login_and_save_session(self):
        """브라우저를 띄워 사용자가 직접 로그인하게 하고 세션을 저장합니다."""
        with sync_playwright() as p:
            # 브라우저 실행 (사용자 조작 가능하게 헤드리스 OFF)
            context = p.chromium.launch_persistent_context(
                user_data_dir=self.session_dir,
                headless=False,
                args=["--disable-blink-features=AutomationControlled"]
            )
            
            page = context.new_page()
            page.goto("https://studio.youtube.com")
            
            print("\n" + "="*50)
            print("1. 유튜브에 직접 로그인해 주세요.")
            print("2. 유튜브 스튜디오에 진입하면 브라우저 창을 수동으로 닫으세요.")
            print("="*50 + "\n")
            
            # 브라우저가 수동으로 닫힐 때까지 대기
            context.pages[0].wait_for_event("close", timeout=0)
            print("세션 저장이 완료되었습니다.")

if __name__ == "__main__":
    auth = AuthManager()
    auth.login_and_save_session()

import os
import requests
from dotenv import load_dotenv

load_dotenv()

class PexelsDownloader:
    def __init__(self):
        self.api_key = os.getenv("PEXELS_API_KEY")
        self.base_url = "https://api.pexels.com/videos/search"
        self.headers = {"Authorization": self.api_key}

    def search_and_download(self, query="calm nature", count=1):
        """키워드에 맞는 세로형 영상을 검색하고 다운로드합니다."""
        if not self.api_key:
            print("Error: PEXELS_API_KEY가 설정되지 않았습니다.")
            return None

        params = {
            "query": query,
            "orientation": "portrait", # 세로형 영상 고정
            "per_page": count,
            "size": "medium" # 너무 크지 않은 중간 사이즈 권장
        }

        response = requests.get(self.base_url, headers=self.headers, params=params)
        if response.status_code != 200:
            print(f"Pexels API Error: {response.status_code}")
            return None

        data = response.json()
        videos = data.get("videos", [])
        
        saved_paths = []
        for i, video in enumerate(videos):
            # 가장 적합한 화질의 파일 선택 (보통 HD 급 권장)
            video_files = video.get("video_files", [])
            # 가로보다 세로가 긴 파일을 우선 순위로 선택
            best_file = next((f for f in video_files if f.get("width", 0) < f.get("height", 0)), video_files[0])
            
            download_url = best_file.get("link")
            file_name = f"bg_{query.replace(' ', '_')}_{video['id']}.mp4"
            save_path = os.path.join("assets", "backgrounds", file_name)

            print(f"Downloading video: {file_name}...")
            video_content = requests.get(download_url).content
            with open(save_path, "wb") as f:
                f.write(video_content)
            
            saved_paths.append(save_path)
            print(f"Saved to: {save_path}")

        return saved_paths

    def search_scene_backgrounds(self, queries, fallback_path=None):
        """씬별 검색어를 순회하며 각 씬용 세로 영상을 내려받습니다."""
        scene_paths = []
        for index, query in enumerate(queries, start=1):
            search_query = (query or "").strip()
            if not search_query:
                scene_paths.append(fallback_path)
                continue

            try:
                downloads = self.search_and_download(search_query, count=1)
                if downloads:
                    scene_paths.append(downloads[0])
                else:
                    scene_paths.append(fallback_path)
            except Exception:
                scene_paths.append(fallback_path)
        return scene_paths

if __name__ == "__main__":
    # 테스트 코드
    downloader = PexelsDownloader()
    # 주의: API 키가 없으면 동작하지 않습니다.
    # downloader.search_and_download("calm coffee shop", count=1)

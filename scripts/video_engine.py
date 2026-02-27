import os
from moviepy import VideoFileClip, AudioFileClip, TextClip, CompositeVideoClip, ColorClip
from moviepy.video.fx import Resize

class VideoEngine:
    def __init__(self):
        self.font_path = "assets/fonts/Pretendard-SemiBold.otf"
        self.output_dir = "outputs"
        
        # 폰트 경로 확인
        if not os.path.exists(self.font_path):
            print(f"Warning: Font not found at {self.font_path}. Using default.")
            self.font_path = "Arial" # Fallback

    def create_shorts(self, video_path, audio_path, script_text, output_filename="final_shorts.mp4"):
        """배경 영상, 오디오, 자막을 합성하여 쇼츠 영상을 만듭니다."""
        
        # 1. 오디오 로드
        audio = AudioFileClip(audio_path)
        duration = audio.duration # 오디오 길이에 맞춰 영상 길이 조절

        # 2. 배경 영상 로드 및 편집
        video = VideoFileClip(video_path).without_audio()
        
        # 영상이 오디오보다 짧으면 루프, 길면 자르기
        if video.duration < duration:
            video = video.with_duration(duration) # 단순 연장은 멈춤이 생길 수 있으나 MVP용
        else:
            video = video.subclipped(0, duration)

        # 쇼츠 규격(1080x1920)에 맞게 리사이징 및 크롭
        video = video.resized(height=1920)
        # 중앙 크롭 (1080px 너비 유지)
        w, h = video.size
        video = video.cropped(x_center=w/2, y_center=h/2, width=1080, height=1920)

        # 3. 자막 생성 (TextClip)
        # 자막이 너무 길 경우 여러 줄로 나누는 처리가 필요할 수 있음
        # MVP에서는 화면 중앙에 간단히 배치
        txt_clip = TextClip(
            text=script_text,
            font=self.font_path,
            font_size=60,
            color='white',
            method='caption', # 자동 줄바꿈 지원
            size=(900, None), # 가로 너비 제한
            text_align='center'
        ).with_duration(duration).with_position('center')

        # 자막 가독성을 위한 검은색 반투명 배경 (옵션)
        # bg_clip = ColorClip(size=(txt_clip.w + 40, txt_clip.h + 40), color=(0,0,0)).with_opacity(0.4)
        # bg_clip = bg_clip.with_duration(duration).with_position('center')

        # 4. 합성
        final_video = CompositeVideoClip([video, txt_clip])
        final_video = final_video.with_audio(audio)

        # 5. 저장
        save_path = os.path.join(self.output_dir, output_filename)
        # 윈도우 환경 및 성능을 위해 threads 설정
        final_video.write_videofile(save_path, fps=30, codec="libx264", audio_codec="aac", threads=4)
        
        return save_path

if __name__ == "__main__":
    # 테스트 코드 (실제 파일이 있어야 작동)
    # engine = VideoEngine()
    # engine.create_shorts("assets/backgrounds/sample.mp4", "temp_audio.mp3", "오늘 하루도 정말 고생 많았어요.")
    pass

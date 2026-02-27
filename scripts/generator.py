import os
from openai import OpenAI
from elevenlabs import ElevenLabs
from dotenv import load_dotenv

load_dotenv()

class ContentGenerator:
    def __init__(self):
        self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.eleven_client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))

    def generate_script(self, day_of_week="월요일"):
        """요일에 맞는 감성적인 쇼츠 스크립트를 생성합니다."""
        prompt = f"""
        당신은 직장인들의 마음을 다독여주는 감성 작가입니다.
        {day_of_week}을 맞이한 직장인들에게 전하는 짧고 깊은 위로의 메시지를 작성해주세요.
        
        조건:
        1. 전체 길이는 2~3문장 내외 (약 15~20초 분량).
        2. 너무 밝기보다는 차분하고 공감되는 톤앤매너.
        3. '오늘도 고생했어', '천천히 가도 괜찮아' 같은 따뜻한 문구 포함.
        4. 결과는 오직 스크립트 텍스트만 출력하세요.
        """
        
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini", # 비용 효율을 위해 mini 사용
            messages=[{"role": "user", "content": prompt}],
            max_tokens=200
        )
        return response.choices[0].message.content.strip()

    def generate_audio(self, text, output_path):
        """텍스트를 ElevenLabs TTS를 통해 오디오 파일로 변환합니다."""
        # 최신 SDK 방식: text_to_speech.convert 사용
        audio_generator = self.eleven_client.text_to_speech.convert(
            voice_id="EXAVITQu4vr4xnSDxMaL", # 'Bella' 보이스의 기본 ID (또는 다른 보이스 ID)
            text=text,
            model_id="eleven_multilingual_v2",
            output_format="mp3_44100_128"
        )
        
        # 제너레이터 데이터를 파일로 저장
        with open(output_path, "wb") as f:
            for chunk in audio_generator:
                if chunk:
                    f.write(chunk)
        return output_path

if __name__ == "__main__":
    # 테스트 코드
    gen = ContentGenerator()
    script = gen.generate_script("월요일")
    print(f"Generated Script: {script}")
    # gen.generate_audio(script, "test_audio.mp3")

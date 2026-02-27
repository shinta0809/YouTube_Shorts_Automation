# 프로젝트 개발 이력: 직장인 감성 유튜브 쇼츠 자동화

본 문서는 직장인 타겟 감성 쇼츠 자동화 시스템의 초기 구축부터 MVP 완성까지의 개발 과정을 기록한 문서입니다.

## 1. 프로젝트 개요
- **목표:** AI를 활용하여 직장인 공감 콘텐츠를 자동 생성하고 유튜브에 자동으로 업로드하는 시스템 구축.
- **핵심 가치:** 운영 리소스 최소화, 고품질 감성 콘텐츠 유지, 안정적인 자동 업로드.

## 2. 기술 스택 (Technical Stack)
- **Language:** Python 3.14 (Windows 환경)
- **Web UI:** Streamlit (관리자 대시보드)
- **Video Engine:** MoviePy (영상/음성/자막 합성)
- **AI API:** 
  - OpenAI GPT-4o-mini (스크립트 생성)
  - ElevenLabs (고품질 TTS 나레이션)
- **Automation:** Playwright (유튜브 스튜디오 웹 자동화)
- **Fonts:** Pretendard-SemiBold (가독성 높은 한글 폰트)

## 3. 주요 구현 내용

### Phase 1: 기반 구축 및 대시보드
- **`app.py` 작성:** Streamlit 기반의 통합 관리 UI 구현.
  - API 키 상태 확인 및 세션 관리.
  - 스크립트/영상 에셋 업로드 기능.
  - 생성된 영상 리스팅 및 즉시 업로드 트리거 연동.
- **보안:** 테스트 기간 동안은 편의를 위해 인증을 간소화하고 직관적인 UI 제공.

### Phase 2: MVP 영상 합성 모듈
- **`scripts/generator.py`:** 
  - OpenAI를 통한 요일별 맞춤형 감성 문구 생성.
  - ElevenLabs SDK(v1.0+)를 활용한 차분한 톤의 나레이션 오디오 생성.
- **`scripts/video_engine.py`:**
  - MoviePy를 사용하여 배경 영상 위에 오디오와 자막(프리텐다드) 합성.
  - 쇼츠 규격(1080x1920) 자동 리사이징 및 중앙 크롭 적용.
- **`scripts/pexels_downloader.py`:** Pexels API 연동을 통한 감성 배경 영상 자동 수집 로직 (테스트는 로컬 영상으로 우선 진행).

### Phase 3: 유튜브 업로드 자동화 (핵심 성과)
- **`scripts/auth_manager.py`:** 수동 로그인을 통한 브라우저 세션(`data/browser_session`) 저장 및 영구 재사용 구현.
- **`scripts/uploader.py` (최종 버전):** 
  - **문제 해결:** 유튜브 스튜디오의 복잡한 레이아웃으로 인해 '라이브 스트리밍' 메뉴가 오클릭되는 문제 발생.
  - **해결 전략:** 
    1. **URL 인젝션:** 메뉴 클릭 없이 업로드 전용 URL로 직접 이동.
    2. **포커스+엔터:** 마우스 클릭 대신 JavaScript로 요소에 포커스를 준 뒤 키보드 엔터를 입력하는 '사람 같은' 동작 구현.
    3. **가시성 무시:** 애니메이션 중인 숨겨진 요소도 강제로 찾아내는 `attached` 상태 감지.
    4. **JavaScript 강제 클릭:** 투명한 레이어나 팝업의 방해를 무시하고 비공개 설정 버튼을 직접 트리거.

## 4. 현재 파일 구조
```text
D:\shinta\YouTube_Shorts_Automation
├── assets/
│   ├── backgrounds/ (배경 영상 소스)
│   └── fonts/       (Pretendard 폰트)
├── data/
│   ├── browser_session/ (구글 로그인 세션)
│   └── (임시 오디오 및 에러 로그 스크린샷)
├── outputs/ (최종 생성된 쇼츠 영상)
├── scripts/
│   ├── generator.py      (AI 콘텐츠 생성)
│   ├── video_engine.py   (영상 합성 엔진)
│   ├── uploader.py       (유튜브 자동 업로드)
│   ├── auth_manager.py   (로그인 세션 관리)
│   └── pexels_downloader.py (에셋 수집기)
├── app.py (Streamlit 대시보드 메인)
├── requirements.txt
└── YouTube_Shorts_Automation_PRD.md
```

## 5. 향후 과제 (Roadmap)
1. **영상 퀄리티 고도화:** 배경 음악(BGM) 자동 믹싱 및 자막 애니메이션(Fade-in 등) 추가.
2. **배경 영상 자동화:** Pexels API 연동 활성화 및 키워드 기반 자동 매칭.
3. **스케줄링:** 특정 시간에 자동으로 생성 및 업로드를 수행하는 배치 시스템 구축.
4. **모니터링:** 텔레그램 봇을 통한 작업 완료 및 에러 실시간 알림 연동.

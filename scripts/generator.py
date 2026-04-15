import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any

from dotenv import load_dotenv
from elevenlabs import ElevenLabs
from openai import OpenAI

load_dotenv()


class ContentGenerator:
    TARGET_SCENE_COUNT = 5
    QUALITY_THRESHOLD = 7
    CRITIQUE_METRICS = (
        "hook_strength",
        "empathy_specificity",
        "reframe_clarity",
        "solution_naturalness",
        "cta_naturalness",
        "emotional_density",
        "redundancy",
        "timing_fit",
    )
    PERSONA_GUIDES = {
        "지친 직장인": "업무와 감정 소모가 큰 직장인입니다. 지친 마음을 먼저 인정하고 안도감을 주는 방향이 필요합니다.",
        "번아웃 직전 직장인": "버티는 힘이 거의 남지 않은 사람입니다. 과한 열정보다 쉼과 회복을 허락하는 문장이 중요합니다.",
        "완벽주의 직장인": "자기검열이 심하고 실수에 예민한 사람입니다. 자기비난을 낮추고 기준을 완화해주는 톤이 필요합니다.",
        "사회초년생": "업무와 인간관계가 아직 낯선 사람입니다. 위축감을 덜고 현실적인 안심을 주는 말이 필요합니다.",
        "감정 숨기는 팀장": "책임 때문에 약한 모습을 숨기는 사람입니다. 무게를 이해하고 고립감을 덜어주는 톤이 필요합니다.",
    }
    FORMAT_GUIDES = {
        "위로 한마디": "짧지만 밀도 있는 감성 위로형으로 씁니다. 잔잔한 여운과 정서적 안정이 중요합니다.",
        "현실 공감 독백": "직장인의 속마음을 대신 말해주는 독백형으로 씁니다. 상황 묘사를 더 구체적으로 넣습니다.",
        "편지형": "누군가 조용히 건네는 편지처럼 2인칭 문체로 씁니다. 다정하고 따뜻한 문장을 사용합니다.",
        "리프레임형": "현재 상황을 다른 시선으로 다시 보게 만드는 전환 중심으로 씁니다. 시선 이동이 분명해야 합니다.",
        "자기확언형": "스스로에게 건네는 말처럼 차분하고 단단한 자기확언 문장으로 씁니다.",
    }

    def __init__(self):
        self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.eleven_client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
        self.model = os.getenv("OPENAI_SCRIPT_MODEL", "gpt-4o-mini")
        self.reference_script_path = os.getenv("SCRIPT_REFERENCE_XLSX", "대본.xlsx")

    def generate_script(
        self,
        topic: str,
        day_of_week: str = "오늘",
        persona_label: str = "지친 직장인",
        format_label: str = "위로 한마디",
    ) -> dict[str, Any]:
        """기준 대본의 톤, 구조, 길이감을 따라 쇼츠 대본을 생성합니다."""
        reference = self._load_reference_script()
        draft_payload = self._request_script_payload(topic, day_of_week, reference, persona_label, format_label)
        polished_payload = self._polish_script_payload(topic, day_of_week, reference, draft_payload, persona_label, format_label)
        normalized = self._normalize_script_payload(polished_payload, topic, reference, persona_label, format_label)
        quality_report = self._normalize_quality_report(
            self._critique_script_payload(topic, day_of_week, reference, normalized, persona_label, format_label)
        )
        rewrite_applied = False

        if self._needs_rewrite(quality_report):
            rewritten_payload = self._rewrite_script_payload(
                topic,
                day_of_week,
                reference,
                normalized,
                quality_report,
                persona_label,
                format_label,
            )
            normalized = self._normalize_script_payload(rewritten_payload, topic, reference, persona_label, format_label)
            quality_report = self._normalize_quality_report(
                self._critique_script_payload(topic, day_of_week, reference, normalized, persona_label, format_label)
            )
            rewrite_applied = True

        normalized["scenes"] = self._split_full_script_into_scenes(normalized["full_script"])
        normalized["persona"] = persona_label
        normalized["format"] = format_label
        normalized["quality_report"] = quality_report
        normalized["generation_notes"] = {
            "generation_version": "script_v2_critique_loop",
            "reference_source": os.path.basename(self.reference_script_path)
            if os.path.exists(self.reference_script_path)
            else "fallback_reference",
            "rewrite_applied": rewrite_applied,
            "priority_fixes": quality_report.get("priority_fixes", []),
        }
        return normalized

    def generate_upload_metadata(
        self,
        topic: str,
        full_script: str,
        scenes: list[str] | None = None,
        day_of_week: str = "오늘",
    ) -> dict[str, str]:
        """확정된 대본 기준으로 YouTube 업로드 제목과 설명을 생성합니다."""
        cleaned_script = self._clean_sentence_text(full_script)
        cleaned_scenes = [self._clean_sentence_text(scene) for scene in (scenes or []) if str(scene).strip()]

        prompt = f"""
당신은 한국어 YouTube Shorts 메타데이터 작성자입니다.
아래 확정 대본을 기준으로 감성형 쇼츠 제목과 업로드 설명을 작성하세요.

주제: {topic}
요일 맥락: {day_of_week}
확정 전체 대본:
{cleaned_script}

확정 씬 자막:
{json.dumps(cleaned_scenes, ensure_ascii=False)}

반드시 지킬 규칙:
- title은 한국어 한 줄
- title은 짧고 자연스럽게, 과한 낚시 표현 금지
- title은 40자 이내를 목표로 작성
- description은 감정과 상황이 느껴지는 한국어 1~3문장
- description은 확정 대본 내용을 요약하되 문장을 그대로 길게 복붙하지 말 것
- description 마지막 줄에는 반드시 #shorts 포함
- 불필요한 해시태그 추가 금지
- 이모지, 따옴표, 번호 매기기 금지

반드시 JSON 객체만 반환하세요.
스키마:
{{
  "title": "업로드 제목",
  "description": "업로드 설명\\n#shorts"
}}
""".strip()

        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "당신은 한국어 YouTube Shorts 제목과 설명만 JSON으로 작성합니다.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=320,
        )

        payload = json.loads(response.choices[0].message.content or "{}")
        return self._normalize_upload_metadata(payload, topic, cleaned_script)

    def revise_script_from_quality_report(
        self,
        script_data: dict[str, Any],
        quality_report: dict[str, Any],
        day_of_week: str = "오늘",
    ) -> dict[str, Any]:
        """진단 코멘트를 기준으로 현재 대본을 다시 작성합니다."""
        topic = self._clean_sentence_text(script_data.get("topic", "")) or "직장인 위로 한마디"
        persona_label = self._clean_sentence_text(script_data.get("persona", "")) or "지친 직장인"
        format_label = self._clean_sentence_text(script_data.get("format", "")) or "위로 한마디"
        reference = self._load_reference_script()
        normalized_current = self._normalize_script_payload(
            script_data,
            topic,
            reference,
            persona_label,
            format_label,
        )
        normalized_quality = self._normalize_quality_report(quality_report or {})
        revision_instructions = self._build_revision_instructions(normalized_quality)
        rewrite_payload = self._rewrite_script_payload(
            topic,
            day_of_week,
            reference,
            normalized_current,
            normalized_quality,
            persona_label,
            format_label,
            revision_instructions=revision_instructions,
        )
        normalized = self._normalize_script_payload(
            rewrite_payload,
            topic,
            reference,
            persona_label,
            format_label,
        )
        refreshed_quality = self._normalize_quality_report(
            self._critique_script_payload(
                topic,
                day_of_week,
                reference,
                normalized,
                persona_label,
                format_label,
            )
        )
        normalized["scenes"] = self._split_full_script_into_scenes(normalized["full_script"])
        normalized["persona"] = persona_label
        normalized["format"] = format_label
        normalized["quality_report"] = refreshed_quality
        normalized["generation_notes"] = {
            "generation_version": "script_v2_critique_loop",
            "reference_source": os.path.basename(self.reference_script_path)
            if os.path.exists(self.reference_script_path)
            else "fallback_reference",
            "rewrite_applied": True,
            "priority_fixes": refreshed_quality.get("priority_fixes", []),
            "revision_source": "quality_report",
            "revision_instructions": revision_instructions,
        }
        return normalized

    def generate_audio(self, text: str, output_path: str) -> str:
        """확정된 자막 텍스트를 ElevenLabs TTS로 음성 파일로 변환합니다."""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        audio_generator = self.eleven_client.text_to_speech.convert(
            voice_id="EXAVITQu4vr4xnSDxMaL",
            text=text,
            model_id="eleven_multilingual_v2",
            output_format="mp3_44100_128",
        )

        with open(output_path, "wb") as file:
            for chunk in audio_generator:
                if chunk:
                    file.write(chunk)

        return output_path

    def _chat_json(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> dict[str, Any]:
        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return json.loads(response.choices[0].message.content or "{}")

    def _request_script_payload(
        self,
        topic: str,
        day_of_week: str,
        reference: dict[str, Any],
        persona_label: str,
        format_label: str,
    ) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        persona_guide = self.PERSONA_GUIDES.get(persona_label, self.PERSONA_GUIDES["지친 직장인"])
        format_guide = self.FORMAT_GUIDES.get(format_label, self.FORMAT_GUIDES["위로 한마디"])
        prompt = f"""
당신은 한국어 YouTube Shorts 대본 작가입니다.
다음 주제로 직장인 위로형 감성 쇼츠 대본을 작성하세요.

주제: {topic}
요일 맥락: {day_of_week}
페르소나: {persona_label}
형식: {format_label}
페르소나 설명: {persona_guide}
형식 설명: {format_guide}

반드시 아래 기준 대본의 톤과 구조를 따라야 합니다.
{reference_prompt}

필수 규칙:
- 전체 구조는 반드시 5씬 고정
- 씬 순서는 Hook -> Empathy -> Reframe -> Solution -> CTA
- 전체 길이는 60초 이내
- 내레이션은 기준 대본처럼 밀도 있고 자연스러운 한국어로 작성
- 문장은 너무 얇거나 밋밋하면 안 됨
- 추상적인 위로만 반복하지 말고 구체적인 상황과 감정이 보여야 함
- 페르소나에 맞는 고유한 상황, 고민, 자기대화를 반영할 것
- 형식에 따라 문체와 전개 리듬을 분명히 바꿀 것
- 자막용 씬 문장은 각 씬당 1~2줄 안에 들어오게 짧고 단단하게 작성
- 한 줄은 공백 포함 12자 안팎이 되도록 의식해서 작성
- visuals는 반드시 영어로 작성
- visuals는 Pexels 검색용 키워드 문장처럼 짧고 명확하게 작성
- 예: office desk close up, tired commuter on subway portrait, warm room lamp portrait

반드시 JSON 객체만 반환하세요.
스키마:
{{
  "title": "쇼츠 제목",
  "full_script": "전체 내레이션 대본",
  "estimated_duration_seconds": 0,
  "scenes": ["씬1", "씬2", "씬3", "씬4", "씬5"],
  "visuals": ["비주얼1", "비주얼2", "비주얼3", "비주얼4", "비주얼5"]
}}

추가 금지 규칙:
- scenes를 5개보다 많이 쓰지 말 것
- 너무 짧고 힘없는 문장 금지
- 같은 의미의 표현 반복 금지
- 설명문처럼 건조한 문장 금지
""".strip()

        return self._chat_json(
            system_prompt="당신은 감정 밀도 높은 한국어 쇼츠 대본을 JSON으로만 작성합니다.",
            user_prompt=prompt,
            temperature=0.9,
            max_tokens=1100,
        )

    def _polish_script_payload(
        self,
        topic: str,
        day_of_week: str,
        reference: dict[str, Any],
        draft_payload: dict[str, Any],
        persona_label: str,
        format_label: str,
    ) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        persona_guide = self.PERSONA_GUIDES.get(persona_label, self.PERSONA_GUIDES["지친 직장인"])
        format_guide = self.FORMAT_GUIDES.get(format_label, self.FORMAT_GUIDES["위로 한마디"])
        prompt = f"""
아래 초안 대본을 기준 대본 수준으로 보강하세요.

주제: {topic}
요일 맥락: {day_of_week}
페르소나: {persona_label}
형식: {format_label}
페르소나 설명: {persona_guide}
형식 설명: {format_guide}

기준 대본:
{reference_prompt}

현재 초안:
{json.dumps(draft_payload, ensure_ascii=False)}

보강 기준:
- 5씬 구조는 유지
- Hook은 첫 문장부터 감정을 잡아야 함
- Empathy는 실제 직장인의 상황이 떠올라야 함
- Reframe은 시선 전환이 분명해야 함
- Solution은 억지 조언보다 부드러운 제안이어야 함
- CTA는 과장되지 않게 자연스럽게 마무리
- 전체 밀도는 기준 대본과 비슷하게
- 페르소나의 실제 고민과 말버릇이 느껴지게 조정
- 형식 특성이 초안보다 더 또렷하게 드러나게 조정
- scenes는 자막으로 쓸 것이므로 1~2줄 안에 들어오게 압축
- scenes는 감정이 직접 느껴지는 문장으로 보강
- visuals는 각 씬 분위기와 직접 연결되게 정리하되 반드시 영어 키워드로 작성

반드시 JSON 객체만 반환하세요.
스키마:
{{
  "title": "쇼츠 제목",
  "full_script": "보강된 전체 내레이션",
  "estimated_duration_seconds": 0,
  "scenes": ["씬1", "씬2", "씬3", "씬4", "씬5"],
  "visuals": ["비주얼1", "비주얼2", "비주얼3", "비주얼4", "비주얼5"]
}}
""".strip()

        return self._chat_json(
            system_prompt="당신은 초안 대본을 더 밀도 있고 완성도 높게 다듬는 한국어 쇼츠 대본 편집자입니다. JSON만 반환하세요.",
            user_prompt=prompt,
            temperature=0.8,
            max_tokens=1100,
        )

    def _critique_script_payload(
        self,
        topic: str,
        day_of_week: str,
        reference: dict[str, Any],
        candidate_payload: dict[str, Any],
        persona_label: str,
        format_label: str,
    ) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        prompt = f"""
당신은 한국어 YouTube Shorts 대본 심사자입니다.
아래 대본을 평가하고, 부족한 점만 짧고 구체적으로 진단하세요.

주제: {topic}
요일 맥락: {day_of_week}
페르소나: {persona_label}
형식: {format_label}

기준 대본:
{reference_prompt}

평가 대상 대본:
{json.dumps(candidate_payload, ensure_ascii=False)}

평가 규칙:
- 점수는 1~10 정수
- comment는 한 문장으로 짧게 작성
- redundancy는 점수가 낮을수록 반복이 심하다는 뜻
- timing_fit은 60초 이내 구성 적합성을 평가
- rewrite_needed는 7점 미만 항목이 있거나 전체 흐름이 약하면 true
- persona_fit은 별도 점수 항목 없이 각 코멘트에 반영하되, 페르소나/형식 구분이 약하면 낮게 평가
- priority_fixes는 실제 재작성에 필요한 수정점만 1~3개

반드시 JSON 객체만 반환하세요.
스키마:
{{
  "overall_summary": "전체 진단 요약",
  "rewrite_needed": true,
  "priority_fixes": ["수정점1", "수정점2"],
  "scores": {{
    "hook_strength": {{"score": 0, "comment": "코멘트"}},
    "empathy_specificity": {{"score": 0, "comment": "코멘트"}},
    "reframe_clarity": {{"score": 0, "comment": "코멘트"}},
    "solution_naturalness": {{"score": 0, "comment": "코멘트"}},
    "cta_naturalness": {{"score": 0, "comment": "코멘트"}},
    "emotional_density": {{"score": 0, "comment": "코멘트"}},
    "redundancy": {{"score": 0, "comment": "코멘트"}},
    "timing_fit": {{"score": 0, "comment": "코멘트"}}
  }}
}}
""".strip()
        return self._chat_json(
            system_prompt="당신은 한국어 쇼츠 대본을 냉정하게 진단하는 심사자입니다. JSON만 반환하세요.",
            user_prompt=prompt,
            temperature=0.4,
            max_tokens=900,
        )

    def _rewrite_script_payload(
        self,
        topic: str,
        day_of_week: str,
        reference: dict[str, Any],
        candidate_payload: dict[str, Any],
        quality_report: dict[str, Any],
        persona_label: str,
        format_label: str,
        revision_instructions: str = "",
    ) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        persona_guide = self.PERSONA_GUIDES.get(persona_label, self.PERSONA_GUIDES["지친 직장인"])
        format_guide = self.FORMAT_GUIDES.get(format_label, self.FORMAT_GUIDES["위로 한마디"])
        revision_prompt = revision_instructions.strip() or "진단에서 지적된 우선 보강 포인트를 반영해 주세요."
        prompt = f"""
아래 대본을 기준 대본 톤에 맞게 다시 다듬으세요.
좋은 부분은 유지하고, 진단에서 지적된 약점만 보완하세요.

주제: {topic}
요일 맥락: {day_of_week}
페르소나: {persona_label}
형식: {format_label}
페르소나 설명: {persona_guide}
형식 설명: {format_guide}

기준 대본:
{reference_prompt}

현재 대본:
{json.dumps(candidate_payload, ensure_ascii=False)}

진단 결과:
{json.dumps(quality_report, ensure_ascii=False)}

수정 요청:
{revision_prompt}

재작성 규칙:
- 전체 구조는 반드시 5씬 유지
- Hook -> Empathy -> Reframe -> Solution -> CTA 순서를 지킬 것
- 감정 밀도는 높이되 과장된 문구 금지
- CTA는 부담스럽지 않게 자연스럽게 마무리
- 약한 항목만 보완하고, 이미 좋은 장면은 불필요하게 갈아엎지 말 것
- 페르소나의 고유한 현실감과 형식의 문체 차이를 더 분명히 만들 것
- scenes는 자막용이므로 짧고 단단하게 유지
- visuals는 영어 키워드 유지

반드시 JSON 객체만 반환하세요.
스키마:
{{
  "title": "쇼츠 제목",
  "full_script": "보강된 전체 내레이션",
  "estimated_duration_seconds": 0,
  "scenes": ["씬1", "씬2", "씬3", "씬4", "씬5"],
  "visuals": ["비주얼1", "비주얼2", "비주얼3", "비주얼4", "비주얼5"]
}}
""".strip()
        return self._chat_json(
            system_prompt="당신은 품질 진단 결과를 반영해 한국어 쇼츠 대본을 다시 쓰는 편집자입니다. JSON만 반환하세요.",
            user_prompt=prompt,
            temperature=0.75,
            max_tokens=1100,
        )

    def _normalize_script_payload(
        self,
        payload: dict[str, Any],
        topic: str,
        reference: dict[str, Any],
        persona_label: str,
        format_label: str,
    ) -> dict[str, Any]:
        title = str(payload.get("title", topic)).strip() or topic
        full_script = str(payload.get("full_script", "")).strip()
        estimated_duration = int(payload.get("estimated_duration_seconds", 45) or 45)
        estimated_duration = max(1, min(60, estimated_duration))

        raw_scenes = payload.get("scenes") or []
        scenes = [self._clean_sentence_text(item) for item in raw_scenes if str(item).strip()]
        raw_visuals = payload.get("visuals") or []
        visuals = [self._clean_visual_text(item) for item in raw_visuals if str(item).strip()]

        scenes = self._ensure_scene_count(scenes, reference)
        visuals = self._ensure_visual_count(visuals, reference, topic)

        if not full_script:
            full_script = " ".join(scene.replace("\n", " ") for scene in scenes)

        # 기준 대본 길이에 가깝게 유지하되 60초를 넘지 않도록 보수적으로 제한합니다.
        target_chars = max(220, min(460, reference.get("char_count", 360)))
        if len(full_script) < 180:
            full_script = self._expand_full_script_from_scenes(scenes)
        if len(full_script) > target_chars + 120:
            full_script = full_script[: target_chars + 120].rsplit(" ", 1)[0].strip()

        return {
            "title": title,
            "topic": topic,
            "persona": persona_label,
            "format": format_label,
            "full_script": full_script,
            "estimated_duration_seconds": estimated_duration,
            "scenes": scenes,
            "visuals": visuals,
        }

    def _normalize_quality_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_scores = payload.get("scores") or {}
        normalized_scores = {}
        low_score_metrics = []

        for metric in self.CRITIQUE_METRICS:
            item = raw_scores.get(metric, {})
            if isinstance(item, dict):
                score = item.get("score", self.QUALITY_THRESHOLD)
                comment = item.get("comment", "")
            else:
                score = item
                comment = ""
            score_match = re.search(r"\d+", str(score or self.QUALITY_THRESHOLD))
            parsed_score = int(score_match.group()) if score_match else self.QUALITY_THRESHOLD
            normalized_score = max(1, min(10, parsed_score))
            normalized_comment = self._clean_sentence_text(comment)
            normalized_scores[metric] = {
                "score": normalized_score,
                "comment": normalized_comment,
            }
            if normalized_score < self.QUALITY_THRESHOLD:
                low_score_metrics.append(metric)

        priority_fixes = [
            self._clean_sentence_text(item)
            for item in (payload.get("priority_fixes") or [])
            if str(item).strip()
        ][:3]
        overall_summary = self._clean_sentence_text(payload.get("overall_summary", ""))
        if not overall_summary:
            if low_score_metrics:
                overall_summary = "일부 장면의 감정 밀도와 흐름이 약해 한 번 더 보강이 필요한 대본입니다."
            else:
                overall_summary = "전반적으로 구조와 감정선이 안정적인 대본입니다."

        rewrite_needed = bool(payload.get("rewrite_needed")) or bool(low_score_metrics)
        if low_score_metrics and not priority_fixes:
            priority_fixes = [f"{metric} 보강" for metric in low_score_metrics[:3]]

        return {
            "overall_summary": overall_summary,
            "rewrite_needed": rewrite_needed,
            "priority_fixes": priority_fixes,
            "low_score_metrics": low_score_metrics,
            "scores": normalized_scores,
        }

    def _build_revision_instructions(self, quality_report: dict[str, Any]) -> str:
        priority_fixes = [
            self._clean_sentence_text(item)
            for item in (quality_report.get("priority_fixes") or [])
            if str(item).strip()
        ]
        if priority_fixes:
            return " / ".join(priority_fixes[:3])
        summary = self._clean_sentence_text(quality_report.get("overall_summary", ""))
        if summary:
            return summary
        return "현재 진단 코멘트를 반영해 대본을 더 자연스럽고 밀도 있게 보강해 주세요."

    def _needs_rewrite(self, quality_report: dict[str, Any]) -> bool:
        if quality_report.get("rewrite_needed"):
            return True
        return any(
            int(item.get("score", self.QUALITY_THRESHOLD)) < self.QUALITY_THRESHOLD
            for item in (quality_report.get("scores") or {}).values()
        )

    def _normalize_upload_metadata(
        self,
        payload: dict[str, Any],
        topic: str,
        full_script: str,
    ) -> dict[str, str]:
        fallback_title = self._clean_sentence_text(topic) or "오늘의 위로 한마디"
        title = self._clean_sentence_text(payload.get("title", fallback_title)) or fallback_title
        title = title[:40].strip()

        raw_description = str(payload.get("description", "")).strip()
        description_lines = [" ".join(line.split()) for line in raw_description.splitlines() if line.strip()]
        description = "\n".join(description_lines).strip()

        if not description:
            summary = full_script[:140].rsplit(" ", 1)[0].strip() or full_script[:140].strip()
            description = summary
        if "#shorts" not in description.lower():
            description = f"{description}\n#shorts".strip()

        return {
            "title": title,
            "description": description,
        }

    def _ensure_scene_count(self, scenes: list[str], reference: dict[str, Any]) -> list[str]:
        reference_audio = [section["audio"] for section in reference["sections"] if section["audio"]]
        fallback_scenes = [
            "오늘도 괜찮은 척하느라 참 애썼어요",
            "마음은 지쳤는데도 표정은 버텨야 했죠",
            "그 무게를 견딘 건 약함이 아니라 책임감이에요",
            "이제는 잠깐 내려놓고 자신을 먼저 안아주세요",
            "오늘을 버틴 당신을 진심으로 응원합니다",
        ]

        normalized = [self._clean_sentence_text(scene) for scene in scenes if scene]
        while len(normalized) < self.TARGET_SCENE_COUNT:
            source = reference_audio[len(normalized)] if len(normalized) < len(reference_audio) else fallback_scenes[len(normalized)]
            normalized.append(self._clean_sentence_text(source))

        return normalized[: self.TARGET_SCENE_COUNT]

    def _ensure_visual_count(self, visuals: list[str], reference: dict[str, Any], topic: str) -> list[str]:
        fallback_visuals = [self._visual_to_english_keywords(section["visual"], topic) for section in reference["sections"] if section["visual"]]
        if not fallback_visuals:
            fallback_visuals = [
                f"{topic} office desk portrait",
                f"{topic} commute window portrait",
                f"{topic} warm room lamp portrait",
                f"{topic} calm rest at home portrait",
                f"{topic} gentle smile portrait",
            ]

        normalized = [self._clean_visual_text(item) for item in visuals if item]
        while len(normalized) < self.TARGET_SCENE_COUNT:
            normalized.append(self._clean_visual_text(fallback_visuals[len(normalized)]))

        return normalized[: self.TARGET_SCENE_COUNT]

    def _expand_full_script_from_scenes(self, scenes: list[str]) -> str:
        expanded = []
        for scene in scenes:
            line = scene.replace("\n", " ").strip()
            if not line:
                continue
            if not line.endswith((".", "?", "!", "요", "죠", "니다")):
                line = f"{line}."
            expanded.append(line)
        return " ".join(expanded).strip()

    def _split_full_script_into_scenes(self, full_script: str) -> list[str]:
        """전체 대본 원문을 유지한 채 5개 씬으로 분할합니다."""
        text = " ".join(full_script.replace("\n", " ").split()).strip()
        if not text:
            return self._ensure_scene_count([], {"sections": []})

        chunks = [chunk.strip() for chunk in re.split(r"(?<=[.!?])\s+", text) if chunk.strip()]
        if len(chunks) < self.TARGET_SCENE_COUNT:
            expanded = []
            for chunk in chunks:
                parts = [part.strip() for part in re.split(r"(?<=,)\s+", chunk) if part.strip()]
                expanded.extend(parts or [chunk])
            chunks = expanded

        if len(chunks) < self.TARGET_SCENE_COUNT:
            return self._ensure_scene_count(chunks, {"sections": []})

        grouped = []
        total = len(chunks)
        start = 0
        for index in range(self.TARGET_SCENE_COUNT):
            remaining_groups = self.TARGET_SCENE_COUNT - index
            remaining_chunks = total - start
            take = max(1, round(remaining_chunks / remaining_groups))
            end = start + take
            if index == self.TARGET_SCENE_COUNT - 1:
                end = total
            grouped.append(" ".join(chunks[start:end]).strip())
            start = end

        return [self._clean_sentence_text(item) for item in grouped[: self.TARGET_SCENE_COUNT] if item.strip()]

    def _build_reference_prompt(self, reference: dict[str, Any]) -> str:
        if not reference["sections"]:
            return "기준 대본 파일을 찾지 못했으므로 직장인 위로형 감성 쇼츠 톤을 유지하세요."

        section_lines = []
        for section in reference["sections"]:
            section_lines.append(
                f"- {section['time']} / Visual: {section['visual']} / Audio: {section['audio']}"
            )

        return (
            f"기준 대본 씬 수: {reference['scene_count']}개\n"
            f"기준 대본 전체 글자 수: 약 {reference['char_count']}자\n"
            "기준 대본 구성:\n"
            + "\n".join(section_lines)
        )

    def _load_reference_script(self) -> dict[str, Any]:
        if not os.path.exists(self.reference_script_path):
            return {"scene_count": 5, "full_script": "", "sections": [], "char_count": 0}

        rows = self._read_xlsx_rows(self.reference_script_path)
        if not rows:
            return {"scene_count": 5, "full_script": "", "sections": [], "char_count": 0}

        headers = rows[0]
        time_idx = self._find_column_index(headers, "시간")
        audio_idx = self._find_column_index(headers, "내레이션")
        visual_idx = self._find_column_index(headers, "화면 구성")

        sections = []
        for row in rows[1:]:
            if not row:
                continue
            time_text = row[time_idx] if time_idx is not None and time_idx < len(row) else ""
            audio_text = row[audio_idx] if audio_idx is not None and audio_idx < len(row) else ""
            visual_text = row[visual_idx] if visual_idx is not None and visual_idx < len(row) else ""
            if not str(audio_text).strip():
                continue
            sections.append(
                {
                    "time": str(time_text).strip(),
                    "audio": str(audio_text).strip(),
                    "visual": str(visual_text).strip(),
                }
            )

        full_script = " ".join(section["audio"] for section in sections).strip()
        return {
            "scene_count": len(sections) or self.TARGET_SCENE_COUNT,
            "full_script": full_script,
            "sections": sections,
            "char_count": len(full_script),
        }

    def _read_xlsx_rows(self, path: str) -> list[list[str]]:
        namespace = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

        with zipfile.ZipFile(path) as workbook:
            shared_strings = []
            if "xl/sharedStrings.xml" in workbook.namelist():
                shared_root = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
                shared_strings = [
                    "".join(text_node.text or "" for text_node in item.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                    for item in shared_root.findall("a:si", namespace)
                ]

            sheet_root = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
            rows = []
            for row in sheet_root.findall(".//a:sheetData/a:row", namespace):
                cells = []
                for cell in row.findall("a:c", namespace):
                    value_node = cell.find("a:v", namespace)
                    if value_node is None:
                        cells.append("")
                        continue
                    value = value_node.text or ""
                    cells.append(shared_strings[int(value)] if cell.get("t") == "s" else value)
                rows.append(cells)
        return rows

    def _find_column_index(self, headers: list[str], keyword: str) -> int | None:
        for index, header in enumerate(headers):
            if keyword in str(header):
                return index
        return None

    def _clean_sentence_text(self, text: Any) -> str:
        normalized = " ".join(str(text).replace("\n", " ").split())
        return normalized.strip()

    def _clean_visual_text(self, text: Any) -> str:
        normalized = " ".join(str(text).replace("\n", " ").split())
        return normalized.strip()

    def _visual_to_english_keywords(self, visual_text: str, topic: str) -> str:
        text = str(visual_text).strip()
        mapping = [
            ("사무실", "office desk portrait"),
            ("모니터", "office monitor close up portrait"),
            ("사원증", "employee badge close up portrait"),
            ("퇴근길", "commuter walking at night portrait"),
            ("지하철", "tired commuter on subway portrait"),
            ("정류장", "waiting at bus stop portrait"),
            ("집 안", "warm home interior portrait"),
            ("스탠드", "warm lamp in cozy room portrait"),
            ("차 한 잔", "warm tea cup close up portrait"),
            ("창밖", "night window view portrait"),
            ("숨", "deep breathing by window portrait"),
            ("침대", "resting on bed portrait"),
            ("미소", "gentle smile portrait"),
            ("문구", "calm text ending screen portrait"),
        ]

        for keyword, english in mapping:
            if keyword in text:
                return english

        safe_topic = " ".join(str(topic).split())
        return f"{safe_topic} emotional portrait background"

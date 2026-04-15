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

    def __init__(self):
        self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.eleven_client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
        self.model = os.getenv("OPENAI_SCRIPT_MODEL", "gpt-4o-mini")
        self.reference_script_path = os.getenv("SCRIPT_REFERENCE_XLSX", "대본.xlsx")

    def generate_script(self, topic: str, day_of_week: str = "오늘") -> dict[str, Any]:
        """기준 대본의 톤, 구조, 길이감을 따라 쇼츠 대본을 생성합니다."""
        reference = self._load_reference_script()
        draft_payload = self._request_script_payload(topic, day_of_week, reference)
        polished_payload = self._polish_script_payload(topic, day_of_week, reference, draft_payload)
        normalized = self._normalize_script_payload(polished_payload, topic, reference)
        normalized["scenes"] = self._split_full_script_into_scenes(normalized["full_script"])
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

    def _request_script_payload(self, topic: str, day_of_week: str, reference: dict[str, Any]) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        prompt = f"""
당신은 한국어 YouTube Shorts 대본 작가입니다.
다음 주제로 직장인 위로형 감성 쇼츠 대본을 작성하세요.

주제: {topic}
요일 맥락: {day_of_week}

반드시 아래 기준 대본의 톤과 구조를 따라야 합니다.
{reference_prompt}

필수 규칙:
- 전체 구조는 반드시 5씬 고정
- 씬 순서는 Hook -> Empathy -> Reframe -> Solution -> CTA
- 전체 길이는 60초 이내
- 내레이션은 기준 대본처럼 밀도 있고 자연스러운 한국어로 작성
- 문장은 너무 얇거나 밋밋하면 안 됨
- 추상적인 위로만 반복하지 말고 구체적인 상황과 감정이 보여야 함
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

        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "당신은 감정 밀도 높은 한국어 쇼츠 대본을 JSON으로만 작성합니다.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.9,
            max_tokens=1100,
        )

        return json.loads(response.choices[0].message.content or "{}")

    def _polish_script_payload(
        self,
        topic: str,
        day_of_week: str,
        reference: dict[str, Any],
        draft_payload: dict[str, Any],
    ) -> dict[str, Any]:
        reference_prompt = self._build_reference_prompt(reference)
        prompt = f"""
아래 초안 대본을 기준 대본 수준으로 보강하세요.

주제: {topic}
요일 맥락: {day_of_week}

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

        response = self.openai_client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "당신은 초안 대본을 더 밀도 있고 완성도 높게 다듬는 한국어 쇼츠 대본 편집자입니다. JSON만 반환하세요.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.8,
            max_tokens=1100,
        )

        return json.loads(response.choices[0].message.content or "{}")

    def _normalize_script_payload(
        self,
        payload: dict[str, Any],
        topic: str,
        reference: dict[str, Any],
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
            "full_script": full_script,
            "estimated_duration_seconds": estimated_duration,
            "scenes": scenes,
            "visuals": visuals,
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

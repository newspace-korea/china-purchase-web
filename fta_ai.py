"""Gemini AI 한-중 FTA 관세율 분석 유틸리티."""
import io
import json
import re
from pathlib import Path
from typing import Tuple

from PIL import Image
from google import genai
from google.genai import types

from google_store import get_setting

LOCAL_CONFIG_CANDIDATES = [
    Path(__file__).resolve().parent / "config.json",
    Path(r"D:\workspace\자동화작업\중국사입관리프로그램\config.json"),
]


def get_gemini_api_key() -> str:
    """Secrets, 환경변수 또는 로컬 config.json에서 Gemini API 키를 가져옵니다."""
    key = get_setting("GEMINI_API_KEY", "").strip()
    if key:
        return key
    for cfg in LOCAL_CONFIG_CANDIDATES:
        if cfg.exists():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                k = str(data.get("gemini_key", "")).strip()
                if k:
                    return k
            except Exception:
                pass
    return ""


def analyze_fta_rate(image_bytes: bytes, api_key: str) -> Tuple[float, str]:
    """상품 이미지를 분석해 추천 FTA 관세율(%)과 상세 설명을 반환합니다."""
    pil_img = Image.open(io.BytesIO(image_bytes))
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=85)

    client = genai.Client(api_key=api_key)
    prompt = (
        "당신은 관세사입니다. 첨부 이미지를 보고 1. 품목 판정 2. 한중 FTA 관세율 숫자를 예측하세요. "
        "반드시 마지막에 관세율 숫자만 명확히 적어주세요(예: 8.0)."
    )
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=[
            types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg"),
            prompt,
        ],
    )
    text = (response.text or "").strip()
    numbers = re.findall(r"\d+\.\d+|\d+", text)
    rate = float(numbers[-1]) if numbers else 8.0
    return rate, text

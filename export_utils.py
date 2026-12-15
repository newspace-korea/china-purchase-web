"""엑셀(.xlsx) 및 PDF 리포트 내보내기 유틸리티."""
import io
import os
from datetime import datetime
from typing import Optional

import pandas as pd
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


def df_to_excel_bytes(df: pd.DataFrame) -> bytes:
    """DataFrame을 엑셀(.xlsx) 바이트로 변환합니다."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="매입대장")
    return buf.getvalue()


def _register_korean_font() -> str:
    """Windows/Linux 환경에서 사용 가능한 한글 TTF 폰트를 찾아 등록합니다."""
    candidates = [
        ("MalgunGothic", r"C:\Windows\Fonts\malgun.ttf"),
        ("NanumGothic", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"),
        ("NanumBarunGothic", "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf"),
    ]
    for name, path in candidates:
        if os.path.exists(path):
            try:
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, path))
                return name
            except Exception:
                continue
    return "Helvetica"


def df_to_pdf_bytes(df: pd.DataFrame, title: str = "중국 사입 매입 대장") -> Optional[bytes]:
    """매입대장 DataFrame을 가로 A4/Letter PDF 리포트 바이트로 생성합니다."""
    if df.empty:
        return None
    font_name = _register_korean_font()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(letter))
    width, height = landscape(letter)

    def draw_header(page_num: int):
        c.setFont(font_name, 14)
        c.drawString(36, height - 38, f"{title} ({datetime.now().strftime('%Y-%m-%d')})")
        c.setFont(font_name, 9)
        c.drawRightString(width - 36, height - 38, f"Page {page_num}")

        y = height - 64
        headers = [
            ("날짜", 36), ("상품명", 104), ("색상", 280), ("FTA%", 345),
            ("수량", 390), ("단가", 440), ("내륙운송", 495), ("작업비", 555),
            ("수수료", 615), ("매입합계(CNY)", 680),
        ]
        c.setFont(font_name, 9)
        for text, x in headers:
            c.drawString(x, y, text)
        c.line(34, y - 5, width - 34, y - 5)
        return y - 20

    page_num = 1
    y = draw_header(page_num)
    c.setFont(font_name, 8.5)

    for _, row in df.iterrows():
        if y < 44:
            c.showPage()
            page_num += 1
            y = draw_header(page_num)
            c.setFont(font_name, 8.5)

        c.drawString(36, y, str(row.get("날짜", ""))[:10])
        c.drawString(104, y, str(row.get("상품명", ""))[:22])
        c.drawString(280, y, str(row.get("색상", ""))[:8])
        c.drawString(345, y, f"{float(row.get('FTA관세율', 0) or 0):.1f}")
        c.drawString(390, y, f"{int(float(row.get('수량', 0) or 0)):,}")
        c.drawString(440, y, f"{float(row.get('매입단가(CNY)', 0) or 0):,.2f}")
        c.drawString(495, y, f"{float(row.get('내륙운송비(CNY)', 0) or 0):,.2f}")
        c.drawString(555, y, f"{float(row.get('작업비(CNY)', 0) or 0):,.2f}")
        c.drawString(615, y, f"{float(row.get('에이전트수수료(CNY)', 0) or 0):,.2f}")
        c.drawString(680, y, f"{float(row.get('매입합계(CNY)', 0) or 0):,.2f}")
        y -= 17

    c.save()
    return buf.getvalue()

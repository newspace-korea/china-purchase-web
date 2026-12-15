"""Google Sheets & Google Drive 연동 저장소 모듈."""
import io
import json
import os
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st
from PIL import Image
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

DEFAULT_SPREADSHEET_ID = "1CLHbVleZbJoRs6AMyecUVPt-JmAsCO4OywyojdQNRuw"
DEFAULT_PHOTO_FOLDER_ID = "1j8VioFirWIep26ro0wxOGFyZFtsMmXKN"
SHEET_NAME = "매입대장"

COLUMNS = [
    "날짜", "상품명", "색상", "FTA관세율", "수량",
    "매입단가(CNY)", "내륙운송비(CNY)", "작업비(CNY)",
    "에이전트수수료율(%)", "에이전트수수료(CNY)", "매입합계(CNY)",
    "이미지경로", "기타사항",
]

NUMERIC_COLS = [
    "FTA관세율", "수량", "매입단가(CNY)", "내륙운송비(CNY)",
    "작업비(CNY)", "에이전트수수료율(%)", "에이전트수수료(CNY)", "매입합계(CNY)",
]

LOCAL_TOKEN_CANDIDATES = [
    Path(__file__).resolve().parent / "google_token.json",
    Path(r"D:\workspace\hermes_manager\hermes_home\google_token.json"),
]


def get_setting(key: str, default: str = "") -> str:
    """st.secrets 또는 환경변수에서 설정값을 안전하게 읽습니다."""
    try:
        if key in st.secrets:
            val = st.secrets[key]
            if isinstance(val, (dict, list)):
                return json.dumps(val, ensure_ascii=False)
            return str(val)
    except Exception:
        pass
    return os.environ.get(key, default)


def _load_credentials() -> Credentials:
    """Streamlit Secrets, 환경변수, 또는 로컬 토큰 파일에서 Google OAuth 인증을 로드합니다."""
    raw_token = get_setting("GOOGLE_TOKEN_JSON", "").strip()
    if raw_token:
        info = json.loads(raw_token)
        creds = Credentials.from_authorized_user_info(info)
    else:
        token_file = next((p for p in LOCAL_TOKEN_CANDIDATES if p.exists()), None)
        if not token_file:
            raise RuntimeError(
                "Google 인증 정보를 찾을 수 없습니다. "
                "Streamlit Secrets(GOOGLE_TOKEN_JSON) 또는 로컬 google_token.json을 확인해 주세요."
            )
        creds = Credentials.from_authorized_user_file(str(token_file))

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


@st.cache_resource(ttl=1800)
def get_google_services():
    """Sheets 및 Drive API 클라이언트를 캐싱하여 반환합니다."""
    creds = _load_credentials()
    sheets = build("sheets", "v4", credentials=creds, cache_discovery=False)
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    return sheets, drive


def get_spreadsheet_id() -> str:
    return get_setting("SPREADSHEET_ID", DEFAULT_SPREADSHEET_ID).strip() or DEFAULT_SPREADSHEET_ID


def get_photo_folder_id() -> str:
    return get_setting("PHOTO_FOLDER_ID", DEFAULT_PHOTO_FOLDER_ID).strip() or DEFAULT_PHOTO_FOLDER_ID


def load_ledger_df() -> pd.DataFrame:
    """구글 시트에서 매입대장 전체 데이터를 DataFrame으로 불러옵니다."""
    sheets, _ = get_google_services()
    res = sheets.spreadsheets().values().get(
        spreadsheetId=get_spreadsheet_id(),
        range=f"{SHEET_NAME}!A:M",
    ).execute()
    values = res.get("values", [])
    if not values or len(values) <= 1:
        return pd.DataFrame(columns=COLUMNS)

    header = values[0]
    rows = []
    for row in values[1:]:
        padded = row + [""] * max(0, len(header) - len(row))
        rows.append(padded[:len(header)])

    df = pd.DataFrame(rows, columns=header)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[COLUMNS].copy()

    df["날짜"] = df["날짜"].astype(str).str.slice(0, 10)
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    df["수량"] = df["수량"].astype(int)
    for col in ["상품명", "색상", "이미지경로", "기타사항"]:
        df[col] = df[col].fillna("").astype(str)
    return df


def save_ledger_df(df: pd.DataFrame) -> None:
    """DataFrame 전체를 구글 시트 매입대장 시트에 저장합니다."""
    sheets, _ = get_google_services()
    sheet_id = get_spreadsheet_id()

    clean_df = df.copy()
    for col in COLUMNS:
        if col not in clean_df.columns:
            clean_df[col] = ""
    clean_df = clean_df[COLUMNS].fillna("")

    rows_out = [COLUMNS]
    for _, r in clean_df.iterrows():
        rows_out.append([
            str(r["날짜"])[:10],
            str(r["상품명"]),
            str(r["색상"]),
            float(r["FTA관세율"] or 0),
            int(float(r["수량"] or 0)),
            float(r["매입단가(CNY)"] or 0),
            float(r["내륙운송비(CNY)"] or 0),
            float(r["작업비(CNY)"] or 0),
            float(r["에이전트수수료율(%)"] or 10.0),
            float(r["에이전트수수료(CNY)"] or 0),
            float(r["매입합계(CNY)"] or 0),
            str(r["이미지경로"]),
            str(r["기타사항"]),
        ])

    sheets.spreadsheets().values().clear(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!A:M",
    ).execute()
    sheets.spreadsheets().values().update(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": rows_out},
    ).execute()


def upload_product_image(image_bytes: bytes, filename: str) -> str:
    """제품 이미지를 800px JPEG로 압축해 구글 드라이브에 업로드하고 gdrive://ID를 반환합니다."""
    _, drive = get_google_services()
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((800, 800), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82, optimize=True)
    buf.seek(0)

    stem = Path(filename).stem or "product"
    media = MediaIoBaseUpload(buf, mimetype="image/jpeg", resumable=False)
    res = drive.files().create(
        body={"name": f"{stem}.jpg", "parents": [get_photo_folder_id()]},
        media_body=media,
        fields="id",
    ).execute()
    return f"gdrive://{res['id']}"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_image_bytes(image_ref: str) -> Optional[bytes]:
    """gdrive://ID 또는 로컬 경로에서 이미지 바이트를 불러옵니다."""
    ref = (image_ref or "").strip()
    if not ref:
        return None
    if ref.startswith("gdrive://"):
        file_id = ref.replace("gdrive://", "", 1).strip()
        if not file_id:
            return None
        try:
            _, drive = get_google_services()
            return drive.files().get_media(fileId=file_id).execute()
        except Exception:
            return None
    if os.path.exists(ref):
        try:
            return Path(ref).read_bytes()
        except Exception:
            return None
    return None

# 중국 사입 매입 대장 웹 시스템

구글 시트(`중국사입_매입대장`) 및 구글 드라이브(`중국사입_제품사진`)와 실시간 연동되는 Streamlit 웹 앱입니다.

## Streamlit Cloud 배포 시 Secrets 설정 방법
Streamlit Cloud의 **App settings → Secrets**에 아래 4개 값을 입력하세요:

```toml
APP_PASSWORD = "원하시는_접속_비밀번호"
GEMINI_API_KEY = "AIza..."
SPREADSHEET_ID = "1CLHbVleZbJoRs6AMyecUVPt-JmAsCO4OywyojdQNRuw"
PHOTO_FOLDER_ID = "1j8VioFirWIep26ro0wxOGFyZFtsMmXKN"
GOOGLE_TOKEN_JSON = '''{ ... google_token.json 내용 ... }'''
```

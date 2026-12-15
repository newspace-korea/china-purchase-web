# 중국 사입 매입 대장 웹 시스템

구글 시트(`중국사입_매입대장`) 및 구글 드라이브(`중국사입_제품사진`)와 실시간 연동되는 Streamlit 웹 앱입니다.

- **외부 접속 주소**: `https://ns-buy.streamlit.app/`
- **사무실 관제센터**: `D:\workspace\이커머스_통합비즈니스\hub_app.py` (`사입 · 원가 관리` 탭 → `웹 사입관리대장 열기`)
- **백업 원본**: `D:\workspace\자동화작업\_backup_중국사입관리프로그램_20261215`

## Streamlit Cloud 배포 시 Secrets 설정 방법
Streamlit Cloud의 **App settings → Secrets**에 아래 값을 입력하세요:

```toml
APP_PASSWORD = "원하시는_접속_비밀번호"
GEMINI_API_KEY = "AIza..."
SPREADSHEET_ID = "1CLHbVleZbJoRs6AMyecUVPt-JmAsCO4OywyojdQNRuw"
PHOTO_FOLDER_ID = "1j8VioFirWIep26ro0wxOGFyZFtsMmXKN"
GOOGLE_TOKEN_JSON = '''{ ... google_token.json 내용 ... }'''
```

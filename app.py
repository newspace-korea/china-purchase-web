"""중국 사입 매입 대장 & 매입규모 분석 웹 시스템 (Streamlit + Google Sheets/Drive)."""
from datetime import date
import pandas as pd
import streamlit as st

from export_utils import df_to_excel_bytes, df_to_pdf_bytes
from fta_ai import analyze_fta_rate, get_gemini_api_key
from google_store import (
    COLUMNS,
    fetch_image_bytes,
    get_setting,
    get_spreadsheet_id,
    load_ledger_df,
    save_ledger_df,
    upload_product_image,
)

st.set_page_config(
    page_title="중국 사입 매입 대장",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Impeccable Design CSS (60-30-10 절제된 컬러, Tabular Numbers, 8px 그리드)
st.markdown(
    """
    <style>
    .stApp { background-color: #f8fafc; color: #0f172a; }
    .block-container { padding-top: 3.75rem; padding-bottom: 2.5rem; max-width: 1380px; }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
        gap: 12px;
        margin: 12px 0 20px 0;
    }
    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 14px 16px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .kpi-label { font-size: 12px; font-weight: 600; color: #64748b; margin-bottom: 4px; }
    .kpi-value {
        font-size: 22px;
        font-weight: 700;
        color: #0f172a;
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
    }
    .kpi-sub { font-size: 12px; color: #475569; margin-top: 4px; font-variant-numeric: tabular-nums; }
    .section-title {
        font-size: 16px;
        font-weight: 700;
        color: #0f172a;
        margin: 8px 0 12px 0;
        padding-bottom: 6px;
        border-bottom: 1px solid #e2e8f0;
    }
    .calc-preview {
        background: #f1f5f9;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        padding: 10px 14px;
        font-size: 14px;
        font-variant-numeric: tabular-nums;
        margin: 8px 0 12px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def check_password() -> bool:
    """APP_PASSWORD 설정이 있을 경우 로그인 잠금을 적용합니다."""
    expected = get_setting("APP_PASSWORD", "").strip()
    if not expected:
        return True
    if st.session_state.get("authenticated"):
        return True

    st.markdown("## 🔒 중국 사입 매입 대장 로그인")
    st.caption("외부 접근 보호를 위해 설정된 비밀번호를 입력해 주세요.")
    with st.form("login_form", clear_on_submit=False):
        pwd = st.text_input("접속 비밀번호", type="password", placeholder="비밀번호 입력")
        submitted = st.form_submit_button("로그인", type="primary")
        if submitted:
            if pwd == expected:
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("비밀번호가 일치하지 않습니다.")
    return False


if not check_password():
    st.stop()


def refresh_data():
    st.session_state["ledger_df"] = load_ledger_df()


if "ledger_df" not in st.session_state:
    with st.spinner("구글 시트에서 매입 대장을 불러오는 중..."):
        refresh_data()

df: pd.DataFrame = st.session_state["ledger_df"]

# 상단 헤더 바
h_col1, h_col2 = st.columns([4, 1])
with h_col1:
    st.markdown("### 📦 중국 사입 매입 대장 & 매입규모 분석")
    st.caption(
        f"실시간 구글 시트 연동 · [구글 시트 원본 열기](https://docs.google.com/spreadsheets/d/{get_spreadsheet_id()})"
    )
with h_col2:
    if st.button("🔄 새로고침", use_container_width=True):
        fetch_image_bytes.clear()
        refresh_data()
        st.rerun()

tab1, tab2, tab3 = st.tabs([
    "📋 매입 대장 등록 · 조회",
    "📅 월별 매입규모 분석",
    "🏷️ 상품별 매입규모 분석",
])


# ==============================================================================
# TAB 1: 매입 대장 등록 · 수정 · 삭제 · 조회
# ==============================================================================
with tab1:
    left_col, right_col = st.columns([1.05, 1.95], gap="large")

    # 수정 모드 상태 초기화
    edit_idx = st.session_state.get("edit_row_idx", None)
    edit_row = df.iloc[edit_idx] if (edit_idx is not None and 0 <= edit_idx < len(df)) else None
    form_ver = st.session_state.get("form_ver", 0)
    k_sfx = f"{'edit_' + str(edit_idx) if edit_row is not None else 'new'}_{form_ver}"

    with left_col:
        mode_label = f"✏️ 매입 내역 수정 (#{edit_idx + 1})" if edit_row is not None else "➕ 신규 매입 등록"
        st.markdown(f'<div class="section-title">{mode_label}</div>', unsafe_allow_html=True)

        if edit_row is not None:
            if st.button("↩️ 수정 취소 (신규 등록으로 전환)", use_container_width=True):
                st.session_state["edit_row_idx"] = None
                st.session_state["form_ver"] = form_ver + 1
                st.session_state.pop("ai_fta_rate", None)
                st.session_state.pop("ai_fta_text", None)
                st.rerun()

        default_date = date.today()
        if edit_row is not None and str(edit_row["날짜"]).strip():
            try:
                default_date = pd.to_datetime(edit_row["날짜"]).date()
            except Exception:
                pass

        in_date = st.date_input("매입 날짜", value=default_date, key=f"f_date_{k_sfx}")
        in_name = st.text_input("상품명 *", value=str(edit_row["상품명"]) if edit_row is not None else "", key=f"f_name_{k_sfx}")

        c1, c2 = st.columns(2)
        with c1:
            in_color = st.text_input("색상/옵션", value=str(edit_row["색상"]) if edit_row is not None else "", key=f"f_color_{k_sfx}")
        with c2:
            default_fta = float(
                st.session_state.get("ai_fta_rate", edit_row["FTA관세율"] if edit_row is not None else 0.0)
            )
            in_fta = st.number_input("FTA 관세율 (%)", min_value=0.0, max_value=100.0, step=0.5, value=default_fta, key=f"f_fta_{k_sfx}")

        c3, c4 = st.columns(2)
        with c3:
            in_qty = st.number_input("수량 (개)", min_value=0, step=10, value=int(edit_row["수량"]) if edit_row is not None else 0, key=f"f_qty_{k_sfx}")
        with c4:
            in_price = st.number_input("매입단가 (CNY)", min_value=0.0, step=0.1, format="%.2f", value=float(edit_row["매입단가(CNY)"]) if edit_row is not None else 0.0, key=f"f_price_{k_sfx}")

        c5, c6, c7 = st.columns(3)
        with c5:
            in_domestic = st.number_input("내륙운송비", min_value=0.0, step=1.0, format="%.2f", value=float(edit_row["내륙운송비(CNY)"]) if edit_row is not None else 0.0, key=f"f_dom_{k_sfx}")
        with c6:
            in_work = st.number_input("작업비", min_value=0.0, step=1.0, format="%.2f", value=float(edit_row["작업비(CNY)"]) if edit_row is not None else 0.0, key=f"f_work_{k_sfx}")
        with c7:
            in_agent_rate = st.number_input("수수료율 (%)", min_value=0.0, max_value=100.0, step=0.5, format="%.1f", value=float(edit_row["에이전트수수료율(%)"]) if edit_row is not None else 10.0, key=f"f_rate_{k_sfx}")

        # 실시간 합계 계산 미리보기
        purchase_total = float(in_price) * int(in_qty)
        agent_fee = round((purchase_total + float(in_domestic)) * (float(in_agent_rate) / 100.0), 2)
        total_price = round(purchase_total + float(in_domestic) + float(in_work) + agent_fee, 2)
        st.markdown(
            f'<div class="calc-preview">상품합계: <b>{purchase_total:,.2f}</b> CNY &nbsp;|&nbsp; '
            f'에이전트 수수료: <b>{agent_fee:,.2f}</b> CNY &nbsp;|&nbsp; '
            f'총 매입합계: <b style="color:#2563eb;">{total_price:,.2f} CNY</b></div>',
            unsafe_allow_html=True,
        )

        # 제품 사진 업로드 & 기존 사진 미리보기 & Gemini AI FTA 분석
        uploaded_img = st.file_uploader("제품 사진 업로드 (선택 · 자동 압축 저장)", type=["jpg", "jpeg", "png", "webp"], key=f"f_img_{k_sfx}")
        existing_img_ref = str(edit_row["이미지경로"]) if edit_row is not None else ""

        preview_bytes = None
        if uploaded_img is not None:
            preview_bytes = uploaded_img.getvalue()
        elif existing_img_ref:
            preview_bytes = fetch_image_bytes(existing_img_ref)

        if preview_bytes:
            img_c1, img_c2 = st.columns([1, 1.4])
            with img_c1:
                st.image(preview_bytes, width=150, caption="제품 사진 미리보기")
            with img_c2:
                if st.button("✨ AI 한-중 FTA 관세율 분석", use_container_width=True):
                    api_key = get_gemini_api_key()
                    if not api_key:
                        st.error("GEMINI_API_KEY가 설정되어 있지 않습니다.")
                    else:
                        with st.spinner("관세사 AI가 이미지를 분석 중입니다..."):
                            try:
                                rate, explanation = analyze_fta_rate(preview_bytes, api_key)
                                st.session_state["ai_fta_rate"] = rate
                                st.session_state[f"f_fta_{k_sfx}"] = float(rate)
                                st.session_state["ai_fta_text"] = explanation
                                st.rerun()
                            except Exception as e:
                                st.error(f"AI 분석 실패: {e}")

        if st.session_state.get("ai_fta_text"):
            with st.expander("✨ AI 관세율 분석 결과", expanded=True):
                st.write(st.session_state["ai_fta_text"])

        in_memo = st.text_area("기타사항 (메모)", value=str(edit_row["기타사항"]) if edit_row is not None else "", height=75, key=f"f_memo_{k_sfx}")

        btn_save_label = "💾 수정 내용 저장" if edit_row is not None else "💾 신규 매입 저장"
        if st.button(btn_save_label, type="primary", use_container_width=True):
            if not in_name.strip():
                st.warning("상품명은 필수입니다.")
            else:
                with st.spinner("구글 시트 및 드라이브에 저장 중..."):
                    final_img_ref = existing_img_ref
                    if uploaded_img is not None:
                        final_img_ref = upload_product_image(uploaded_img.getvalue(), uploaded_img.name)

                    new_row = {
                        "날짜": in_date.strftime("%Y-%m-%d"),
                        "상품명": in_name.strip(),
                        "색상": in_color.strip(),
                        "FTA관세율": float(in_fta),
                        "수량": int(in_qty),
                        "매입단가(CNY)": float(in_price),
                        "내륙운송비(CNY)": float(in_domestic),
                        "작업비(CNY)": float(in_work),
                        "에이전트수수료율(%)": float(in_agent_rate),
                        "에이전트수수료(CNY)": agent_fee,
                        "매입합계(CNY)": total_price,
                        "이미지경로": final_img_ref,
                        "기타사항": in_memo.strip(),
                    }

                    updated_df = df.copy()
                    if edit_row is not None:
                        for k, v in new_row.items():
                            updated_df.loc[edit_idx, k] = v
                    else:
                        updated_df = pd.concat([updated_df, pd.DataFrame([new_row])], ignore_index=True)

                    save_ledger_df(updated_df)
                    st.session_state["edit_row_idx"] = None
                    st.session_state["form_ver"] = form_ver + 1
                    st.session_state.pop("ai_fta_rate", None)
                    st.session_state.pop("ai_fta_text", None)
                    refresh_data()
                    st.success("저장되었습니다!")
                    st.rerun()

    with right_col:
        st.markdown('<div class="section-title">📑 매입 대장 내역 & 검색</div>', unsafe_allow_html=True)

        # 검색 필터
        f1, f2, f3 = st.columns([1, 1, 1.6])
        with f1:
            start_d = st.text_input("시작일 (YYYY-MM-DD)", value="", placeholder="예: 2026-01-01")
        with f2:
            end_d = st.text_input("종료일 (YYYY-MM-DD)", value="", placeholder="예: 2026-12-31")
        with f3:
            kw = st.text_input("상품명/메모 검색", value="", placeholder="검색어 입력...")

        filtered = df.copy()
        if start_d.strip():
            filtered = filtered[filtered["날짜"] >= start_d.strip()]
        if end_d.strip():
            filtered = filtered[filtered["날짜"] <= end_d.strip()]
        if kw.strip():
            k_low = kw.strip().lower()
            filtered = filtered[
                filtered["상품명"].str.lower().str.contains(k_low, na=False)
                | filtered["기타사항"].str.lower().str.contains(k_low, na=False)
            ]

        # 요약 KPI
        f_cnt = len(filtered)
        f_qty = int(filtered["수량"].sum()) if f_cnt else 0
        f_sum = float(filtered["매입합계(CNY)"].sum()) if f_cnt else 0.0
        st.markdown(
            f"""
            <div class="kpi-grid">
                <div class="kpi-card">
                    <div class="kpi-label">조회 건수</div>
                    <div class="kpi-value">{f_cnt:,} 건</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">총 매입 수량</div>
                    <div class="kpi-value">{f_qty:,} 개</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">총 매입 합계</div>
                    <div class="kpi-value" style="color:#2563eb;">{f_sum:,.2f} CNY</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # 내보내기 버튼
        ex1, ex2, _ = st.columns([1, 1, 2])
        with ex1:
            st.download_button(
                "📥 엑셀(.xlsx) 다운로드",
                data=df_to_excel_bytes(filtered),
                file_name=f"중국사입_매입대장_{date.today().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with ex2:
            pdf_bytes = df_to_pdf_bytes(filtered)
            if pdf_bytes:
                st.download_button(
                    "📄 PDF 리포트 다운로드",
                    data=pdf_bytes,
                    file_name=f"중국사입_리포트_{date.today().strftime('%Y%m%d')}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )

        # 테이블 표시 (최신순 정렬 + 행 선택)
        display_df = filtered.iloc[::-1].copy()
        display_cols = [
            "날짜", "상품명", "색상", "수량", "매입단가(CNY)",
            "에이전트수수료(CNY)", "매입합계(CNY)", "FTA관세율", "기타사항",
        ]
        event = st.dataframe(
            display_df[display_cols],
            use_container_width=True,
            height=430,
            hide_index=False,
            on_select="rerun",
            selection_mode="single-row",
            column_config={
                "매입단가(CNY)": st.column_config.NumberColumn(format="%.2f"),
                "에이전트수수료(CNY)": st.column_config.NumberColumn(format="%.2f"),
                "매입합계(CNY)": st.column_config.NumberColumn(format="%.2f"),
                "FTA관세율": st.column_config.NumberColumn("FTA(%)", format="%.1f"),
            },
        )

        selected_rows = event.selection.rows if event and event.selection else []
        if selected_rows:
            orig_idx = int(display_df.index[selected_rows[0]])
            sel_row = df.loc[orig_idx]
            st.markdown("#### 🔍 선택 항목 상세 보기")
            d_c1, d_c2 = st.columns([1, 2.2])
            with d_c1:
                sel_img = fetch_image_bytes(str(sel_row["이미지경로"]))
                if sel_img:
                    st.image(sel_img, width=180)
                else:
                    st.info("등록된 제품 사진이 없습니다.")
            with d_c2:
                st.markdown(f"**{sel_row['상품명']}** (`{sel_row['색상'] or '기본'}`) · {sel_row['날짜']}")
                st.write(
                    f"- 수량: **{int(sel_row['수량']):,}개** | 단가: **{sel_row['매입단가(CNY)']:,.2f} CNY** | "
                    f"매입합계: **{sel_row['매입합계(CNY)']:,.2f} CNY**"
                )
                if str(sel_row["기타사항"]).strip():
                    st.caption(f"메모: {sel_row['기타사항']}")

                act1, act2 = st.columns(2)
                with act1:
                    if st.button("✏️ 이 내역 불러와 수정하기", use_container_width=True):
                        st.session_state["edit_row_idx"] = orig_idx
                        st.session_state["form_ver"] = st.session_state.get("form_ver", 0) + 1
                        st.session_state.pop("ai_fta_rate", None)
                        st.session_state.pop("ai_fta_text", None)
                        st.rerun()
                with act2:
                    if st.button("🗑️ 이 내역 삭제하기", use_container_width=True):
                        new_df = df.drop(index=orig_idx).reset_index(drop=True)
                        save_ledger_df(new_df)
                        st.session_state["edit_row_idx"] = None
                        st.session_state["form_ver"] = st.session_state.get("form_ver", 0) + 1
                        refresh_data()
                        st.success("삭제되었습니다.")
                        st.rerun()


# ==============================================================================
# TAB 2: 월별 매입규모 분석
# ==============================================================================
with tab2:
    st.markdown('<div class="section-title">📅 월별 매입규모 분석</div>', unsafe_allow_html=True)
    if df.empty:
        st.info("표시할 매입 내역이 없습니다.")
    else:
        years = sorted(df["날짜"].str.slice(0, 4).dropna().unique().tolist(), reverse=True)
        sel_year = st.selectbox("분석 연도 선택", years, index=0)
        df_y = df[df["날짜"].str.startswith(sel_year)].copy()
        df_y["월"] = df_y["날짜"].str.slice(5, 7)

        y_cnt = len(df_y)
        y_qty = int(df_y["수량"].sum())
        y_fee = float(df_y["에이전트수수료(CNY)"].sum())
        y_sum = float(df_y["매입합계(CNY)"].sum())

        st.markdown(
            f"""
            <div class="kpi-grid">
                <div class="kpi-card"><div class="kpi-label">{sel_year}년 매입 건수</div><div class="kpi-value">{y_cnt:,} 건</div></div>
                <div class="kpi-card"><div class="kpi-label">{sel_year}년 총 수량</div><div class="kpi-value">{y_qty:,} 개</div></div>
                <div class="kpi-card"><div class="kpi-label">{sel_year}년 에이전트 수수료</div><div class="kpi-value">{y_fee:,.2f} CNY</div></div>
                <div class="kpi-card"><div class="kpi-label">{sel_year}년 총 매입규모</div><div class="kpi-value" style="color:#2563eb;">{y_sum:,.2f} CNY</div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        m_summary = (
            df_y.groupby("월", as_index=False)
            .agg(
                건수=("날짜", "count"),
                수량합계=("수량", "sum"),
                수수료합계=("에이전트수수료(CNY)", "sum"),
                매입합계=("매입합계(CNY)", "sum"),
            )
            .sort_values("월")
        )
        m_summary["월표시"] = m_summary["월"] + "월"

        mc1, mc2 = st.columns([1.2, 1.3], gap="large")
        with mc1:
            st.markdown("##### 월별 요약표")
            st.dataframe(
                m_summary[["월표시", "건수", "수량합계", "수수료합계", "매입합계"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "수수료합계": st.column_config.NumberColumn(format="%.2f"),
                    "매입합계": st.column_config.NumberColumn(format="%.2f"),
                },
            )
        with mc2:
            st.markdown("##### 월별 매입합계 추이 (CNY)")
            st.bar_chart(m_summary.set_index("월표시")["매입합계"], color="#2563eb")

        sel_month = st.selectbox("상세 조회할 월 선택", m_summary["월"].tolist(), format_func=lambda m: f"{sel_year}년 {m}월")
        df_m = df_y[df_y["월"] == sel_month]
        prod_m = (
            df_m.groupby(["상품명", "색상"], as_index=False)
            .agg(
                건수=("날짜", "count"),
                수량합계=("수량", "sum"),
                평균단가=("매입단가(CNY)", "mean"),
                수수료합계=("에이전트수수료(CNY)", "sum"),
                매입합계=("매입합계(CNY)", "sum"),
            )
            .sort_values("매입합계", ascending=False)
        )
        st.markdown(f"##### {sel_year}년 {sel_month}월 품목별 상세")
        st.dataframe(prod_m, use_container_width=True, hide_index=True)


# ==============================================================================
# TAB 3: 상품별 매입규모 분석
# ==============================================================================
with tab3:
    st.markdown('<div class="section-title">🏷️ 상품별 매입규모 분석</div>', unsafe_allow_html=True)
    if df.empty:
        st.info("표시할 매입 내역이 없습니다.")
    else:
        p_kw = st.text_input("상품명 검색 필터", value="", placeholder="예: 램프, 벨트, 홀더...", key="p_search")
        df_p = df.copy()
        if p_kw.strip():
            df_p = df_p[df_p["상품명"].str.lower().str.contains(p_kw.strip().lower(), na=False)]

        total_all = float(df_p["매입합계(CNY)"].sum())
        grouped = (
            df_p.groupby("상품명", as_index=False)
            .agg(
                매입횟수=("날짜", "count"),
                총수량=("수량", "sum"),
                평균단가=("매입단가(CNY)", "mean"),
                총수수료=("에이전트수수료(CNY)", "sum"),
                총매입합계=("매입합계(CNY)", "sum"),
            )
            .sort_values("총매입합계", ascending=False)
            .reset_index(drop=True)
        )
        grouped.insert(0, "순위", range(1, len(grouped) + 1))
        grouped["비중(%)"] = (grouped["총매입합계"] / total_all * 100).round(1) if total_all > 0 else 0.0

        st.markdown(
            f"""
            <div class="kpi-grid">
                <div class="kpi-card"><div class="kpi-label">분석 품목 수</div><div class="kpi-value">{len(grouped):,} 개</div></div>
                <div class="kpi-card"><div class="kpi-label">전체 매입규모</div><div class="kpi-value" style="color:#2563eb;">{total_all:,.2f} CNY</div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        p_event = st.dataframe(
            grouped,
            use_container_width=True,
            height=340,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            column_config={
                "평균단가": st.column_config.NumberColumn(format="%.2f"),
                "총수수료": st.column_config.NumberColumn(format="%.2f"),
                "총매입합계": st.column_config.NumberColumn(format="%.2f"),
                "비중(%)": st.column_config.NumberColumn(format="%.1f%%"),
            },
        )

        if not grouped.empty:
            raw_sel = p_event.selection.rows if (p_event and p_event.selection) else []
            sel_idx = int(raw_sel[0]) if raw_sel and 0 <= int(raw_sel[0]) < len(grouped) else 0
            target_prod = grouped.iloc[sel_idx]["상품명"]
            prod_sub = df_p[df_p["상품명"] == target_prod].copy()
            prod_sub["색상_표시"] = prod_sub["색상"].replace("", "단일/기본색상")
            color_df = (
                prod_sub.groupby("색상_표시", as_index=False)
                .agg(
                    매입횟수=("날짜", "count"),
                    수량합계=("수량", "sum"),
                    평균단가=("매입단가(CNY)", "mean"),
                    수수료합계=("에이전트수수료(CNY)", "sum"),
                    매입합계=("매입합계(CNY)", "sum"),
                )
                .sort_values("매입합계", ascending=False)
            )
            st.markdown(f"##### 🎨 [{target_prod}] 색상별 상세 집계 & 대표 사진")
            sc1, sc2 = st.columns([1, 2.5])
            with sc1:
                rep_img = None
                for ref in prod_sub["이미지경로"].tolist():
                    rep_img = fetch_image_bytes(str(ref))
                    if rep_img:
                        break
                if rep_img:
                    st.image(rep_img, width=180)
                else:
                    st.info("대표 사진 없음")
            with sc2:
                st.dataframe(color_df, use_container_width=True, hide_index=True)

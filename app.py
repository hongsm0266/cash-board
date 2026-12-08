import socket
socket.setdefaulttimeout(60.0)

import streamlit as st
import pandas as pd
import numpy as np
import json
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import plotly.graph_objects as go
import re
import time
import calendar

st.set_page_config(page_title="영업3부 상품계약 종합관리", layout="wide")
SHEET_URL = "https://docs.google.com/spreadsheets/d/1LhPBow3YyYlBEDxf0oG1FJeiYuBxL3MA6sLr_ZsM3WA/edit?gid=1748736055#gid=1748736055"

PROD_CAT1_8 = [
    '수납', '침실침대', '매트리스',
    '소파', '주방(식탁·의자)', '학생방', '서재', '기타'
]

COUPON_6_MAP = {
    '[신학기 OFF] 조이 책상 구매시 단품 할인': '조이책상+단품할인',
    '[OFF 신학기] 조이시리즈 특가': '조이책상할인',
    '[신학기] 조이 집중팩 특가': '조이책상+집중팩할인',
    '[OFF] 조이 집중팩 구매시 의자 20%할인': '집중팩+의자할인',
    '[OFF] 조이 책상 구매시 의자 10% 할인': '조이책상+의자할인',
    '[OFF] 집중팩+의자 구매시 단품 할인': '조이책상+집중팩+단품할인'
}

EXCLUDED_HCS = ["장재형", "강지인", "이민호"]
EXCLUDED_DIRECT_STORES = ["INT위탁판매대리점_경인대표", "위탁판매대리점_경인대표"]

CUSTOM_RANGE_OPT = "✏️ 기간 직접 선택 (시작일~마감일)"


def _format_week_span(ws_d, we_d):
    if ws_d.month == we_d.month:
        return f"{ws_d.strftime('%m.%d')}~{we_d.strftime('%d')}"
    return f"{ws_d.strftime('%m.%d')}~{we_d.strftime('%m.%d')}"


def _load_service_account_dict():
    if "gcp_service_account" in st.secrets:
        sa_raw = dict(st.secrets["gcp_service_account"])
        if "private_key" in sa_raw and isinstance(sa_raw["private_key"], str):
            sa_raw["private_key"] = sa_raw["private_key"].replace("\\n", "\n")
        return sa_raw
    if "gcp" in st.secrets:
        gcp_sec = st.secrets["gcp"]
        if "key" in gcp_sec:
            raw_k = gcp_sec["key"]
            creds_dict = dict(raw_k) if isinstance(raw_k, dict) else json.loads(raw_k)
            if "private_key" in creds_dict and isinstance(creds_dict["private_key"], str):
                creds_dict["private_key"] = creds_dict["private_key"].replace("\\n", "\n")
            return creds_dict
    raise KeyError("st.secrets에 'gcp_service_account' 또는 'gcp' 설정이 없습니다.")


@st.cache_resource
def init_connection():
    try:
        creds_dict = _load_service_account_dict()
        creds = Credentials.from_service_account_info(
            creds_dict,
            scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        )
        return gspread.authorize(creds)
    except Exception as e:
        st.error(f"구글 API 키 오류: {e}")
        return None


client = init_connection()
current_date = datetime.now()

css_styles = [
    "<style>",
    "@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&display=swap');",
    "html, body, [class*='css'], [class*='st-'], th, td { font-family: 'Noto Sans KR', sans-serif !important; }",
    "div[data-testid='stTabs'] div[role='tablist'] { gap: 8px; border-bottom: 2px solid #cbd5e1; padding-bottom: 6px; margin-bottom: 10px; }",
    "div[data-testid='stTabs'] button { font-size: 15px !important; font-weight: 800 !important; color: #334155 !important; background-color: #f1f5f9 !important; border: 1.5px solid #cbd5e1 !important; border-radius: 8px 8px 0 0 !important; padding: 9px 18px !important; cursor: pointer !important; transition: all 0.15s ease !important; }",
    "div[data-testid='stTabs'] button:hover { background-color: #e2e8f0 !important; color: #0f172a !important; border-color: #94a3b8 !important; }",
    "div[data-testid='stTabs'] button[aria-selected='true'] { color: #ffffff !important; background: linear-gradient(90deg, #991b1b 0%, #dc2626 100%) !important; font-weight: 900 !important; border: 1.5px solid #991b1b !important; border-bottom: 3px solid #fde047 !important; box-shadow: 0 3px 8px rgba(185,28,28,0.25) !important; }",
    "div[data-testid='stSelectbox'] div[data-baseweb='select'] > div { border: 2px solid #1e293b !important; background-color: #ffffff !important; color: #0f172a !important; font-weight: 900 !important; }",
    "div[data-testid='stSelectbox'] div[data-baseweb='select'] * { color: #0f172a !important; font-weight: 900 !important; }",
    ".hero-banner { background: linear-gradient(90deg, #7f1d1d 0%, #b91c1c 55%, #dc2626 100%); color: white; padding: 15px 20px; border-radius: 12px; margin-bottom: 12px; border: 2px solid #991b1b; box-shadow: 0 4px 12px rgba(127,29,29,0.2); }",
    ".hero-top { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; }",
    ".hero-title { font-size: 20px !important; font-weight: 900 !important; color: #ffffff !important; margin: 0; }",
    ".hero-sub { font-size: 14px; font-weight: 900; color: #fde047; }",
    ".filter-card { background: #ffffff; border: 1.5px solid #cbd5e1; border-radius: 10px; padding: 12px 16px; margin-bottom: 10px; box-shadow: 0 2px 6px rgba(15,23,42,0.04); }",
    ".summary-box-curr { background: #0f172a; color: #ffffff; padding: 15px 18px; border-radius: 10px; border-left: 6px solid #facc15; box-shadow: 0 3px 10px rgba(15,23,42,0.14); min-height: 124px; height: 100%; display: flex; flex-direction: column; justify-content: center; }",
    ".summary-box-prev { background: #e0f2fe; color: #0f172a; padding: 15px 18px; border-radius: 10px; border: 1.5px solid #7dd3fc; border-left: 6px solid #1d4ed8; box-shadow: 0 3px 10px rgba(30,58,138,0.08); min-height: 124px; height: 100%; display: flex; flex-direction: column; justify-content: center; }",
    ".sum-main-line { display:flex; align-items:center; flex-wrap:wrap; gap:6px; font-size: 15px; font-weight: 900; line-height: 1.45; }",
    ".sum-sub-line { display:flex; align-items:center; flex-wrap:wrap; gap:6px; font-size: 14px; font-weight: 900; line-height: 1.45; margin-top: 8px; padding-left: 4px; }",
    ".section-card { border-radius: 10px; padding: 10px 14px; margin: 6px 0; box-shadow: 0 2px 6px rgba(0,0,0,0.05); }",
    ".sub-split-card { background: #f1f5f9; border: 1.5px solid #93c5fd; border-left: 5px solid #2563eb; border-radius: 10px; padding: 11px 14px; height: 100%; box-shadow: 0 2px 5px rgba(15,23,42,0.05); }",
    ".pkg-kpi-card { background: #ffffff; border: 1.5px solid #cbd5e1; border-left: 5px solid #1d4ed8; border-radius: 10px; padding: 12px 14px; min-height: 136px; height: 100%; display: flex; flex-direction: column; justify-content: space-between; box-sizing: border-box; box-shadow: 0 2px 6px rgba(15,23,42,0.05); }",
    ".pkg-combo-card { background: #f8fafc; border: 1.5px solid #93c5fd; border-top: 4px solid #1e3a8a; border-radius: 10px; padding: 11px 13px; min-height: 116px; height: 100%; display: flex; flex-direction: column; justify-content: space-between; box-sizing: border-box; box-shadow: 0 2px 5px rgba(15,23,42,0.05); }",
    ".rank-card { background: #ffffff; border: 1.5px solid #cbd5e1; border-top: 4px solid #1e3a8a; border-radius: 10px; padding: 12px 14px; height: 100%; box-shadow: 0 2px 6px rgba(15,23,42,0.05); }",
    ".wk-sector-card { background: #eff6ff; border: 1.5px solid #93c5fd; border-left: 5px solid #1d4ed8; border-radius: 10px; padding: 11px 14px; min-height: 118px; height: 100%; display: flex; flex-direction: column; justify-content: flex-start; box-shadow: 0 2px 5px rgba(30,58,138,0.06); }",
    ".cat1-strip { height: 4px; border-radius: 4px; background: #2563eb; margin-bottom: 4px; }",
    ".cat1-strip-active { height: 4px; border-radius: 4px; background: #dc2626; margin-bottom: 4px; }",
    ".sub-pick-lbl { font-size: 12.5px; font-weight: 900; color: #1e3a8a; padding-top: 9px; white-space: nowrap; }",
    ".vdt-table-container { width: 100%; max-height: 65vh; overflow: auto; border: 1px solid #cbd5e1; border-radius: 8px; margin-top: 8px; }",
    ".wow-table { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 12.5px; margin-bottom: 14px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }",
    ".wow-table thead th { position: static !important; height: auto !important; vertical-align: middle !important; background-color: #1e293b; color: white; padding: 6px 3px !important; text-align: center; border: 1px solid #334155; font-weight: 900; font-size: 12px; line-height: 1.25 !important; word-break: keep-all; }",
    ".wow-table thead th.sub-th { background-color: #334155 !important; color: #e2e8f0 !important; font-size: 11px !important; font-weight: 800 !important; padding: 5px 2px !important; }",
    ".wow-table td { padding: 5px 4px; text-align: right; border: 1px solid #cbd5e1; background-color: white; font-size: 12.5px; font-weight: 900; letter-spacing: -0.3px; word-break: keep-all; vertical-align: middle; line-height: 1.25; }",
    ".wow-table td.sub-td { font-size: 12px; font-weight: 900; background-color: #dbeafe; color: #0f172a; padding: 5px 4px; }",
    ".wow-same { color: #475569; font-weight: 800; }",
    "div.stButton > button { background: #ffffff !important; color: #0f172a !important; font-size: 13px !important; font-weight: 800 !important; border-radius: 7px !important; padding: 6px 10px !important; border: 1px solid #cbd5e1 !important; height: auto !important; min-height: 36px; border-bottom: 2px solid #94a3b8 !important; transition: all 0.1s ease !important; white-space: nowrap !important; }",
    "div.stButton > button[kind='primary'], div.stButton > button[data-testid='stBaseButton-primary'] { background: #fee2e2 !important; color: #991b1b !important; font-weight: 900 !important; border: 1.5px solid #ef4444 !important; border-bottom: 2.5px solid #b91c1c !important; }",
    "</style>"
]
st.markdown("".join(css_styles), unsafe_allow_html=True)

st.markdown(
    "<div class='hero-banner'>"
    "<div class='hero-top'>"
    "<div class='hero-title'>📦 영업3부 상품계약 종합관리</div>"
    f"<div class='hero-sub'>({current_date.strftime('%y년 %m월 %d일')} 기준 · 계약지표 · 단위: 천원)</div>"
    "</div></div>",
    unsafe_allow_html=True
)


def clean_str(val):
    return re.sub(r'\s+', '', str(val or '')).strip()


def clean_code(val):
    s = str(val or '').strip()
    if not s or s.lower() in ['nan', 'none']:
        return ''
    if s.endswith('.0'):
        s = s[:-2]
    s = re.sub(r'\s+', '', s).upper().lstrip('0')
    return s


def clean_emp_name(val):
    s = str(val or '').strip()
    if not s or s.lower() in ['nan', 'none']:
        return ''
    s = s.split('(')[0]
    s = re.sub(r'\s+', '', s)
    s = re.sub(r'\d+', '', s)
    return s


def get_prev_month_date(dt_obj, months_back):
    m = dt_obj.month - months_back
    y = dt_obj.year
    while m <= 0:
        m += 12
        y -= 1
    last_day_of_target_month = calendar.monthrange(y, m)[1]
    target_d = min(dt_obj.day, last_day_of_target_month)
    return datetime(y, m, target_d).date()


def safe_api_call(func, *args, **kwargs):
    for attempt in range(6):
        try:
            return func(*args, **kwargs)
        except gspread.exceptions.APIError as e:
            if "429" in str(e) and attempt < 5:
                time.sleep(15 * (attempt + 1))
                continue
            raise e


def _is_sejong_store(name_str):
    c_s = clean_str(name_str)
    return any(k in c_s for k in ["세종", "한밭", "701347"])


def _normalize_store_name(raw_store, biz_type):
    s = str(raw_store or '').strip()
    if _is_sejong_store(s):
        return "세종"
    return s if s else ("미분류 직매장" if biz_type == "직매장" else "미분류 대리점")


def _map_dealer_region_s_col(s_val):
    c_s = clean_str(s_val)
    if any(k in c_s for k in ["충청", "충북", "충남", "대전", "세종", "호남", "전북", "전남", "광주", "익산", "한밭"]):
        return "충청호남"
    if any(k in c_s for k in ["영남", "대구", "부산", "울산", "경남", "경북", "김해", "창원", "포항", "안동", "구미", "양산"]):
        return "영남대구"
    return "수도권"


def _parse_basic_info_master(raw_rows):
    code_to_entries = {}
    name_store_to_entries = {}
    sell_to_store = {}
    store_to_region = {}

    if not raw_rows or len(raw_rows) < 2:
        return code_to_entries, name_store_to_entries, sell_to_store, store_to_region

    def _register_entry(biz_type, biz_col_v, sell_col_v, chg_store_v, emp_code, emp_name, reg_s_col=""):
        store_n = _normalize_store_name(chg_store_v or sell_col_v or biz_col_v, biz_type)
        if biz_type == "직매장" and (clean_str(store_n) in [clean_str(x) for x in EXCLUDED_DIRECT_STORES] or "위탁판매대리점_경인대표" in store_n):
            return

        emp_n = clean_emp_name(emp_name)
        code_c = clean_code(emp_code)

        if biz_type == "대리점":
            reg_lbl = _map_dealer_region_s_col(reg_s_col or biz_col_v or store_n)
            store_to_region[clean_str(store_n)] = reg_lbl
            if sell_col_v:
                store_to_region[clean_str(_normalize_store_name(sell_col_v, biz_type))] = reg_lbl
            if biz_col_v:
                store_to_region[clean_str(biz_col_v)] = reg_lbl

        if sell_col_v:
            sell_to_store[clean_str(sell_col_v)] = (biz_type, store_n)
        if biz_col_v:
            sell_to_store.setdefault(clean_str(biz_col_v), (biz_type, store_n))

        if not emp_n or emp_n in EXCLUDED_HCS or emp_n in ["영업사원명", "직매영업사원명(SAP)", "代대리점영업사원명(SAP)"]:
            return

        is_sejong = (store_n == "세종") or _is_sejong_store(chg_store_v) or _is_sejong_store(sell_col_v)
        final_store = "세종" if is_sejong else store_n
        person_key = emp_n if is_sejong else f"{final_store}__{emp_n}"

        entry = {
            "biz_type": biz_type,
            "store_name": final_store,
            "emp_name": emp_n,
            "person_key": person_key,
            "is_sejong": is_sejong,
        }

        if code_c:
            code_to_entries.setdefault(code_c, []).append(entry)
        name_store_to_entries.setdefault((emp_n, final_store), []).append(entry)
        name_store_to_entries.setdefault((emp_n, ""), []).append(entry)

    for r in raw_rows[1:155]:
        l_val = str(r[11]).strip() if len(r) > 11 and r[11] is not None else ""
        m_val = str(r[12]).strip() if len(r) > 12 and r[12] is not None else ""
        n_val = str(r[13]).strip() if len(r) > 13 and r[13] is not None else ""
        o_val = str(r[14]).strip() if len(r) > 14 and r[14] is not None else ""
        p_val = str(r[15]).strip() if len(r) > 15 and r[15] is not None else ""
        q_val = str(r[16]).strip() if len(r) > 16 and r[16] is not None else ""
        if l_val == "직매장" or any([m_val, n_val, o_val, p_val, q_val]):
            _register_entry("직매장", m_val, n_val, o_val, p_val, q_val)

        r_val = str(r[17]).strip() if len(r) > 17 and r[17] is not None else ""
        s_val = str(r[18]).strip() if len(r) > 18 and r[18] is not None else ""
        t_val = str(r[19]).strip() if len(r) > 19 and r[19] is not None else ""
        u_val = str(r[20]).strip() if len(r) > 20 and r[20] is not None else ""
        v_val = str(r[21]).strip() if len(r) > 21 and r[21] is not None else ""
        w_val = str(r[22]).strip() if len(r) > 22 and r[22] is not None else ""
        if r_val == "대리점" or any([s_val, t_val, u_val, v_val, w_val]):
            _register_entry("대리점", s_val, t_val, u_val, v_val, w_val, reg_s_col=s_val)

    return code_to_entries, name_store_to_entries, sell_to_store, store_to_region


def _col_str_safe(df, cname, fb_idx):
    if cname in df.columns:
        return df[cname].astype(str).str.strip().replace(['nan', 'None', '<NA>'], '')
    if fb_idx < len(df.columns):
        return df.iloc[:, fb_idx].astype(str).str.strip().replace(['nan', 'None', '<NA>'], '')
    return pd.Series('', index=df.index)


def _norm_storage_name(d_name, bg_raw):
    bg_d = '시그니쳐' if bg_raw == '시그니처' else (bg_raw if bg_raw else '일반')
    dn = str(d_name).strip()
    if '바이엘' in dn:
        if re.search(r'\bSL\b', dn) or ' SL ' in dn or dn.endswith('SL') or '슬라이딩' in dn:
            base_n = '바이엘 SL'
        else:
            base_n = '바이엘'
    elif '스케치' in dn:
        base_n = '스케치 붙박이장'
    elif '인피니' in dn:
        base_n = '인피니 붙박이장'
    elif '페어' in dn:
        base_n = '페어 붙박이장'
    elif '데코' in dn:
        base_n = '데코 붙박이장'
    elif '아트월' in dn:
        base_n = '아트월 붙박이장'
    elif '뮤트' in dn:
        base_n = '뮤트 옷장'
    elif '데일리' in dn:
        base_n = '데일리 옷장'
    elif '드레스룸' in dn:
        m_dr = re.match(r'^([가-힣A-Za-z0-9]+(?:\s+[가-힣A-Za-z0-9]+)?)\s+드레스룸', dn)
        base_n = f"{m_dr.group(1)} 드레스룸" if m_dr else dn
    else:
        cleaned = re.sub(r'^[A-Z]\d+\s+', '', dn).replace(' 붙박이장', '').strip()
        base_n = f"{cleaned} 붙박이장" if cleaned else dn
    return f"{base_n}({bg_d})"


def _classify_storage_group(mdiv_val, igrp_val, room_val):
    md = str(mdiv_val or '').strip()
    ig = str(igrp_val or '').strip()
    rm = str(room_val or '').strip()
    if md == '드레스룸' or rm == '드레스룸' or ('드레스룸' in ig):
        return '드레스룸'
    if md == '옷장' or ('옷장' in ig):
        return '옷장'
    if md in ['멀티수납', '빌트인'] or ('빌트인' in ig):
        return '빌트인'
    return '붙박이장'


def _clean_table_title(row_s):
    for col_cand in ['mgrp', 'mname', 'umodel']:
        val = str(row_s[col_cand]).strip()
        if val and '의자' not in val:
            val = re.sub(r'^(주방식탁|주방\s*\d+인식탁|주방\s*식탁|식탁세트|식탁)\s*', '', val).strip()
            val = re.sub(r'\s*(화이트마블|내추럴|샌드화이트|도브베이지|화이트워시|슬림|식탁세트)$', '', val).strip()
            if val:
                return val
    return "기타 식탁"


def _empty_prod_df():
    return pd.DataFrame(columns=[
        'site_no', 'sales_order', 'order_key', 'dt',
        'biz_type', 'region_s', 'store_name', 'emp_name', 'person_key', 'emp_code',
        'pname_raw', 'igrp_raw', 'iname_raw', 'mgrp_raw', 'mname_raw', 'umodel_raw', 'mdiv_raw',
        'set_mname_raw', 'room_raw', 'storage_grp', 'is_child_room_no_aux_desk',
        'raw_sq', 'qty_cnt', 'sale_qty', 'is_amt_only', 'val_k', 'cat1', 'cat2', 'cat3', 'cat4',
        'coupon_tag', 'is_fourseason', 'is_fs_567', 'is_bed_q_up', 'is_matt_q_up',
        'is_on_biz', 'is_on_order', 'is_joy_desk', 'is_basic_grp', 'is_sig_grp', 'is_milan_wardrobe'
    ])


def _find_ae_biz_col_index(uniq_headers):
    for i, h in enumerate(uniq_headers):
        h_clean = re.sub(r'\s+', '', str(h))
        if '모델개발조직' in h_clean or '개발조직' in h_clean:
            return i
    if len(uniq_headers) > 33:
        return 33
    return len(uniq_headers) - 1 if len(uniq_headers) > 0 else -1


def _find_direct_code_col(df):
    for c in df.columns:
        c_clean = re.sub(r'\s+', '', str(c))
        if c_clean == '영업사원코드(SAP)' or '직매영업사원코드' in c_clean:
            return c
    return None


def _find_dealer_code_col(df):
    for c in df.columns:
        c_clean = re.sub(r'\s+', '', str(c))
        if '대리점영업사원코드' in c_clean:
            return c
    return None


def _find_direct_name_col(df):
    for c in df.columns:
        c_clean = re.sub(r'\s+', '', str(c))
        if c_clean == '영업사원명(SAP)' or '직매영업사원명' in c_clean:
            return c
    return None


def _find_dealer_name_col(df):
    for c in df.columns:
        c_clean = re.sub(r'\s+', '', str(c))
        if '대리점영업사원명' in c_clean:
            return c
    return None


def _parse_sap_contract_rows(raw_rows, basic_master):
    code_to_entries, name_store_to_entries, sell_to_store, store_to_region = basic_master
    if not raw_rows:
        return _empty_prod_df()

    hdr_idx = -1
    for i, r in enumerate(raw_rows[:15]):
        r_joined = " ".join([str(c) for c in r])
        if ('계약현장번호' in r_joined) or ('품목군명' in r_joined and '모델 개발조직' in r_joined):
            hdr_idx = i
            break
    if hdr_idx == -1 or hdr_idx + 1 >= len(raw_rows):
        return _empty_prod_df()

    headers = [str(c).strip() for c in raw_rows[hdr_idx]]
    seen, uniq_headers = {}, []
    for h in headers:
        if h in seen:
            seen[h] += 1
            uniq_headers.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            uniq_headers.append(h)

    max_len = len(uniq_headers)
    data_rows = [
        r[:max_len] + [''] * (max_len - len(r)) if len(r) < max_len else r[:max_len]
        for r in raw_rows[hdr_idx + 1:]
    ]
    df = pd.DataFrame(data_rows, columns=uniq_headers)

    so_col = next((c for c in df.columns if ('판매오더' in c) or (c == '오더번호')), None)
    if so_col is not None:
        df['sales_order'] = df[so_col].astype(str).str.strip().replace(['nan', 'None', ''], '')
    elif max_len > 1 and '계약현장번호' not in uniq_headers[:2]:
        c1_s = df.iloc[:, 1].astype(str).str.strip()
        df['sales_order'] = np.where(c1_s.str.contains('C', na=False), '', c1_s.replace(['nan', 'None'], ''))
    else:
        df['sales_order'] = ''

    site_col = (
        '계약현장번호'
        if '계약현장번호' in df.columns
        else (uniq_headers[2] if max_len > 2 and ('판매오더' in str(uniq_headers[1]) or df['sales_order'].str.len().mean() > 0) else uniq_headers[1])
    )
    df['site_no'] = df[site_col].astype(str).str.strip()
    df = df[(df['site_no'] != '') & (df['site_no'] != 'nan')].copy()
    if df.empty:
        return _empty_prod_df()

    df['order_key'] = np.where(df['sales_order'] != '', df['site_no'] + "__" + df['sales_order'], df['site_no'])

    date_col = '오더생성일(YYYYMMDD)'
    dt_raw = _col_str_safe(df, date_col, 5 if max_len > 5 else 4).str.replace(r'\.0$', '', regex=True).str.replace(r'[^0-9]', '', regex=True)
    df['dt'] = pd.to_datetime(dt_raw, format='%Y%m%d', errors='coerce').dt.date
    df = df[df['dt'].notna()].copy()
    if df.empty:
        return _empty_prod_df()

    biz_unit_col = '사업장명' if '사업장명' in df.columns else (uniq_headers[min(7, max_len - 1)] if max_len > 7 else None)
    store_col = '판매처명' if '판매처명' in df.columns else uniq_headers[min(8, max_len - 1)]

    d_code_col = _find_direct_code_col(df)
    a_code_col = _find_dealer_code_col(df)
    d_name_col = _find_direct_name_col(df)
    a_name_col = _find_dealer_name_col(df) or (uniq_headers[10] if max_len > 10 else None)

    qty_col = '세트 수량' if '세트 수량' in df.columns else uniq_headers[min(29, max_len - 1)]
    sale_qty_col = next((c for c in df.columns if '판매 수량' in c or '판매수량' in c), None)
    amt_col = next((c for c in df.columns if '소비자가' in c or 'OMS' in c), None)
    if amt_col is None:
        q_pos = uniq_headers.index(qty_col) if qty_col in uniq_headers else 29
        amt_col = uniq_headers[min(q_pos + 3, max_len - 1)]

    raw_biz_unit_s = df[biz_unit_col].astype(str).str.strip().replace(['nan', 'None'], '') if biz_unit_col else pd.Series('', index=df.index)
    raw_store_s = df[store_col].astype(str).str.strip().replace(['nan', 'None'], '')

    d_code_s = df[d_code_col].apply(clean_code) if d_code_col else pd.Series('', index=df.index)
    a_code_s = df[a_code_col].apply(clean_code) if a_code_col else pd.Series('', index=df.index)
    d_name_s = df[d_name_col].apply(clean_emp_name) if d_name_col else pd.Series('', index=df.index)
    a_name_s = df[a_name_col].apply(clean_emp_name) if a_name_col else pd.Series('', index=df.index)

    biz_types, region_s_list, store_names, emp_names, person_keys, eff_codes = [], [], [], [], [], []
    for r_bu, r_st, r_dc, r_ac, r_dn, r_an in zip(raw_biz_unit_s, raw_store_s, d_code_s, a_code_s, d_name_s, a_name_s):
        is_direct_row = ("직매" in r_bu) or ("직매" in r_st) or (bool(r_dc) and not r_ac) or (bool(r_dn) and not r_an)
        hint_biz = "직매장" if is_direct_row else "대리점"
        is_consignment_in_direct = is_direct_row and ("위탁" in r_st or "위탁" in r_bu)

        r_cd = r_dc if is_direct_row else (r_ac or r_dc)
        if is_consignment_in_direct and r_an:
            r_nm = r_an
        else:
            r_nm = r_dn if is_direct_row else (r_an or r_dn)

        st_info = sell_to_store.get(clean_str(r_st)) or sell_to_store.get(clean_str(r_bu))
        if st_info:
            base_biz, base_store = st_info
        else:
            base_biz = hint_biz
            base_store = _normalize_store_name(r_st or r_bu, base_biz)

        matched_entry = None
        if not is_consignment_in_direct and r_cd and r_cd in code_to_entries:
            cands = [e for e in code_to_entries[r_cd] if e["biz_type"] == base_biz] or code_to_entries[r_cd]
            if _is_sejong_store(r_st) or base_store == "세종":
                matched_entry = next((e for e in cands if e["is_sejong"]), cands[0])
            else:
                matched_entry = next((e for e in cands if e["store_name"] == base_store), cands[0])

        if matched_entry is None and r_nm:
            if _is_sejong_store(r_st) or base_store == "세종":
                cands = name_store_to_entries.get((r_nm, "세종"), []) or name_store_to_entries.get((r_nm, ""), [])
                if cands:
                    matched_entry = cands[0]
            else:
                cands = name_store_to_entries.get((r_nm, base_store), [])
                if cands:
                    matched_entry = cands[0]

        b_t = matched_entry["biz_type"] if (matched_entry and not is_consignment_in_direct) else base_biz
        s_n = "세종" if _is_sejong_store(r_st) or base_store == "세종" else (base_store if base_store else (matched_entry["store_name"] if matched_entry else "미분류"))
        e_n = r_nm if r_nm else (matched_entry["emp_name"] if (matched_entry and not is_consignment_in_direct) else "미상")
        p_k = e_n if s_n == "세종" else f"{s_n}__{e_n}"

        if b_t == "대리점":
            reg_v = (
                store_to_region.get(clean_str(s_n))
                or store_to_region.get(clean_str(r_st))
                or store_to_region.get(clean_str(r_bu))
                or _map_dealer_region_s_col(f"{r_bu} {r_st} {s_n}")
            )
        else:
            reg_v = ""

        biz_types.append(b_t)
        region_s_list.append(reg_v)
        store_names.append(s_n)
        emp_names.append(e_n)
        person_keys.append(p_k)
        eff_codes.append(r_cd)

    df['biz_type'] = biz_types
    df['region_s'] = region_s_list
    df['store_name'] = store_names
    df['emp_name'] = emp_names
    df['person_key'] = person_keys
    df['emp_code'] = eff_codes

    excl_store_mask = (df['biz_type'] == '직매장') & (
        df['store_name'].apply(clean_str).isin([clean_str(x) for x in EXCLUDED_DIRECT_STORES])
        | df['store_name'].astype(str).str.contains('위탁판매대리점_경인대표', na=False)
    )
    df = df[~excl_store_mask].copy()
    if df.empty:
        return _empty_prod_df()

    df['raw_sq'] = pd.to_numeric(df[qty_col].astype(str).str.replace(',', ''), errors='coerce').fillna(0.0)
    if sale_qty_col is not None:
        df['sale_qty'] = pd.to_numeric(df[sale_qty_col].astype(str).str.replace(',', ''), errors='coerce').fillna(0.0)
    else:
        df['sale_qty'] = df['raw_sq']
    df['val_k'] = pd.to_numeric(df[amt_col].astype(str).str.replace(',', ''), errors='coerce').fillna(0.0) / 1000.0

    p_cls = _col_str_safe(df, '상품분류명', 14)
    pname = _col_str_safe(df, '상품명', 15)
    coupon_col = _col_str_safe(df, '상품쿠폰 혜택명', 17)
    room = _col_str_safe(df, '실구분명', 18)
    igrp = _col_str_safe(df, '품목군명', 19)
    iname = _col_str_safe(df, '품목명', 20)
    mgrp = _col_str_safe(df, '모델그룹명', 21)
    mname = _col_str_safe(df, '모델명', 22)
    umodel = _col_str_safe(df, '상위모델명', 23)
    mdiv = _col_str_safe(df, '모델구분명(수납)', 24)
    set_mgrp = _col_str_safe(df, '세트 모델그룹명', 27)
    set_mname = _col_str_safe(df, '세트 모델명', 28)

    biz_idx = _find_ae_biz_col_index(uniq_headers)
    if biz_idx >= 0:
        biz_s = df.iloc[:, biz_idx].astype(str).str.strip()
        df['is_on_biz'] = (biz_s == '온라인사업부') | biz_s.str.contains('온라인사업부', na=False)
    else:
        df['is_on_biz'] = False

    on_keys = set(df.loc[df['is_on_biz'], 'order_key'].unique())
    on_sites = set(df.loc[df['is_on_biz'], 'site_no'].unique())
    df['is_on_order'] = df['order_key'].isin(on_keys) | df['site_no'].isin(on_sites)

    cat1 = pd.Series('기타', index=df.index)
    cat1[room == '서재'] = '서재'
    cat1[igrp == '서재침대'] = '서재'
    cat1[room.isin(['자녀방', '학생방'])] = '학생방'
    cat1[room == '주방'] = '주방(식탁·의자)'
    cat1[igrp.str.contains('소파|리클라이너', na=False)] = '소파'
    cat1[igrp.str.contains('매트리스', na=False)] = '매트리스'
    cat1[igrp == '침실침대'] = '침실침대'
    is_st = (p_cls == '수납') | (room == '드레스룸') | (mdiv == '드레스룸') | igrp.str.contains('옷장|빌트인', na=False)
    cat1[is_st] = '수납'

    df['cat1'] = cat1
    df['pname_raw'] = pname
    df['igrp_raw'] = igrp
    df['iname_raw'] = iname
    df['mgrp_raw'] = mgrp
    df['mname_raw'] = mname
    df['umodel_raw'] = umodel
    df['mdiv_raw'] = mdiv
    df['set_mname_raw'] = set_mname
    df['room_raw'] = room

    df['storage_grp'] = [
        _classify_storage_group(md_v, ig_v, rm_v)
        for md_v, ig_v, rm_v in zip(mdiv, igrp, room)
    ]
    df['is_child_room_no_aux_desk'] = (
        (room == '자녀방') &
        igrp.str.contains('책상', na=False) &
        (~igrp.str.contains('의자', na=False)) &
        (~iname.str.contains('보조책상', na=False)) &
        (~pname.str.contains('보조책상', na=False))
    )

    df['qty_cnt'] = 0.0
    df['is_amt_only'] = False
    df['cat2'] = ''
    df['cat3'] = ''
    df['cat4'] = ''
    df['coupon_tag'] = coupon_col.map(COUPON_6_MAP).fillna('')
    df['is_fourseason'] = False
    df['is_fs_567'] = False
    df['is_bed_q_up'] = (igrp == '침실침대') & (~iname.str.contains('SS', na=False))
    df['is_matt_q_up'] = igrp.str.contains('매트리스', na=False) & (~iname.str.contains('SS', na=False))

    df['is_basic_grp'] = mgrp.str.contains('베이직', na=False) | umodel.str.contains('베이직', na=False)
    df['is_sig_grp'] = mgrp.str.contains('시그니처|시그니쳐', na=False) | umodel.str.contains('시그니처|시그니쳐', na=False)
    df['is_milan_wardrobe'] = mgrp.str.contains('MILAN|밀란', case=False, na=False) | mname.str.contains('밀란|뮤트', na=False)

    df['is_joy_desk'] = (
        (room == '자녀방') &
        igrp.str.contains('책상', na=False) &
        (~igrp.str.contains('의자', na=False)) &
        (~iname.str.contains('보조책상', na=False)) &
        (~pname.str.contains('보조책상', na=False)) &
        (mgrp.str.contains('조이', case=False, na=False) | mname.str.contains('조이', case=False, na=False))
    )

    st_mask = (df['cat1'] == '수납')
    if st_mask.any():
        idx_m = df.index[st_mask]
        sub_t = pd.DataFrame({
            'okey': df.loc[idx_m, 'order_key'],
            'igrp': igrp.loc[idx_m], 'mgrp': mgrp.loc[idx_m],
            'mname': mname.loc[idx_m], 'umodel': umodel.loc[idx_m],
            'set_mgrp': set_mgrp.loc[idx_m], 'set_mname': set_mname.loc[idx_m],
            'sgrp': df.loc[idx_m, 'storage_grp']
        })
        okey_cat2 = {}
        for ok, g in sub_t.groupby('okey', sort=False):
            main_sg = g['sgrp'].mode().iloc[0] if not g['sgrp'].mode().empty else '붙박이장'
            pure_b = g[g['igrp'].str.endswith('몸통')]
            b_c = [x for x in pure_b['mgrp'].tolist() if x]
            if b_c:
                bg = b_c[0]
            else:
                sc = [x for x in g['set_mgrp'].tolist() if x]
                mc = [x for x in g['mgrp'].tolist() if x]
                bg = sc[0] if sc else (mc[0] if mc else '일반')

            sm = [x for x in g['set_mname'].tolist() if x]
            if sm:
                dn = sm[0]
            elif main_sg == '드레스룸':
                cands = [x for x in (pure_b['mname'].tolist() + g['mname'].tolist()) if x and 'ACC' not in x]
                dn = cands[0] if cands else '기타 드레스룸'
            else:
                dp = g[g['igrp'].str.contains('도어|SRD', na=False) & ~g['igrp'].str.contains('ACC', na=False)]
                rc = dp['mname'].tolist() + dp['umodel'].tolist() + g['umodel'].tolist() + g['mname'].tolist()
                cands = [x.replace(' 판넬', '').strip() for x in rc if x and 'ACC' not in x and x not in ['베이직', '시그니처', 'EURO', 'MILAN', 'BACH']]
                dn = cands[0] if cands else f'기타 {main_sg}'
            okey_cat2[ok] = f"[{main_sg}] {_norm_storage_name(dn, bg)}"

        df.loc[idx_m, 'cat2'] = sub_t['okey'].map(okey_cat2)
        c3_clean = igrp.loc[idx_m].str.replace(r'^(침실|드레스룸|빌트인|현관장?)\s*', '', regex=True).str.strip()
        mn_clean = mname.loc[idx_m].str.replace(r'^(침실|드레스룸|빌트인)\s*', '', regex=True).str.strip()
        df.loc[idx_m, 'cat3'] = c3_clean.replace('', '세부구성') + np.where(mn_clean != '', " · " + mn_clean, "")
        df.loc[idx_m, 'qty_cnt'] = df.loc[idx_m, 'raw_sq']

    sf_mask = (df['cat1'] == '소파')
    if sf_mask.any():
        idx_s = df.index[sf_mask]
        df.loc[idx_s, 'cat2'] = np.where(igrp.loc[idx_s].str.contains('리클라이너', na=False), '리클라이너', '일반소파')
        base_prod_s = mgrp.loc[idx_s].str.replace(r'^(거실소파|거실리클라이너|일반소파|리클라이너)\s*', '', regex=True).str.strip()
        m_s = mname.loc[idx_s].str.replace(r'^(거실소파|거실리클라이너)\s*', '', regex=True).str.strip()
        seater_s = iname.loc[idx_s].str.replace(r'^(거실소파|거실리클라이너|일반소파|리클라이너)\s*', '', regex=True).str.strip()
        df.loc[idx_s, 'cat3'] = np.where(base_prod_s != '', base_prod_s, m_s.replace('', '기본모델'))
        df.loc[idx_s, 'cat4'] = m_s.replace('', '기본모델') + np.where(seater_s != '', " (" + seater_s + ")", "")
        df.loc[idx_s, 'qty_cnt'] = df.loc[idx_s, 'raw_sq']

    m_mask = (df['cat1'] == '매트리스')
    if m_mask.any():
        idx_m = df.index[m_mask]
        df.loc[idx_m, 'cat2'] = iname.loc[idx_m].apply(lambda s: 'SS' if 'SS' in s else 'Q↑')
        def _fs_grp(mg):
            if '포시즌 5' in mg or '포시즌5' in mg: return '포시즌 5'
            if '포시즌 6' in mg or '포시즌6' in mg: return '포시즌 6'
            if '포시즌 7' in mg or '포시즌7' in mg: return '포시즌 7'
            return '그외 매트리스'
        mgrp_m = mgrp.loc[idx_m]
        df.loc[idx_m, 'cat3'] = mgrp_m.apply(_fs_grp)
        df.loc[idx_m, 'is_fourseason'] = mgrp_m.str.contains('포시즌', na=False)
        df.loc[idx_m, 'is_fs_567'] = mgrp_m.str.contains(r'포시즌\s*[567]|포시즌[567]', regex=True, na=False)
        sz_m = iname.loc[idx_m].str.replace(r'^(침실매트리스|매트리스)\s*', '', regex=True).str.strip()
        mg_m = mgrp_m.str.replace(r'^(침실매트리스|매트리스)\s*', '', regex=True).str.strip()
        df.loc[idx_m, 'cat4'] = mg_m.replace('', '매트리스') + np.where(sz_m != '', " [" + sz_m + "]", "")
        df.loc[idx_m, 'qty_cnt'] = df.loc[idx_m, 'raw_sq']

    b_mask = (df['cat1'] == '침실침대')
    if b_mask.any():
        idx_b = df.index[b_mask]
        df.loc[idx_b, 'cat2'] = iname.loc[idx_b].apply(lambda s: 'SS' if 'SS' in s else 'Q↑')
        mg_b = mgrp.loc[idx_b].str.replace(r'^(침실침대|침대)\s*', '', regex=True).str.strip()
        df.loc[idx_b, 'cat3'] = mg_b.replace('', '기타 침대')
        sz_b = iname.loc[idx_b].str.replace(r'^(침실침대|침대)\s*', '', regex=True).str.strip()
        mn_b = mname.loc[idx_b].str.replace(r'^(침실침대|침대)\s*', '', regex=True).str.strip()
        df.loc[idx_b, 'cat4'] = mn_b.replace('', '침대') + np.where(sz_b != '', " [" + sz_b + "]", "")
        df.loc[idx_b, 'qty_cnt'] = df.loc[idx_b, 'raw_sq']

    k_mask = (df['cat1'] == '주방(식탁·의자)')
    if k_mask.any():
        idx_k = df.index[k_mask]
        sub_k = pd.DataFrame({
            'okey': df.loc[idx_k, 'order_key'],
            'igrp': igrp.loc[idx_k], 'iname': iname.loc[idx_k],
            'mgrp': mgrp.loc[idx_k], 'mname': mname.loc[idx_k], 'umodel': umodel.loc[idx_k]
        })
        okey_tbl = {}
        for ok, g in sub_k.groupby('okey', sort=False):
            tbl_rows = g[~g['igrp'].str.contains('의자', na=False) & ~g['iname'].str.contains('의자', na=False)]
            okey_tbl[ok] = _clean_table_title(tbl_rows.iloc[0]) if not tbl_rows.empty else "식탁 단품/기타"

        df.loc[idx_k, 'cat2'] = sub_k['okey'].map(okey_tbl)
        is_chair_r = igrp.loc[idx_k].str.contains('의자', na=False) | iname.loc[idx_k].str.contains('의자', na=False)
        df.loc[idx_k, 'cat3'] = np.where(is_chair_r, '의자(금액포함)', '식탁본체')
        df.loc[idx_k, 'qty_cnt'] = np.where(is_chair_r, 0.0, df.loc[idx_k, 'raw_sq'])

    kd_mask = (room == '자녀방')
    if kd_mask.any():
        idx_kd = df.index[kd_mask]
        ig_kd = igrp.loc[idx_kd]
        in_kd = iname.loc[idx_kd]
        pn_kd = pname.loc[idx_kd]
        mg_kd = mgrp.loc[idx_kd].str.replace(r'^(자녀방|학생방)\s*', '', regex=True).str.strip()
        mn_kd = mname.loc[idx_kd].str.replace(r'^(자녀방|학생방)\s*', '', regex=True).str.strip()

        is_desk = ig_kd.str.contains('책상', na=False) & ~ig_kd.str.contains('의자', na=False)
        is_aux_desk = is_desk & (in_kd.str.contains('보조', na=False) | pn_kd.str.contains('보조', na=False) | mn_kd.str.contains('보조', na=False))
        is_chair = ig_kd.str.contains('의자', na=False)
        is_bed = ig_kd.str.contains('침대', na=False)

        c2_kd = pd.Series('기타', index=idx_kd)
        c2_kd[is_desk] = '책상'
        c2_kd[is_chair] = '의자'
        c2_kd[is_bed] = '침대'

        desk_type = np.where(in_kd.str.contains('일자', na=False), '일자책상',
                    np.where(in_kd.str.contains('단독', na=False), '단독책상',
                    np.where(is_aux_desk, '보조책상', '일반책상')))
        prod_d = np.where(mg_kd != '', mg_kd, mn_kd.replace('', '책상'))
        c3_kd = np.where(is_desk, prod_d + ' ' + desk_type,
                np.where(is_chair | is_bed, mn_kd.replace('', '기본'), mn_kd.replace('', '기타')))

        df.loc[idx_kd, 'cat2'] = c2_kd
        df.loc[idx_kd, 'cat3'] = c3_kd
        df.loc[idx_kd, 'qty_cnt'] = np.where(is_aux_desk, 0.0, df.loc[idx_kd, 'raw_sq'])
        df.loc[idx_kd, 'is_amt_only'] = is_aux_desk

    st_r_mask = (df['cat1'] == '서재')
    if st_r_mask.any():
        idx_st = df.index[st_r_mask]
        ig_st = igrp.loc[idx_st]
        mn_st = mname.loc[idx_st].str.replace(r'^서재\s*', '', regex=True).str.strip()
        mg_st = mgrp.loc[idx_st].str.replace(r'^서재\s*', '', regex=True).str.strip()

        is_s_desk = ig_st.str.contains('책상', na=False) & ~ig_st.str.contains('의자', na=False)
        is_s_chair = ig_st.str.contains('의자', na=False)
        is_s_bed = ig_st == '서재침대'

        c2_st = pd.Series('기타', index=idx_st)
        c2_st[is_s_desk] = '책상'
        c2_st[is_s_chair] = '의자'
        c2_st[is_s_bed] = '서재침대'

        c3_st = np.where(is_s_desk | is_s_chair | is_s_bed,
                         np.where(mn_st != '', mn_st, mg_st.replace('', '세부모델')),
                         '기타')
        df.loc[idx_st, 'cat2'] = c2_st
        df.loc[idx_st, 'cat3'] = c3_st
        df.loc[idx_st, 'qty_cnt'] = df.loc[idx_st, 'raw_sq']

    e_mask = (df['cat1'] == '기타')
    if e_mask.any():
        idx_e = df.index[e_mask]
        ig_e = igrp.loc[idx_e].str.replace(r'^(침실|거실|주방|자녀방|학생방|서재|드레스룸|공통|현관)\s*', '', regex=True).str.strip()
        mn_e = mname.loc[idx_e].str.replace(r'^(침실|거실|주방|자녀방|학생방|서재|드레스룸|공통|현관)\s*', '', regex=True).str.strip()
        df.loc[idx_e, 'cat2'] = ig_e.replace('', '기타품목')
        df.loc[idx_e, 'cat3'] = mn_e.replace('', '세부모델')
        df.loc[idx_e, 'qty_cnt'] = df.loc[idx_e, 'raw_sq']

    return df[[
        'site_no', 'sales_order', 'order_key', 'dt',
        'biz_type', 'region_s', 'store_name', 'emp_name', 'person_key', 'emp_code',
        'pname_raw', 'igrp_raw', 'iname_raw', 'mgrp_raw', 'mname_raw', 'umodel_raw', 'mdiv_raw',
        'set_mname_raw', 'room_raw', 'storage_grp', 'is_child_room_no_aux_desk',
        'raw_sq', 'qty_cnt', 'sale_qty', 'is_amt_only', 'val_k', 'cat1', 'cat2', 'cat3', 'cat4',
        'coupon_tag', 'is_fourseason', 'is_fs_567', 'is_bed_q_up', 'is_matt_q_up',
        'is_on_biz', 'is_on_order', 'is_joy_desk', 'is_basic_grp', 'is_sig_grp', 'is_milan_wardrobe'
    ]]


@st.cache_data(ttl=600, show_spinner=False)
def fetch_dept3_contract_data(has_client):
    info = {"tabs": [], "c_raw_rows": 0, "pc_rows": 0, "err": ""}
    empty_master = ({}, {}, {}, {})
    if not has_client or not client:
        info["err"] = "client 없음"
        return _empty_prod_df(), empty_master, info
    try:
        sh = safe_api_call(client.open_by_url, SHEET_URL)
        ws_objs = safe_api_call(sh.worksheets)
        info["tabs"] = [ws.title.strip() for ws in ws_objs]
        ws_map = {ws.title.strip(): ws for ws in ws_objs}

        basic_ws = ws_map.get("기본정보") or next((w for t, w in ws_map.items() if "기본정보" in t), None)
        c_ws = ws_map.get("상품계약일보") or next((w for t, w in ws_map.items() if "상품계약" in t), None)

        rb = safe_api_call(basic_ws.get_all_values) if basic_ws else []
        rc = safe_api_call(c_ws.get_all_values) if c_ws else []

        info["c_raw_rows"] = len(rc)
        basic_master = _parse_basic_info_master(rb)
        dpc = _parse_sap_contract_rows(rc, basic_master)
        info["pc_rows"] = len(dpc)
        return dpc, basic_master, info
    except Exception as e:
        info["err"] = f"{type(e).__name__}: {e}"
        return _empty_prod_df(), empty_master, info


with st.spinner("📦 영업3부 기본정보 및 상품계약일보 데이터를 불러오는 중입니다..."):
    df_pc, basic_master, p_diag = fetch_dept3_contract_data(client is not None)

if df_pc.empty:
    msg_extra = f" (시트 탭: {', '.join(p_diag['tabs'])})" if p_diag["tabs"] else ""
    err_extra = f" — 오류: {p_diag['err']}" if p_diag["err"] else ""
    st.info(f"ℹ️ `기본정보` 또는 `상품계약일보` 탭 데이터를 확인해 주세요.{msg_extra}{err_extra}")
    st.stop()

valid_dates_list = sorted([d for d in df_pc['dt'].dropna().unique() if d <= datetime.now().date()])
p_min_d = valid_dates_list[0] if valid_dates_list else datetime.now().date()
p_max_d = valid_dates_list[-1] if valid_dates_list else datetime.now().date()

mode_kr = "계약"

# 접속 기준일: 실제 현재일 기준(주간 마감 자동 전환: 12/07~13 주간에는 직전 마감 49주 조회 / 48주 비교, 12/14 월요일부터 50주 조회 / 49주 비교)
today_actual = datetime.now().date()
if 'p_ref_date' not in st.session_state:
    st.session_state['p_ref_date'] = today_actual

if 'p_custom_curr_dt' not in st.session_state:
    st.session_state['p_custom_curr_dt'] = min(max(st.session_state['p_ref_date'], p_min_d), p_max_d)

ref_dt = st.session_state['p_ref_date']
ref_curr_mtd = f"[{ref_dt.month}/{ref_dt.day}일]당월누적"
ref_mtd_opts = [ref_curr_mtd, "전월동일누적분", "전전월동일누적분", "전년동일누적분"]
def_c_prev = get_prev_month_date(ref_dt, 1)

p_mon = ref_dt - timedelta(days=ref_dt.weekday())
p_wk_ranges, p_wk_labels = [], []
for wi in range(7, -1, -1):
    ws_d = p_mon - timedelta(weeks=wi)
    we_d = ws_d + timedelta(days=6)
    p_wk_ranges.append((ws_d, we_d))
    p_wk_labels.append(f"▪️ {ws_d.isocalendar()[1]}주 ({_format_week_span(ws_d, we_d)})")

last_closed_end = p_mon - timedelta(days=1)
last_closed_start = last_closed_end - timedelta(days=6)
prev_closed_end = last_closed_start - timedelta(days=1)
prev_closed_start = prev_closed_end - timedelta(days=6)

auto_curr_wk_lbl = f"▪️ {last_closed_start.isocalendar()[1]}주 ({_format_week_span(last_closed_start, last_closed_end)})"
auto_prev_wk_lbl = f"▪️ {prev_closed_start.isocalendar()[1]}주 ({_format_week_span(prev_closed_start, prev_closed_end)})"

all_dts = df_pc['dt'].dropna()
p_m_lbls = sorted(
    [f"📊 [월마감] {y%100}년 {m}월" for y, m in set((d.year, d.month) for d in all_dts if d <= datetime.now().date())],
    key=lambda s: tuple(map(int, re.findall(r'\d+', s)[:2])),
    reverse=True
)

p_curr_opts = ref_mtd_opts + p_m_lbls + list(reversed(p_wk_labels)) + [CUSTOM_RANGE_OPT]
p_prev_opts = ["전월동일누적분", "전전월동일누적분", "전년동일누적분"] + p_m_lbls + list(reversed(p_wk_labels)) + [CUSTOM_RANGE_OPT]

default_curr_wk = auto_curr_wk_lbl if auto_curr_wk_lbl in p_curr_opts else (p_wk_labels[-2] if len(p_wk_labels) >= 2 else p_curr_opts[0])
default_prev_wk = auto_prev_wk_lbl if auto_prev_wk_lbl in p_prev_opts else (p_wk_labels[-3] if len(p_wk_labels) >= 3 else p_prev_opts[0])

for pk, pv_i in {
    'p_biz_scope': '영업3부 전체',
    'p_dealer_region': '전체 권역',
    'p_store_sel': '전체 매장명',
    'p_emp_sel': '전체 영업사원명',
    'p_curr': default_curr_wk,
    'p_prev': default_prev_wk,
    'p_curr_start_dt': last_closed_start,
    'p_curr_end_dt': last_closed_end,
    'p_prev_start_dt': prev_closed_start,
    'p_prev_end_dt': prev_closed_end,
    'p_custom_prev_dt': def_c_prev,
    'p_custom_curr_dt': min(max(ref_dt, p_min_d), p_max_d),
    'p_drill_c1': '🏠 전체 품목',
    'p_drill_c2': '전체',
    'p_drill_c3': '전체'
}.items():
    if pk not in st.session_state:
        st.session_state[pk] = pv_i

if st.session_state.get('p_drill_c1') in ['🏠 전체 8대 품목', '🏠 전체 9대 품목']:
    st.session_state['p_drill_c1'] = '🏠 전체 품목'
elif st.session_state.get('p_drill_c1') == '드레스룸':
    st.session_state['p_drill_c1'] = '수납'

if str(st.session_state.get('p_curr', '')).endswith("당월누적") and st.session_state.get('p_curr') != ref_curr_mtd:
    st.session_state['p_curr'] = ref_curr_mtd
elif st.session_state['p_curr'] not in p_curr_opts:
    st.session_state['p_curr'] = default_curr_wk
if st.session_state['p_prev'] not in p_prev_opts:
    st.session_state['p_prev'] = default_prev_wk


def _on_p_curr_change():
    cur_v = st.session_state['p_curr']
    m_mtd_p = re.match(r'^\[(\d{1,2})/(\d{1,2})일\]당월누적$', str(cur_v))
    if m_mtd_p:
        mm, dd = int(m_mtd_p.group(1)), int(m_mtd_p.group(2))
        base_y = st.session_state.get('p_ref_date', today_actual).year
        last_d = calendar.monthrange(base_y, mm)[1]
        cand_d = datetime(base_y, mm, min(dd, last_d)).date()
        st.session_state['p_ref_date'] = cand_d
        st.session_state['p_custom_curr_dt'] = min(max(cand_d, p_min_d), p_max_d)
        if "전월동일누적분" in p_prev_opts:
            st.session_state['p_prev'] = "전월동일누적분"
    elif "[월마감]" in str(cur_v) and cur_v in p_m_lbls:
        idx_m = p_m_lbls.index(cur_v)
        if idx_m + 1 < len(p_m_lbls) and p_m_lbls[idx_m + 1] in p_prev_opts:
            st.session_state['p_prev'] = p_m_lbls[idx_m + 1]
    elif cur_v in p_wk_labels:
        idx_w = p_wk_labels.index(cur_v)
        if idx_w - 1 >= 0 and p_wk_labels[idx_w - 1] in p_prev_opts:
            st.session_state['p_prev'] = p_wk_labels[idx_w - 1]


def _set_biz_scope(scope_val):
    st.session_state['p_biz_scope'] = scope_val
    st.session_state['p_dealer_region'] = '전체 권역'
    st.session_state['p_store_sel'] = '전체 매장명'
    st.session_state['p_emp_sel'] = '전체 영업사원명'


def _reset_search_conditions():
    st.session_state['p_biz_scope'] = '영업3부 전체'
    st.session_state['p_dealer_region'] = '전체 권역'
    st.session_state['p_store_sel'] = '전체 매장명'
    st.session_state['p_emp_sel'] = '전체 영업사원명'
    st.session_state['p_drill_c1'] = '🏠 전체 품목'
    st.session_state['p_drill_c2'] = '전체'
    st.session_state['p_drill_c3'] = '전체'


def _on_dealer_region_change():
    st.session_state['p_store_sel'] = '전체 매장명'
    st.session_state['p_emp_sel'] = '전체 영업사원명'


def _on_store_change():
    st.session_state['p_emp_sel'] = '전체 영업사원명'


st.markdown("<div class='filter-card'>", unsafe_allow_html=True)
b_cols = st.columns([2.0, 2.0, 2.0, 2.0, 4.0])
with b_cols[0]:
    st.button(
        "✓ 영업3부 전체" if st.session_state['p_biz_scope'] == '영업3부 전체' else "영업3부 전체",
        key="btn_scope_all",
        type="primary" if st.session_state['p_biz_scope'] == '영업3부 전체' else "secondary",
        on_click=_set_biz_scope,
        args=('영업3부 전체',),
        use_container_width=True
    )
with b_cols[1]:
    st.button(
        "✓ 직매장" if st.session_state['p_biz_scope'] == '직매장' else "직매장",
        key="btn_scope_direct",
        type="primary" if st.session_state['p_biz_scope'] == '직매장' else "secondary",
        on_click=_set_biz_scope,
        args=('직매장',),
        use_container_width=True
    )
with b_cols[2]:
    st.button(
        "✓ 대리점" if st.session_state['p_biz_scope'] == '대리점' else "대리점",
        key="btn_scope_dealer",
        type="primary" if st.session_state['p_biz_scope'] == '대리점' else "secondary",
        on_click=_set_biz_scope,
        args=('대리점',),
        use_container_width=True
    )
with b_cols[3]:
    st.button(
        "검색 조건 초기화",
        key="btn_reset_search",
        type="secondary",
        on_click=_reset_search_conditions,
        use_container_width=True
    )

cur_scope = st.session_state['p_biz_scope']

if cur_scope == '대리점':
    dealer_df_all = df_pc[df_pc['biz_type'] == '대리점'].copy()
    reg_order = ['전체 권역', '수도권', '영남대구', '충청호남']
    if st.session_state['p_dealer_region'] not in reg_order:
        st.session_state['p_dealer_region'] = '전체 권역'

    cur_reg = st.session_state['p_dealer_region']
    scope_df_for_opts = dealer_df_all[dealer_df_all['region_s'] == cur_reg] if cur_reg != '전체 권역' else dealer_df_all

    store_opts_list = sorted(list(set(scope_df_for_opts['store_name'].dropna().tolist())))
    if cur_reg in ['전체 권역', '충청호남'] and '세종' not in store_opts_list and (df_pc['store_name'] == '세종').any():
        store_opts_list.insert(0, '세종')
    store_select_opts = ['전체 매장명'] + store_opts_list
    if st.session_state['p_store_sel'] not in store_select_opts:
        st.session_state['p_store_sel'] = '전체 매장명'

    emp_df_for_opts = scope_df_for_opts[scope_df_for_opts['store_name'] == st.session_state['p_store_sel']] if st.session_state['p_store_sel'] != '전체 매장명' else scope_df_for_opts
    emp_name_opts = sorted(list(set(emp_df_for_opts['emp_name'].dropna().tolist())))
    emp_select_opts = ['전체 영업사원명'] + [n for n in emp_name_opts if n and n not in EXCLUDED_HCS]
    if st.session_state['p_emp_sel'] not in emp_select_opts:
        st.session_state['p_emp_sel'] = '전체 영업사원명'

    sel_r, sel_c1, sel_c2 = st.columns([3.2, 4.4, 4.4])
    with sel_r:
        st.markdown("<div style='font-size:13.5px;font-weight:900;color:#0f172a;margin:6px 0 3px 0;'>🗺️ 권역</div>", unsafe_allow_html=True)
        st.selectbox("권역", reg_order, key="p_dealer_region", on_change=_on_dealer_region_change, label_visibility="collapsed")
    with sel_c1:
        st.markdown("<div style='font-size:13.5px;font-weight:900;color:#0f172a;margin:6px 0 3px 0;'>🏬 대리점명</div>", unsafe_allow_html=True)
        st.selectbox("매장명", store_select_opts, key="p_store_sel", on_change=_on_store_change, label_visibility="collapsed")
    with sel_c2:
        st.markdown("<div style='font-size:13.5px;font-weight:900;color:#0f172a;margin:6px 0 3px 0;'>👤 영업사원명</div>", unsafe_allow_html=True)
        st.selectbox("영업사원명", emp_select_opts, key="p_emp_sel", label_visibility="collapsed")

elif cur_scope == '직매장':
    st.session_state['p_dealer_region'] = '전체 권역'
    scope_df_for_opts = df_pc[df_pc['biz_type'] == '직매장'].copy()
    store_opts_list = sorted([
        s for s in set(scope_df_for_opts['store_name'].dropna().tolist())
        if clean_str(s) not in [clean_str(x) for x in EXCLUDED_DIRECT_STORES] and '위탁판매대리점_경인대표' not in str(s)
    ])
    store_select_opts = ['전체 매장명'] + store_opts_list
    if st.session_state['p_store_sel'] not in store_select_opts:
        st.session_state['p_store_sel'] = '전체 매장명'

    emp_df_for_opts = scope_df_for_opts[scope_df_for_opts['store_name'] == st.session_state['p_store_sel']] if st.session_state['p_store_sel'] != '전체 매장명' else scope_df_for_opts
    emp_name_opts = sorted(list(set(emp_df_for_opts['emp_name'].dropna().tolist())))
    emp_select_opts = ['전체 영업사원명'] + [n for n in emp_name_opts if n and n not in EXCLUDED_HCS]
    if st.session_state['p_emp_sel'] not in emp_select_opts:
        st.session_state['p_emp_sel'] = '전체 영업사원명'

    sel_c1, sel_c2 = st.columns([6.0, 6.0])
    with sel_c1:
        st.markdown("<div style='font-size:13.5px;font-weight:900;color:#0f172a;margin:6px 0 3px 0;'>🏬 매장명</div>", unsafe_allow_html=True)
        st.selectbox("매장명", store_select_opts, key="p_store_sel", on_change=_on_store_change, label_visibility="collapsed")
    with sel_c2:
        st.markdown("<div style='font-size:13.5px;font-weight:900;color:#0f172a;margin:6px 0 3px 0;'>👤 영업사원명</div>", unsafe_allow_html=True)
        st.selectbox("영업사원명", emp_select_opts, key="p_emp_sel", label_visibility="collapsed")
else:
    st.session_state['p_dealer_region'] = '전체 권역'
    st.session_state['p_store_sel'] = '전체 매장명'
    st.session_state['p_emp_sel'] = '전체 영업사원명'

cur_reg = st.session_state['p_dealer_region']
cur_store = st.session_state['p_store_sel']
cur_emp = st.session_state['p_emp_sel']

if cur_scope == '영업3부 전체':
    target_title = "영업3부 전체"
elif cur_scope == '대리점':
    reg_prefix = f"대리점 · {cur_reg}" if cur_reg != '전체 권역' else "대리점"
    if cur_store == '전체 매장명':
        target_title = reg_prefix
    elif cur_emp == '전체 영업사원명':
        target_title = f"{reg_prefix} · {cur_store}"
    else:
        target_title = f"{reg_prefix} · {cur_store} · {cur_emp}"
else:
    if cur_store == '전체 매장명':
        target_title = cur_scope
    elif cur_emp == '전체 영업사원명':
        target_title = f"{cur_scope} · {cur_store}"
    else:
        target_title = f"{cur_scope} · {cur_store} · {cur_emp}"

cols_q = st.columns([1.6, 5.2, 5.2])
with cols_q[0]:
    st.markdown("<div style='padding-top:26px;font-weight:900;font-size:14.5px;color:#0f172a;'>📅 기간 비교</div>", unsafe_allow_html=True)
with cols_q[1]:
    st.markdown("<div style='color:#475569;font-size:13px;font-weight:900;margin-bottom:4px;'>⬅️ 비교 기준</div>", unsafe_allow_html=True)
    p_sp = st.selectbox("비교", p_prev_opts, index=p_prev_opts.index(st.session_state['p_prev']), key="p_prev", label_visibility="collapsed")
    if p_sp == CUSTOM_RANGE_OPT:
        dr_p1, dr_p2 = st.columns(2)
        with dr_p1:
            st.markdown("<div style='font-size:11.5px;font-weight:800;color:#334155;margin-top:4px;'>비교 시작일</div>", unsafe_allow_html=True)
            p_sd_in = st.date_input("비교 시작일", value=st.session_state['p_prev_start_dt'], min_value=p_min_d, max_value=p_max_d, key="p_prev_start_dt", label_visibility="collapsed")
        with dr_p2:
            st.markdown("<div style='font-size:11.5px;font-weight:800;color:#334155;margin-top:4px;'>비교 마감일</div>", unsafe_allow_html=True)
            p_ed_in = st.date_input("비교 마감일", value=st.session_state['p_prev_end_dt'], min_value=p_min_d, max_value=p_max_d, key="p_prev_end_dt", label_visibility="collapsed")
    else:
        p_sd_in, p_ed_in = st.session_state['p_prev_start_dt'], st.session_state['p_prev_end_dt']

with cols_q[2]:
    st.markdown("<div style='color:#991b1b;font-size:13px;font-weight:900;margin-bottom:4px;'>➡️ 조회 기준</div>", unsafe_allow_html=True)
    p_sc = st.selectbox("조회", p_curr_opts, index=p_curr_opts.index(st.session_state['p_curr']), key="p_curr", on_change=_on_p_curr_change, label_visibility="collapsed")
    if p_sc == CUSTOM_RANGE_OPT:
        dr_c1, dr_c2 = st.columns(2)
        with dr_c1:
            st.markdown("<div style='font-size:11.5px;font-weight:800;color:#991b1b;margin-top:4px;'>조회 시작일</div>", unsafe_allow_html=True)
            c_sd_in = st.date_input("조회 시작일", value=st.session_state['p_curr_start_dt'], min_value=p_min_d, max_value=p_max_d, key="p_curr_start_dt", label_visibility="collapsed")
        with dr_c2:
            st.markdown("<div style='font-size:11.5px;font-weight:800;color:#991b1b;margin-top:4px;'>조회 마감일</div>", unsafe_allow_html=True)
            c_ed_in = st.date_input("조회 마감일", value=st.session_state['p_curr_end_dt'], min_value=p_min_d, max_value=p_max_d, key="p_curr_end_dt", label_visibility="collapsed")
    else:
        c_sd_in, c_ed_in = st.session_state['p_curr_start_dt'], st.session_state['p_curr_end_dt']

st.markdown("</div>", unsafe_allow_html=True)


def _rng_custom(lbl, s_dt, e_dt):
    if lbl == CUSTOM_RANGE_OPT:
        return (min(s_dt, e_dt), max(s_dt, e_dt))
    if lbl == ref_curr_mtd:
        return ref_dt.replace(day=1), ref_dt
    if lbl == "전월동일누적분":
        d = get_prev_month_date(ref_dt, 1)
        return d.replace(day=1), d
    if lbl == "전전월동일누적분":
        d = get_prev_month_date(ref_dt, 2)
        return d.replace(day=1), d
    if lbl == "전년동일누적분":
        try:
            d = datetime(ref_dt.year - 1, ref_dt.month, ref_dt.day).date()
        except Exception:
            d = datetime(ref_dt.year - 1, ref_dt.month, ref_dt.day - 1).date()
        return d.replace(day=1), d
    if lbl in p_wk_labels:
        i = p_wk_labels.index(lbl)
        return p_wk_ranges[i][0], p_wk_ranges[i][1]
    nums = re.findall(r'\d+', str(lbl))
    if len(nums) >= 2:
        yy, mm = 2000 + int(nums[0]), int(nums[1])
        return datetime(yy, mm, 1).date(), datetime(yy, mm, calendar.monthrange(yy, mm)[1]).date()
    return ref_dt.replace(day=1), ref_dt


ps_d, pe_d = _rng_custom(p_sp, p_sd_in, p_ed_in)
cs_d, ce_d = _rng_custom(p_sc, c_sd_in, c_ed_in)

p_disp = f"{ps_d.strftime('%m.%d')}~{pe_d.strftime('%m.%d')}" if p_sp == CUSTOM_RANGE_OPT else str(p_sp).replace("▪️", "").strip()
c_disp = f"{cs_d.strftime('%m.%d')}~{ce_d.strftime('%m.%d')}" if p_sc == CUSTOM_RANGE_OPT else str(p_sc).replace("▪️", "").strip()
is_wk_view = ("▪️" in str(p_sc)) or ("▪️" in str(p_sp))


def _build_prev_short(curr_lbl, prev_lbl):
    c_txt = str(curr_lbl)
    p_txt = str(prev_lbl).replace("▪️", "").strip()
    if prev_lbl == CUSTOM_RANGE_OPT:
        return p_disp
    if "▪️" in c_txt:
        w_part = p_txt.split("(")[0].strip()
        d_part = p_txt.split("(")[1].replace(")", "").strip() if "(" in p_txt else ""
        return f"{w_part} ({d_part})" if d_part else w_part
    if "[월마감]" in c_txt:
        m_part = p_txt.replace("📊 [월마감]", "").strip()
        return f"전월 마감({m_part})" if m_part else "전월 마감"
    if p_txt == "전월동일누적분":
        return "전월동일"
    if p_txt == "전전월동일누적분":
        return "전전월동일"
    if p_txt == "전년동일누적분":
        return "전년동일"
    return p_txt.replace("📊 [월마감]", "").strip()


def _get_dynamic_compare_prefix():
    if "▪️" in str(p_sc) or "▪️" in str(p_sp):
        return "전주"
    return "전월"


prev_short_lbl = _build_prev_short(c_disp, p_disp)
dyn_cmp_lbl = _get_dynamic_compare_prefix()
prev_card_prefix = f"주간비교({prev_short_lbl})" if is_wk_view else prev_short_lbl
bi_prefix = f"{dyn_cmp_lbl} 比"


def _flt(src, sd, ed, apply_region=True):
    if src is None or src.empty:
        return _empty_prod_df()
    sub = src[(src['dt'] >= sd) & (src['dt'] <= ed)]
    if cur_scope == '영업3부 전체':
        return sub
    sub = sub[sub['biz_type'] == cur_scope]
    if cur_scope == '대리점' and apply_region and cur_reg != '전체 권역':
        sub = sub[sub['region_s'] == cur_reg]
    if cur_store != '전체 매장명':
        sub = sub[sub['store_name'] == cur_store]
    if cur_emp != '전체 영업사원명':
        sub = sub[sub['emp_name'] == cur_emp]
    return sub


f_prev = _flt(df_pc, ps_d, pe_d, apply_region=True)
f_curr = _flt(df_pc, cs_d, ce_d, apply_region=True)

st.markdown(
    "<div class='section-card' style='background:#f8fafc;border:1.5px solid #cbd5e1;padding:12px 16px;'>"
    "<div style='display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:8px;'>"
    "<span style='font-size:16px;font-weight:900;color:#0f172a;'>🛋️ 8대 품목</span>"
    f"<span style='color:#1e3a8a;font-size:13.5px;font-weight:900;'>/ 조회: {c_disp}</span>"
    f"<span style='color:#065f46;font-size:13.5px;font-weight:900;'>/ 비교: {prev_short_lbl}</span></div>",
    unsafe_allow_html=True
)


def _select_cat1(c1_val):
    st.session_state['p_drill_c1'] = c1_val
    st.session_state['p_drill_c3'] = '전체'


top_row_buttons = [
    ('🏠 전체 품목', '🏠 전체 품목'),
    ('수납', '수납'),
    ('붙박이장', '붙박이장'),
    ('침실침대', '침실침대'),
    ('매트리스', '매트리스'),
]
bot_row_buttons = [
    ('소파', '소파'),
    ('주방(식탁·의자)', '주방(식탁·의자)'),
    ('학생방', '학생방'),
    ('서재', '서재'),
    ('기타', '기타'),
]

c1_top_cols = st.columns(5)
for idx_t, (btn_lbl, target_c1) in enumerate(top_row_buttons):
    with c1_top_cols[idx_t]:
        is_act_b = (st.session_state['p_drill_c1'] == target_c1)
        st.markdown(f"<div class='{'cat1-strip-active' if is_act_b else 'cat1-strip'}'></div>", unsafe_allow_html=True)
        st.button(
            f"✓ {btn_lbl}" if is_act_b else btn_lbl,
            key=f"p_c1_top_{idx_t}",
            type="primary" if is_act_b else "secondary",
            on_click=_select_cat1,
            args=(target_c1,),
            use_container_width=True
        )

c1_bot_cols = st.columns(5)
for idx_b, (btn_lbl, target_c1) in enumerate(bot_row_buttons):
    with c1_bot_cols[idx_b]:
        is_act_b = (st.session_state['p_drill_c1'] == target_c1)
        st.markdown(f"<div class='{'cat1-strip-active' if is_act_b else 'cat1-strip'}'></div>", unsafe_allow_html=True)
        st.button(
            f"✓ {btn_lbl}" if is_act_b else btn_lbl,
            key=f"p_c1_bot_{idx_b}",
            type="primary" if is_act_b else "secondary",
            on_click=_select_cat1,
            args=(target_c1,),
            use_container_width=True
        )

dc1 = st.session_state['p_drill_c1']


def _get_cat1_slice(df_src, c1_mode):
    if df_src is None or df_src.empty:
        return _empty_prod_df()
    if c1_mode == '붙박이장':
        return df_src[(df_src['cat1'] == '수납') & (df_src['storage_grp'] == '붙박이장')].copy()
    if c1_mode == '학생방':
        return df_src[df_src['room_raw'].astype(str).str.strip() == '자녀방'].copy()
    return df_src[df_src['cat1'] == c1_mode].copy()


if dc1 != '🏠 전체 품목':
    c_sub_all = _get_cat1_slice(f_curr, dc1)
    p_sub_all = _get_cat1_slice(f_prev, dc1)
    u1 = pd.concat([c_sub_all, p_sub_all], ignore_index=True)

    if dc1 == '수납':
        c2_l = ['붙박이장', '옷장', '빌트인', '드레스룸']
    elif dc1 in ['매트리스', '침실침대']:
        c2_l = ['Q↑', 'SS']
    elif dc1 == '소파':
        c2_l = ['일반소파', '리클라이너']
    elif dc1 == '학생방':
        c2_l = ['책상', '의자', '침대', '기타']
    elif dc1 == '서재':
        c2_l = ['책상', '의자', '서재침대', '기타']
    else:
        c2_l = [k for k in u1.groupby('cat2')['val_k'].sum().sort_values(ascending=False).index.tolist() if str(k).strip()]

    c2_o = ['전체'] + c2_l
    if st.session_state.get('p_drill_c2', '전체') not in c2_o:
        st.session_state['p_drill_c2'] = '전체'

    n1, n2, n3 = st.columns([5.2, 3.2, 1.6])
    with n1:
        sub_l1, sub_s1 = st.columns([1.4, 4.6])
        with sub_l1:
            st.markdown("<div class='sub-pick-lbl'>세부상품</div>", unsafe_allow_html=True)
        with sub_s1:
            dc2 = st.selectbox("2단계 하위카테고리", c2_o, key="p_drill_c2", on_change=lambda: st.session_state.update({'p_drill_c3': '전체'}), label_visibility="collapsed")
    with n2:
        if dc2 != '전체' and dc1 in ['매트리스', '침실침대']:
            u2 = u1[u1['cat2'] == dc2] if not u1.empty else pd.DataFrame()
            c3_base = ['포시즌 5', '포시즌 6', '포시즌 7', '그외 매트리스'] if dc1 == '매트리스' else []
            c3_dyn = [k for k in u2.groupby('cat3')['val_k'].sum().sort_values(ascending=False).index.tolist() if str(k).strip()] if not u2.empty else []
            c3_o = ['전체'] + [x for x in c3_base if x in c3_dyn or dc1 == '매트리스'] + [x for x in c3_dyn if x not in c3_base]
            if st.session_state.get('p_drill_c3', '전체') not in c3_o:
                st.session_state['p_drill_c3'] = '전체'
            dc3 = st.selectbox("3단계 세부라인", c3_o, key="p_drill_c3", label_visibility="collapsed")
        elif dc2 != '전체' and dc1 == '소파':
            u2 = u1[u1['cat2'] == dc2] if not u1.empty else pd.DataFrame()
            c3_o = ['전체'] + ([k for k in u2.groupby('cat3')['val_k'].sum().sort_values(ascending=False).index.tolist() if str(k).strip()] if not u2.empty else [])
            if st.session_state.get('p_drill_c3', '전체') not in c3_o:
                st.session_state['p_drill_c3'] = '전체'
            dc3 = st.selectbox("3단계(제품선택)", c3_o, key="p_drill_c3", label_visibility="collapsed")
        else:
            st.session_state['p_drill_c3'] = '전체'
            dc3 = '전체'
    with n3:
        b1, b2 = st.columns(2)
        with b1:
            st.button("↩️ 상위", on_click=lambda: st.session_state.update({'p_drill_c3': '전체'} if st.session_state['p_drill_c3'] != '전체' else ({'p_drill_c2': '전체'} if st.session_state['p_drill_c2'] != '전체' else {'p_drill_c1': '🏠 전체 품목'})), use_container_width=True)
        with b2:
            st.button("🏠 전체", on_click=lambda: st.session_state.update({'p_drill_c1': '🏠 전체 품목', 'p_drill_c2': '전체', 'p_drill_c3': '전체'}), use_container_width=True, type="primary")

    path_txt = f"전체 품목 > {dc1}" + (f" > {dc2}" if dc2 != '전체' else "") + (f" > {dc3}" if dc3 != '전체' else "")
    st.markdown(f"<div style='font-size:13px;font-weight:900;color:#334155;margin:4px 0 2px 2px;'>📂 {path_txt}</div>", unsafe_allow_html=True)
else:
    st.session_state['p_drill_c2'] = '전체'
    st.session_state['p_drill_c3'] = '전체'
    dc2, dc3 = '전체', '전체'

st.markdown("</div>", unsafe_allow_html=True)


def _slc_prod(df_x):
    if df_x is None or df_x.empty:
        return _empty_prod_df(), 0.0
    if dc1 == '🏠 전체 품목':
        out = df_x.copy()
        out['grp_key'] = out['cat1']
        return out, float(df_x['val_k'].sum())

    d1 = _get_cat1_slice(df_x, dc1)
    den = float(d1['val_k'].sum())

    if dc1 == '수납':
        if dc2 == '전체':
            d1['grp_key'] = d1['storage_grp']
            return d1, den
        d2 = d1[d1['storage_grp'] == dc2].copy()
        d2['grp_key'] = d2['cat2']
        return d2, den

    if dc2 == '전체':
        d1['grp_key'] = d1['cat2']
        return d1, den
    d2 = d1[d1['cat2'] == dc2].copy()
    if dc3 != '전체' and dc1 in ['매트리스', '침실침대', '소파']:
        d3 = d2[d2['cat3'] == dc3].copy()
        d3['grp_key'] = d3['cat4']
        return d3, den
    d2['grp_key'] = d2['cat3']
    return d2, den


sp_df, den_p = _slc_prod(f_prev)
sc_df, den_c = _slc_prod(f_curr)


def _ag_prod(df_g):
    if df_g is None or df_g.empty:
        return pd.DataFrame(columns=['q', 'st', 'v', 'amt_only'])
    return df_g.groupby('grp_key').agg(
        q=('qty_cnt', 'sum'),
        st=('order_key', 'nunique'),
        v=('val_k', 'sum'),
        amt_only=('is_amt_only', 'all')
    )


ap, ac = _ag_prod(sp_df), _ag_prod(sc_df)


def _amt_compare_badge(cur_v, prev_v):
    d = cur_v - prev_v
    if abs(d) < 0.05:
        return f"{dyn_cmp_lbl} -", "#475569"
    pct_s = f" ({d/abs(prev_v)*100:+.0f}%)" if abs(prev_v) > 0 else ""
    if d > 0:
        return f"{dyn_cmp_lbl} +{d:,.0f}{pct_s} ▲", "#dc2626"
    return f"{dyn_cmp_lbl} {d:,.0f}{pct_s} ▼", "#1d4ed8"


def _cmp_str(a, b):
    d = a - b
    if abs(d) < 0.05:
        return "比 -", "#475569"
    pct_s = f" ({d/abs(b)*100:+.0f}%)" if b > 0 else ""
    if d > 0:
        return f"比 +{d:,.0f}{pct_s} ▲", "#dc2626"
    return f"比 {d:,.0f}{pct_s} ▼", "#2563eb"


def _calc_child_room_site_avg_man(df_sub):
    if df_sub is None or df_sub.empty:
        return 0.0
    jr_only = df_sub[df_sub['room_raw'].astype(str).str.strip() == '자녀방'].copy()
    if jr_only.empty:
        return 0.0
    desk_sites = set(jr_only.loc[jr_only['is_child_room_no_aux_desk'].astype(bool), 'site_no'].dropna().astype(str).str.strip()) - {'', 'nan', 'None'}
    if not desk_sites:
        return 0.0
    site_totals_k = jr_only[jr_only['site_no'].astype(str).str.strip().isin(desk_sites)].groupby('site_no')['val_k'].sum()
    if site_totals_k.empty:
        return 0.0
    return float(site_totals_k.mean()) / 10.0


extra_summary_rows = []
if dc1 == '🏠 전체 품목':
    keys_show = PROD_CAT1_8
elif dc1 == '수납' and dc2 == '전체':
    order_st = ['붙박이장', '옷장', '빌트인', '드레스룸']
    all_k = set(ac.index) | set(ap.index)
    keys_show = [x for x in order_st if x in all_k] + [x for x in all_k if x not in order_st]
elif dc1 == '학생방' and dc2 == '전체':
    order_kd = ['책상', '의자', '침대', '기타']
    all_k = set(ac.index) | set(ap.index)
    keys_show = [x for x in order_kd if x in all_k] + [x for x in all_k if x not in order_kd]
elif dc1 in ['매트리스', '침실침대'] and dc2 == '전체':
    all_k = set(ac.index) | set(ap.index)
    keys_show = [x for x in ['Q↑', 'SS'] if x in all_k] + [x for x in all_k if x not in ['Q↑', 'SS']]
elif dc1 == '매트리스' and dc2 != '전체' and dc3 == '전체':
    all_k = set(ac.index) | set(ap.index)
    fs_ord = ['포시즌 5', '포시즌 6', '포시즌 7']
    keys_show = [x for x in fs_ord if x in all_k] + ([x for x in all_k if x not in fs_ord and x != '그외 매트리스']) + (['그외 매트리스'] if '그외 매트리스' in all_k else [])

    def _sum_fs(sl_d, is_fs_target):
        if sl_d is None or sl_d.empty or 'is_fourseason' not in sl_d.columns:
            return 0.0, 0.0
        sub_f = sl_d[sl_d['is_fourseason'].astype(bool) == is_fs_target]
        return float(sub_f['qty_cnt'].sum()), float(sub_f['val_k'].sum())

    fs_pq, fs_pv = _sum_fs(f_prev[f_prev['cat1'] == '매트리스'] if not f_prev.empty else _empty_prod_df(), True)
    fs_cq, fs_cv = _sum_fs(f_curr[f_curr['cat1'] == '매트리스'] if not f_curr.empty else _empty_prod_df(), True)
    ot_pq, ot_pv = _sum_fs(f_prev[f_prev['cat1'] == '매트리스'] if not f_prev.empty else _empty_prod_df(), False)
    ot_cq, ot_cv = _sum_fs(f_curr[f_curr['cat1'] == '매트리스'] if not f_curr.empty else _empty_prod_df(), False)

    for lbl_s, pq_s, pv_s, cq_s, cv_s in [
        ("포시즌 합계", fs_pq, fs_pv, fs_cq, fs_cv),
        ("그외 매트 합계", ot_pq, ot_pv, ot_cq, ot_cv)
    ]:
        cu_s = (cv_s / (cq_s * 10.0)) if cq_s > 0 else 0.0
        csh_s = (cv_s / den_c * 100.0) if den_c > 0 else 0.0
        psh_s = (pv_s / den_p * 100.0) if den_p > 0 else 0.0
        dtg_s, _ = _cmp_str(cv_s, pv_s)
        extra_summary_rows.append({
            'item': lbl_s, 'amt_only': False,
            'pq': pq_s, 'pv': pv_s, 'psh': psh_s,
            'cq': cq_s, 'cv': cv_s, 'csh': csh_s, 'cu': cu_s,
            'diff_v': cv_s - pv_s, 'diff_tag': dtg_s, 'is_sum_row': True
        })
else:
    keys_show = sorted(list(set(ac.index) | set(ap.index)), key=lambda k: (ac.loc[k, 'v'] if k in ac.index else 0.0), reverse=True)

sh_lbl = "전체 대비" if dc1 == '🏠 전체 품목' else f"{dc1} 대비"

rows_p = []
for k in keys_show:
    pq, pv_v = (float(ap.loc[k, 'q']), float(ap.loc[k, 'v'])) if k in ap.index else (0.0, 0.0)
    cq, cst, cv_v = (float(ac.loc[k, 'q']), int(ac.loc[k, 'st']), float(ac.loc[k, 'v'])) if k in ac.index else (0.0, 0, 0.0)
    ao_flag = bool(ac.loc[k, 'amt_only']) if k in ac.index else (bool(ap.loc[k, 'amt_only']) if k in ap.index else False)

    cu = (cv_v / (cq * 10.0)) if cq > 0 else ((cv_v / (cst * 10.0)) if cst > 0 else 0.0)
    p_sh = (pv_v / den_p * 100.0) if den_p > 0 else 0.0
    c_sh = (cv_v / den_c * 100.0) if den_c > 0 else 0.0
    diff_tag, _ = _cmp_str(cv_v, pv_v)

    rows_p.append({
        'item': k, 'amt_only': ao_flag,
        'pq': pq, 'pv': pv_v, 'psh': p_sh,
        'cq': cq, 'cv': cv_v, 'csh': c_sh, 'cu': cu,
        'diff_v': cv_v - pv_v, 'diff_tag': diff_tag, 'is_sum_row': False
    })
rows_p.extend(extra_summary_rows)
dp_tbl = pd.DataFrame(rows_p)

scope_curr = f_curr if dc1 == '🏠 전체 품목' else _get_cat1_slice(f_curr, dc1)
scope_prev = f_prev if dc1 == '🏠 전체 품목' else _get_cat1_slice(f_prev, dc1)

if dc1 == '학생방':
    cur_view_q = float(scope_curr['qty_cnt'].sum()) if not scope_curr.empty else 0.0
    cur_view_v = float(scope_curr['val_k'].sum()) if not scope_curr.empty else 0.0
    prev_view_q = float(scope_prev['qty_cnt'].sum()) if not scope_prev.empty else 0.0
    prev_view_v = float(scope_prev['val_k'].sum()) if not scope_prev.empty else 0.0
    cur_view_u = _calc_child_room_site_avg_man(f_curr)
    prev_view_u = _calc_child_room_site_avg_man(f_prev)
else:
    cur_view_q = float(dp_tbl[~dp_tbl['is_sum_row']]['cq'].sum()) if not dp_tbl.empty else 0.0
    cur_view_v = float(dp_tbl[~dp_tbl['is_sum_row']]['cv'].sum()) if not dp_tbl.empty else 0.0
    prev_view_q = float(dp_tbl[~dp_tbl['is_sum_row']]['pq'].sum()) if not dp_tbl.empty else 0.0
    prev_view_v = float(dp_tbl[~dp_tbl['is_sum_row']]['pv'].sum()) if not dp_tbl.empty else 0.0
    cur_view_u = (cur_view_v / (cur_view_q * 10.0)) if cur_view_q > 0 else 0.0
    prev_view_u = (prev_view_v / (prev_view_q * 10.0)) if prev_view_q > 0 else 0.0

on_v, on_q = 0.0, 0.0
if not scope_curr.empty and 'is_on_biz' in scope_curr.columns:
    for _, r_on in scope_curr[scope_curr['is_on_biz'].astype(bool)].iterrows():
        on_v += float(r_on['val_k'])
        on_q += float(r_on['raw_sq'])
on_pct = (on_v / cur_view_v * 100.0) if cur_view_v > 0 else 0.0

on_pv, on_pq = 0.0, 0.0
if not scope_prev.empty and 'is_on_biz' in scope_prev.columns:
    for _, r_op in scope_prev[scope_prev['is_on_biz'].astype(bool)].iterrows():
        on_pv += float(r_op['val_k'])
        on_pq += float(r_op['raw_sq'])
on_ppct = (on_pv / prev_view_v * 100.0) if prev_view_v > 0 else 0.0

if dc1 == '🏠 전체 품목':
    base_view_loc = f"{target_title} · 전체"
elif dc1 == '학생방':
    base_view_loc = f"{target_title} · 자녀방 전체 계약액" + (f" > {dc2}" if dc2 != '전체' else "") + (f" > {dc3}" if dc3 != '전체' else "")
else:
    base_view_loc = f"{target_title} · {dc1}" + (f" > {dc2}" if dc2 != '전체' else "") + (f" > {dc3}" if dc3 != '전체' else "")

view_loc = base_view_loc
prev_main_lbl = f"{prev_card_prefix} · 자녀방 전체 계약액" if dc1 == '학생방' else prev_card_prefix

tot_diff_lbl, tot_diff_c = _amt_compare_badge(cur_view_v, prev_view_v)
on_diff_lbl, on_diff_c = _amt_compare_badge(on_v, on_pv)

box_left, box_right = st.columns([6.0, 6.0])
with box_left:
    st.markdown(
        f"<div class='summary-box-curr'>"
        f"<div class='sum-main-line'><span>📦 {view_loc}:</span> "
        f"<span style='color:#fde047;font-size:18px;'>{cur_view_v:,.0f}</span> "
        f"<span style='color:#93c5fd;font-size:14px;'>({cur_view_q:,.0f}개 · 객단가 {cur_view_u:,.0f}만)</span></div>"
        f"<div class='sum-sub-line' style='color:#7dd3fc;'>"
        f"<span>└ ON 계약: <b>{on_v:,.0f}</b> (비중 {on_pct:.1f}% · {on_q:,.0f}개)</span>"
        f"</div></div>",
        unsafe_allow_html=True
    )
with box_right:
    st.markdown(
        f"<div class='summary-box-prev'>"
        f"<div class='sum-main-line' style='color:#0f172a;'>"
        f"<span>⬅️ {prev_main_lbl} <b>{prev_view_v:,.0f}</b> ({prev_view_q:,.0f}개 · 객단가 {prev_view_u:,.0f}만)</span> "
        f"<span style='color:{tot_diff_c};font-weight:900;font-size:14px;white-space:nowrap;'>{tot_diff_lbl}</span></div>"
        f"<div class='sum-sub-line' style='color:#1e3a8a;'>"
        f"<span>┗ {prev_card_prefix} ON: <b>{on_pv:,.0f}</b> (비중 {on_ppct:.1f}% · {on_pq:,.0f}개)</span> "
        f"<span style='color:{on_diff_c};font-weight:900;font-size:13.5px;white-space:nowrap;'>{on_diff_lbl}</span>"
        f"</div></div>",
        unsafe_allow_html=True
    )

if dc1 == '학생방':
    cr_desk_c = float(f_curr[f_curr['is_child_room_no_aux_desk'].astype(bool)]['raw_sq'].sum()) if not f_curr.empty else 0.0
    cr_desk_p = float(f_prev[f_prev['is_child_room_no_aux_desk'].astype(bool)]['raw_sq'].sum()) if not f_prev.empty else 0.0
    cr_d = cr_desk_c - cr_desk_p
    cr_pct_s = f" ({cr_d/abs(cr_desk_p)*100:+.0f}%)" if cr_desk_p > 0 else ""
    cr_diff_txt = f"比 +{cr_d:,.0f}개{cr_pct_s} ▲" if cr_d > 0.05 else (f"比 {cr_d:,.0f}개{cr_pct_s} ▼" if cr_d < -0.05 else "比 -")
    cr_diff_col = "#dc2626" if cr_d > 0.05 else ("#2563eb" if cr_d < -0.05 else "#475569")

    joy_desk_c_df = f_curr[f_curr['is_joy_desk'].astype(bool)] if not f_curr.empty else _empty_prod_df()
    joy_desk_p_df = f_prev[f_prev['is_joy_desk'].astype(bool)] if not f_prev.empty else _empty_prod_df()

    joy_s2_q_c = float(joy_desk_c_df[joy_desk_c_df['mgrp_raw'].astype(str).str.strip() == '조이 S2']['raw_sq'].sum()) if not joy_desk_c_df.empty else 0.0
    joy_sa_q_c = float(joy_desk_c_df[joy_desk_c_df['mgrp_raw'].astype(str).str.strip() == '조이A']['raw_sq'].sum()) if not joy_desk_c_df.empty else 0.0
    joy_desk_q_c = float(joy_desk_c_df['raw_sq'].sum()) if not joy_desk_c_df.empty else 0.0
    joy_desk_q_p = float(joy_desk_p_df['raw_sq'].sum()) if not joy_desk_p_df.empty else 0.0
    joy_desk_v_c = float(joy_desk_c_df['val_k'].sum()) if not joy_desk_c_df.empty else 0.0

    jd_q_diff = joy_desk_q_c - joy_desk_q_p
    jd_q_pct = f" ({jd_q_diff/abs(joy_desk_q_p)*100:+.0f}%)" if joy_desk_q_p > 0 else ""
    jd_q_badge = (
        f"<span style='color:#dc2626;'>+{jd_q_diff:,.0f}개{jd_q_pct} ▲</span>" if jd_q_diff > 0.05
        else (f"<span style='color:#2563eb;'>{jd_q_diff:,.0f}개{jd_q_pct} ▼</span>" if jd_q_diff < -0.05 else "<span class='wow-same'>-</span>")
    )

    jd_cols = st.columns([6.0, 6.0])
    with jd_cols[0]:
        st.markdown(
            f"<div class='section-card' style='background:#dbeafe;border:1.5px solid #93c5fd;border-left:6px solid #1e3a8a;padding:12px 16px;height:100%;'>"
            f"<span style='font-size:15.5px;font-weight:900;color:#0f172a;'>자녀방 책상 수량: "
            f"<span style='color:#1d4ed8;font-size:17.5px;'>{cr_desk_c:,.0f}개</span></span> "
            f"<span style='color:#1e3a8a;font-size:13.5px;font-weight:900;'>({dyn_cmp_lbl} {cr_desk_p:,.0f}개 "
            f"<span style='color:{cr_diff_col};'>{cr_diff_txt}</span>)</span></div>",
            unsafe_allow_html=True
        )
    with jd_cols[1]:
        st.markdown(
            f"<div class='section-card' style='background:#eff6ff;border:1.5px solid #60a5fa;border-left:6px solid #2563eb;padding:12px 16px;height:100%;'>"
            f"<div style='font-size:14.5px;font-weight:900;color:#1e3a8a;'>조이S2: {joy_s2_q_c:,.0f}개 + 조이 A 책상: {joy_sa_q_c:,.0f}개 "
            f"<span style='color:#0f172a;font-size:15.5px;'>(합계 {joy_desk_q_c:,.0f}개 / 계약액 {joy_desk_v_c:,.0f})</span></div>"
            f"<div style='font-size:12.5px;font-weight:900;color:#334155;margin-top:3px;'>"
            f"{dyn_cmp_lbl} {joy_desk_q_p:,.0f}개 比 {jd_q_badge}</div></div>",
            unsafe_allow_html=True
        )

if dc1 == '소파':
    sf_c = f_curr[f_curr['cat1'] == '소파'].copy() if not f_curr.empty else _empty_prod_df()
    sf_tot_v = float(sf_c['val_k'].sum()) if not sf_c.empty else 0.0
    norm_sf_v = float(sf_c[sf_c['cat2'] == '일반소파']['val_k'].sum()) if not sf_c.empty else 0.0
    recl_sf_v = float(sf_c[sf_c['cat2'] == '리클라이너']['val_k'].sum()) if not sf_c.empty else 0.0
    norm_sf_pct = (norm_sf_v / sf_tot_v * 100.0) if sf_tot_v > 0 else 0.0
    recl_sf_pct = (recl_sf_v / sf_tot_v * 100.0) if sf_tot_v > 0 else 0.0

    st.markdown(
        f"<div class='section-card' style='background:#e0e7ff;border:1.5px solid #a5b4fc;border-left:6px solid #4338ca;color:#0f172a;font-size:14.5px;font-weight:900;'>"
        f"🛋️ 일반소파 <b>{norm_sf_v:,.0f} ({norm_sf_pct:.1f}%)</b> · 리클라이너 <b>{recl_sf_v:,.0f} ({recl_sf_pct:.1f}%)</b></div>",
        unsafe_allow_html=True
    )

if dc1 in ['수납', '붙박이장']:
    st_c_base = f_curr[f_curr['cat1'] == '수납'].copy() if not f_curr.empty else _empty_prod_df()
    st_p_base = f_prev[f_prev['cat1'] == '수납'].copy() if not f_prev.empty else _empty_prod_df()

    def _sg_metrics(df_s, sg_key):
        if df_s.empty:
            return 0.0, 0.0
        sub_g = df_s[df_s['storage_grp'] == sg_key]
        return float(sub_g['raw_sq'].sum()), float(sub_g['val_k'].sum())

    st.markdown(
        "<div style='font-size:15px;font-weight:900;color:#0f172a;margin:10px 0 6px 2px;'>"
        "📦 수납 세부 구분</div>",
        unsafe_allow_html=True
    )

    sub_cards_meta = [
        ('붙박이장', '붙박이장'),
        ('옷장', '옷장'),
        ('빌트인', '빌트인(멀티수납)'),
        ('드레스룸', '드레스룸'),
    ]
    sc_cols = st.columns(4)
    for idx_sc, (sg_key, sg_title) in enumerate(sub_cards_meta):
        cq_s, cv_s = _sg_metrics(st_c_base, sg_key)
        pq_s, pv_s = _sg_metrics(st_p_base, sg_key)
        diff_s_lbl, diff_s_col = _amt_compare_badge(cv_s, pv_s)
        with sc_cols[idx_sc]:
            st.markdown(
                f"<div class='sub-split-card'>"
                f"<div style='font-size:14px;font-weight:900;color:#0f172a;margin-bottom:5px;'>• {sg_title}</div>"
                f"<div style='font-size:15.5px;font-weight:900;color:#1d4ed8;'>{cq_s:,.0f}개 / <span style='color:#0f172a;'>{cv_s:,.0f}</span></div>"
                f"<div style='font-size:12px;font-weight:900;color:#1e3a8a;margin-top:5px;'>"
                f"({prev_short_lbl} {pq_s:,.0f}개/{pv_s:,.0f})</div>"
                f"<div style='font-size:12px;font-weight:900;color:{diff_s_col};margin-top:3px;'>{diff_s_lbl}</div>"
                f"</div>",
                unsafe_allow_html=True
            )

    if dc1 == '붙박이장':
        b_curr = st_c_base[st_c_base['storage_grp'] == '붙박이장'].copy()
        b_prev = st_p_base[st_p_base['storage_grp'] == '붙박이장'].copy()
        b_tot_q = float(b_curr['raw_sq'].sum()) if not b_curr.empty else 0.0
        bp_tot_q = float(b_prev['raw_sq'].sum()) if not b_prev.empty else 0.0
        b_tot_v = float(b_curr['val_k'].sum()) if not b_curr.empty else 0.0

        def _exclusive_closet_group_qty_val(df_b):
            if df_b.empty:
                return {
                    'SIG': {'q': 0.0, 'v': 0.0},
                    'BASIC': {'q': 0.0, 'v': 0.0},
                    'MILAN': {'q': 0.0, 'v': 0.0},
                    'OTHER': {'q': 0.0, 'v': 0.0},
                }
            ord_grp = {}
            for ok, g in df_b.groupby('order_key'):
                if g['is_sig_grp'].astype(bool).any():
                    ord_grp[ok] = 'SIG'
                elif g['is_basic_grp'].astype(bool).any():
                    ord_grp[ok] = 'BASIC'
                elif g['is_milan_wardrobe'].astype(bool).any():
                    ord_grp[ok] = 'MILAN'
                else:
                    ord_grp[ok] = 'OTHER'
            tmp = df_b.copy()
            tmp['_ogrp'] = tmp['order_key'].map(ord_grp).fillna('OTHER')
            agg_m = tmp.groupby('_ogrp').agg(q=('raw_sq', 'sum'), v=('val_k', 'sum')).to_dict('index')
            out_d = {}
            for k_g in ['SIG', 'BASIC', 'MILAN', 'OTHER']:
                out_d[k_g] = {
                    'q': float(agg_m.get(k_g, {}).get('q', 0.0)),
                    'v': float(agg_m.get(k_g, {}).get('v', 0.0)),
                }
            return out_d

        cg = _exclusive_closet_group_qty_val(b_curr)
        pg = _exclusive_closet_group_qty_val(b_prev)

        sg_q, sg_v = cg['SIG']['q'], cg['SIG']['v']
        bas_q, bas_v = cg['BASIC']['q'], cg['BASIC']['v']
        ml_q, ml_v = cg['MILAN']['q'], cg['MILAN']['v']
        oth_q, oth_v = cg['OTHER']['q'], cg['OTHER']['v']

        sg_pct = (sg_q / b_tot_q * 100.0) if b_tot_q > 0 else 0.0
        bas_pct = (bas_q / b_tot_q * 100.0) if b_tot_q > 0 else 0.0
        ml_pct = (ml_q / b_tot_q * 100.0) if b_tot_q > 0 else 0.0
        oth_pct = (oth_q / b_tot_q * 100.0) if b_tot_q > 0 else 0.0

        sg_p_pct = (pg['SIG']['q'] / bp_tot_q * 100.0) if bp_tot_q > 0 else 0.0
        q_diff_sg = sg_q - pg['SIG']['q']
        q_diff_col = "#dc2626" if q_diff_sg > 0.05 else ("#1d4ed8" if q_diff_sg < -0.05 else "#475569")
        q_diff_lbl = f"{dyn_cmp_lbl} +{q_diff_sg:,.0f}개 ▲" if q_diff_sg > 0.05 else (f"{dyn_cmp_lbl} {q_diff_sg:,.0f}개 ▼" if q_diff_sg < -0.05 else f"{dyn_cmp_lbl} -")

        st.markdown(
            "<div style='font-size:15px;font-weight:900;color:#0f172a;margin:12px 0 6px 2px;'>"
            "🗄️ 붙박이장 비중 (세트수량 기준 · 시그니처·베이직·밀란·기타)</div>",
            unsafe_allow_html=True
        )

        bc1, bc2 = st.columns([5.8, 6.2])
        with bc1:
            st.markdown(
                f"<div class='section-card' style='background:#dbeafe;border:1.5px solid #60a5fa;border-left:6px solid #1d4ed8;color:#0f172a;min-height:116px;'>"
                f"<div style='font-size:14.5px;font-weight:900;color:#1e3a8a;'>★ 시그니처 붙박이장 비중 (수량 기준)</div>"
                f"<div style='font-size:18.5px;font-weight:900;color:#1d4ed8;margin-top:5px;'>{sg_pct:.1f}% "
                f"<span style='font-size:14px;color:#0f172a;'>({sg_q:,.0f}개 / {b_tot_q:,.0f}개 · 계약액 {sg_v:,.0f}/{b_tot_v:,.0f})</span></div>"
                f"<div style='font-size:13px;font-weight:900;color:#1e3a8a;margin-top:5px;'>"
                f"{prev_short_lbl} {sg_p_pct:.1f}% ({pg['SIG']['q']:,.0f}개) · <span style='color:{q_diff_col};'>{q_diff_lbl}</span></div>"
                f"</div>",
                unsafe_allow_html=True
            )
        with bc2:
            st.markdown(
                f"<div class='section-card' style='background:#e0f2fe;border:1.5px solid #7dd3fc;border-left:6px solid #0284c7;color:#0f172a;font-size:14px;font-weight:900;line-height:1.65;min-height:116px;'>"
                f"• <b>베이직</b>: <b>{bas_q:,.0f}개</b> (<b>{bas_pct:.1f}%</b>) · 계약액 {bas_v:,.0f}<br>"
                f"• <b>밀란</b>: <b>{ml_q:,.0f}개</b> (<b>{ml_pct:.1f}%</b>) · 계약액 {ml_v:,.0f}<br>"
                f"• <b>기타</b>: <b>{oth_q:,.0f}개</b> (<b>{oth_pct:.1f}%</b>) · 계약액 {oth_v:,.0f}"
                f"</div>",
                unsafe_allow_html=True
            )

if dc1 == '매트리스':
    m_curr_sub = f_curr[f_curr['cat1'] == '매트리스'] if not f_curr.empty else _empty_prod_df()
    fs567_c = m_curr_sub[m_curr_sub['is_fs_567'].astype(bool)] if not m_curr_sub.empty else _empty_prod_df()
    fs567_q = float(fs567_c['qty_cnt'].sum()) if not fs567_c.empty else 0.0
    fs567_v = float(fs567_c['val_k'].sum()) if not fs567_c.empty else 0.0

    def _calc_q_combo_rate(df_src):
        if df_src is None or df_src.empty:
            return 0.0, 0.0, 0.0
        bed_q_ord = df_src[df_src['is_bed_q_up'].astype(bool)].groupby('site_no')['qty_cnt'].sum()
        matt_q_ord = df_src[df_src['is_matt_q_up'].astype(bool)].groupby('site_no')['qty_cnt'].sum()
        tot_b_q = float(bed_q_ord.sum()) if not bed_q_ord.empty else 0.0
        sites_with_mq = set(matt_q_ord[matt_q_ord > 0].index) if not matt_q_ord.empty else set()
        matched_b_q = float(bed_q_ord[bed_q_ord.index.isin(sites_with_mq)].sum()) if not bed_q_ord.empty else 0.0
        pct_r = (matched_b_q / tot_b_q * 100.0) if tot_b_q > 0 else 0.0
        return pct_r, matched_b_q, tot_b_q

    def _calc_ss_combo_rate(df_src):
        if df_src is None or df_src.empty:
            return 0.0, 0.0, 0.0
        in_s = df_src['iname_raw'].astype(str).str.strip()
        bed_ss_ord = df_src[in_s.isin(['침실침대 SS', '서재침대 SS', '자녀방침대 SS'])].groupby('site_no')['raw_sq'].sum()
        matt_ss_ord = df_src[in_s == '침실매트리스 SS'].groupby('site_no')['raw_sq'].sum()
        tot_bss_q = float(bed_ss_ord.sum()) if not bed_ss_ord.empty else 0.0
        sites_with_mss = set(matt_ss_ord[matt_ss_ord > 0].index) if not matt_ss_ord.empty else set()
        matched_bss_q = float(bed_ss_ord[bed_ss_ord.index.isin(sites_with_mss)].sum()) if not bed_ss_ord.empty else 0.0
        pct_r = (matched_bss_q / tot_bss_q * 100.0) if tot_bss_q > 0 else 0.0
        return pct_r, matched_bss_q, tot_bss_q

    c_q_pct, c_q_mat, c_q_tot = _calc_q_combo_rate(f_curr)
    p_q_pct, _, _ = _calc_q_combo_rate(f_prev)
    c_ss_pct, c_ss_mat, c_ss_tot = _calc_ss_combo_rate(f_curr)
    p_ss_pct, _, _ = _calc_ss_combo_rate(f_prev)

    st.markdown(
        f"<div class='section-card' style='background:#dcfce7;border:1.5px solid #86efac;border-left:6px solid #16a34a;color:#0f172a;font-size:14px;font-weight:900;line-height:1.55;'>"
        f"포시즌 5·6·7: <span style='color:#15803d;'>{fs567_v:,.0f} ({fs567_q:,.0f}개)</span> · "
        f"침대+매트(Q↑) PKG율: <span style='color:#15803d;font-size:15.5px;'>{c_q_pct:.1f}%</span> "
        f"<span style='color:#334155;'>({c_q_mat:,.0f}/{c_q_tot:,.0f}개 · {prev_short_lbl} {p_q_pct:.1f}%)</span> · "
        f"침대+매트(SS) PKG율: <span style='color:#0369a1;font-size:15.5px;'>{c_ss_pct:.1f}%</span> "
        f"<span style='color:#334155;'>({c_ss_mat:,.0f}/{c_ss_tot:,.0f}개 · {prev_short_lbl} {p_ss_pct:.1f}%)</span></div>",
        unsafe_allow_html=True
    )


def _render_standard_chart_and_table():
    def _diff_txt_and_color(a, b):
        d = a - b
        if abs(d) < 0.05:
            return "比 -", "#475569"
        pct_s = f" ({d/abs(b)*100:+.0f}%)" if b > 0 else ""
        if d > 0:
            return f"比 +{d:,.0f}{pct_s} ▲", "#dc2626"
        return f"比 {d:,.0f}{pct_s} ▼", "#2563eb"

    if not dp_tbl.empty and (dp_tbl['cv'].sum() != 0 or dp_tbl['pv'].sum() != 0):
        plot_p = dp_tbl[~dp_tbl['is_sum_row']].head(10).copy()
        if plot_p.empty:
            plot_p = dp_tbl.head(10).copy()

        mx_v = max(plot_p['pv'].max(), plot_p['cv'].max(), 1.0)
        mn_v = min(plot_p['pv'].min(), plot_p['cv'].min(), 0.0)

        if dc1 == '🏠 전체 품목':
            curr_hovers, curr_annots = [], []
            for _, pr_row in plot_p.iterrows():
                dt_str, dt_col = _diff_txt_and_color(pr_row['cv'], pr_row['pv'])
                q_str = "-" if pr_row['amt_only'] else f"{pr_row['cq']:,.0f}개"
                pq_str = "-" if pr_row['amt_only'] else f"{pr_row['pq']:,.0f}개"
                u_str = "-" if pr_row['amt_only'] else f"{pr_row['cu']:,.0f}만"
                curr_hovers.append(
                    f"<b>{pr_row['item']}</b><br>"
                    f"조회({c_disp}): <b>{pr_row['cv']:,.0f}</b> ({pr_row['csh']:.1f}% · {q_str} · 객단가 {u_str})<br>"
                    f"{prev_short_lbl}: <b>{pr_row['pv']:,.0f}</b> ({pr_row['psh']:.1f}% · {pq_str})<br>"
                    f"<span style='color:{dt_col};'><b>{dt_str}</b></span>"
                )
                curr_annots.append((dt_str, dt_col))

            fig_p = go.Figure()
            fig_p.add_trace(go.Bar(
                name=f"{prev_short_lbl}",
                x=[f"<b>{x}</b>" for x in plot_p['item']],
                y=plot_p['pv'],
                marker_color='#94a3b8',
                text=[f"<b>{v:,.0f}</b><br>{sh:.1f}%·{'-' if ao else f'{q:,.0f}개'}" if v != 0 else "" for v, sh, q, ao in zip(plot_p['pv'], plot_p['psh'], plot_p['pq'], plot_p['amt_only'])],
                textposition='outside', cliponaxis=False,
                textfont=dict(size=12.5, color='#1e293b'),
                hoverinfo='skip'
            ))
            fig_p.add_trace(go.Bar(
                name=f"조회 ({c_disp})",
                x=[f"<b>{x}</b>" for x in plot_p['item']],
                y=plot_p['cv'],
                marker_color='#2563eb',
                text=[f"<b>{v:,.0f}</b><br>{sh:.1f}%·{'-' if ao else f'{q:,.0f}개'}" if v != 0 else "0개" for v, sh, q, ao in zip(plot_p['cv'], plot_p['csh'], plot_p['cq'], plot_p['amt_only'])],
                textposition='outside', cliponaxis=False,
                textfont=dict(size=13, color='#0f172a'),
                hovertext=curr_hovers,
                hovertemplate="%{hovertext}<extra></extra>"
            ))
            for idx_x, x_lbl in enumerate(plot_p['item']):
                dt_s, dt_c = curr_annots[idx_x]
                top_y = max(float(plot_p['pv'].iloc[idx_x]), float(plot_p['cv'].iloc[idx_x]), 0.0)
                fig_p.add_annotation(
                    x=f"<b>{x_lbl}</b>",
                    y=top_y + mx_v * 0.14,
                    text=f"<span style='color:{dt_c};font-size:12px;font-weight:900;'>{dt_s}</span>",
                    showarrow=False, yshift=6
                )
            fig_p.update_layout(
                title=dict(text=f"<b>8대 품목 계약 비교 ({sh_lbl} %)</b>", font=dict(size=16, color='#0f172a')),
                barmode='group', bargap=0.22, bargroupgap=0.08,
                height=530,
                margin=dict(l=25, r=25, t=95, b=45),
                plot_bgcolor='white',
                hoverlabel=dict(font=dict(size=14, family='Noto Sans KR'), bgcolor='#ffffff', bordercolor='#1e293b'),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=12.5)),
                xaxis=dict(tickfont=dict(size=13.5, color='#0f172a'), showgrid=False),
                yaxis=dict(range=[mn_v * 1.2 if mn_v < 0 else 0, mx_v * 1.48], gridcolor='#f1f5f9', tickfont=dict(size=12))
            )
        else:
            if dc1 == '침실침대' and dc2 == '전체':
                order_map = {'Q↑': 0, 'SS': 1}
                plot_p = plot_p.copy()
                plot_p['_ord'] = plot_p['item'].map(lambda x: order_map.get(str(x).strip(), 99))
                plot_p = plot_p.sort_values(['_ord', 'cv'], ascending=[True, False]).drop(columns=['_ord'])
                plot_h = plot_p.iloc[::-1]
            else:
                plot_h = plot_p.iloc[::-1]

            h_hovers = []
            for _, pr_row in plot_h.iterrows():
                dt_str, dt_col = _diff_txt_and_color(pr_row['cv'], pr_row['pv'])
                q_str = "-" if pr_row['amt_only'] else f"{pr_row['cq']:,.0f}개"
                pq_str = "-" if pr_row['amt_only'] else f"{pr_row['pq']:,.0f}개"
                u_str = "-" if pr_row['amt_only'] else f"{pr_row['cu']:,.0f}만"
                h_hovers.append(
                    f"<b>{pr_row['item']}</b><br>"
                    f"조회({c_disp}): <b>{pr_row['cv']:,.0f}</b> ({pr_row['csh']:.1f}% · {q_str} · 객단가 {u_str})<br>"
                    f"{prev_short_lbl}: <b>{pr_row['pv']:,.0f}</b> ({pr_row['psh']:.1f}% · {pq_str})<br>"
                    f"<span style='color:{dt_col};'><b>{dt_str}</b></span>"
                )
            fig_p = go.Figure()
            fig_p.add_trace(go.Bar(
                name=f"{prev_short_lbl}",
                y=[f"<b>{x}</b>" for x in plot_h['item']],
                x=plot_h['pv'],
                orientation='h',
                marker_color='#94a3b8',
                text=[f"<b>{v:,.0f} ({sh:.1f}%·{'-' if ao else f'{q:,.0f}개'})</b>" if v != 0 else "" for v, sh, q, ao in zip(plot_h['pv'], plot_h['psh'], plot_h['pq'], plot_h['amt_only'])],
                textposition='outside', cliponaxis=False,
                textfont=dict(size=12.5, color='#1e293b'),
                hoverinfo='skip'
            ))
            fig_p.add_trace(go.Bar(
                name=f"조회 ({c_disp})",
                y=[f"<b>{x}</b>" for x in plot_h['item']],
                x=plot_h['cv'],
                orientation='h',
                marker_color='#2563eb',
                text=[
                    f"<b>{v:,.0f} ({sh:.1f}%·{'-' if ao else f'{q:,.0f}개'})</b> <span style='color:{_diff_txt_and_color(v, pv_x)[1]};'>[{_diff_txt_and_color(v, pv_x)[0]}]</span>" if v != 0 else "0개"
                    for v, pv_x, sh, q, ao in zip(plot_h['cv'], plot_h['pv'], plot_h['csh'], plot_h['cq'], plot_h['amt_only'])
                ],
                textposition='outside', cliponaxis=False,
                textfont=dict(size=13, color='#0f172a'),
                hovertext=h_hovers,
                hovertemplate="%{hovertext}<extra></extra>"
            ))
            fig_p.update_layout(
                title=dict(text=f"<b>계약 비교 ({sh_lbl} %)</b>", font=dict(size=16, color='#0f172a')),
                barmode='group', bargap=0.22, bargroupgap=0.08,
                height=max(420, 120 + len(plot_h) * 48),
                margin=dict(l=15, r=285, t=54, b=28),
                plot_bgcolor='white',
                hoverlabel=dict(font=dict(size=14, family='Noto Sans KR'), bgcolor='#ffffff', bordercolor='#1e293b'),
                legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1, font=dict(size=12.5)),
                xaxis=dict(range=[mn_v * 1.2 if mn_v < 0 else 0, mx_v * 1.72], gridcolor='#f1f5f9', tickfont=dict(size=12)),
                yaxis=dict(tickfont=dict(size=13.5, color='#0f172a'))
            )

        st.plotly_chart(fig_p, use_container_width=True)

        st.markdown("<div style='font-size:17.5px;font-weight:900;color:#0f172a;margin:8px 0 4px 0;'>📋 계약 상세 비교표</div>", unsafe_allow_html=True)

        def _dfm_p(a, b):
            d = a - b
            if abs(d) < 0.05:
                return "<span class='wow-same'>-</span>"
            pct_s = f" ({d/abs(b)*100:+.0f}%)" if b > 0 else ""
            if d > 0:
                return f"<span style='color:#dc2626;font-weight:900;'>+{d:,.0f}{pct_s} ▲</span>"
            return f"<span style='color:#2563eb;font-weight:900;'>{d:,.0f}{pct_s} ▼</span>"

        th = [
            "<div class='vdt-table-container' style='max-height:58vh;'><table class='wow-table'><thead>",
            f"<tr style='background:#0f172a;color:white;'><th rowspan='2' style='width:20%;border-right:2px solid #94a3b8;'>품목 / 모델<br><span style='font-size:11px;color:#fde047;'>({sh_lbl})</span></th>",
            f"<th colspan='3' style='background:#475569;border-right:2px solid #94a3b8;'>⬅️ {prev_short_lbl}</th>",
            f"<th colspan='3' style='background:#1e3a8a;border-right:2px solid #94a3b8;'>➡️ 조회 ({c_disp})</th>",
            "<th colspan='3' style='width:29%;background:#334155;'>📊 비교</th></tr>",
            "<tr>",
            "<th class='sub-th' style='width:6.5%;'>수량</th><th class='sub-th' style='width:8%;'>금액</th><th class='sub-th' style='width:6.5%;border-right:2px solid #94a3b8;'>비중</th>",
            "<th class='sub-th' style='width:6.5%;'>수량</th><th class='sub-th' style='width:8%;'>금액</th><th class='sub-th' style='width:6.5%;border-right:2px solid #94a3b8;'>비중</th>",
            "<th class='sub-th' style='width:12%;'>금액 比</th><th class='sub-th' style='width:9%;'>수량 比</th><th class='sub-th' style='width:8%;'>객단가</th>",
            "</tr></thead><tbody>"
        ]
        for _, r in dp_tbl.iterrows():
            is_sr = bool(r.get('is_sum_row', False))
            tr_bg = "background:#fef9c3;border-top:2px solid #ca8a04;" if is_sr else ""
            pq_s = "-" if r['amt_only'] else f"<b>{r['pq']:,.0f}개</b>"
            cq_s = "-" if r['amt_only'] else f"<span style='color:#1d4ed8;font-weight:900;'>{r['cq']:,.0f}개</span>"
            q_diff = r['cq'] - r['pq']
            qdiff_s = "-" if r['amt_only'] else (f"<span style='color:#dc2626;'>{q_diff:+,.0f}개 ▲</span>" if q_diff > 0.05 else (f"<span style='color:#2563eb;'>{q_diff:+,.0f}개 ▼</span>" if q_diff < -0.05 else "-"))
            u_s = "-" if r['amt_only'] else f"<b style='color:#0f172a;'>{r['cu']:,.0f}만</b>"
            th.append(
                f"<tr style='{tr_bg}'>"
                f"<td style='text-align:left;padding:5px 7px;font-weight:900;color:#0f172a;border-right:2px solid #94a3b8;'>{r['item']}</td>"
                f"<td class='sub-td' style='text-align:center;'>{pq_s}</td>"
                f"<td class='sub-td' style='text-align:right;padding-right:5px;color:#0f172a;font-weight:900;'>{r['pv']:,.0f}</td>"
                f"<td class='sub-td' style='text-align:center;border-right:2px solid #94a3b8;color:#0f172a;'><b>{r['psh']:.1f}%</b></td>"
                f"<td style='text-align:center;'>{cq_s}</td>"
                f"<td style='text-align:right;padding-right:5px;font-weight:900;color:#0f172a;'>{r['cv']:,.0f}</td>"
                f"<td style='text-align:center;border-right:2px solid #94a3b8;'><span style='color:#dc2626;font-weight:900;'>{r['csh']:.1f}%</span></td>"
                f"<td style='text-align:center;background:#eff6ff;'>{_dfm_p(r['cv'], r['pv'])}</td>"
                f"<td style='text-align:center;font-weight:900;'>{qdiff_s}</td>"
                f"<td style='text-align:center;'>{u_s}</td>"
                "</tr>"
            )
        th.append("</tbody></table></div>")
        st.markdown("".join(th), unsafe_allow_html=True)
    else:
        st.warning("선택하신 조건에 해당하는 상품 계약 실적이 없습니다.")


def _build_joy_detail_breakdown(df_sub):
    if df_sub is None or df_sub.empty:
        base_empty = _empty_prod_df()
        return base_empty, base_empty, 0.0, 0.0, pd.DataFrame(), pd.DataFrame()

    iname_s = df_sub['iname_raw'].astype(str).str.strip() if 'iname_raw' in df_sub.columns else pd.Series('', index=df_sub.index)
    pname_s = df_sub['pname_raw'].astype(str).str.strip()

    m_jr_desk = (
        (df_sub['room_raw'].astype(str).str.strip() == '자녀방') &
        df_sub['igrp_raw'].astype(str).str.contains('책상', na=False) &
        (~df_sub['igrp_raw'].astype(str).str.contains('의자', na=False)) &
        (~pname_s.str.contains('보조책상', na=False)) &
        (~iname_s.str.contains('보조책상', na=False)) &
        (iname_s.isin(['자녀방 단독책상', '자녀방 일자책상']) | (iname_s == ''))
    )
    d_jr = df_sub[m_jr_desk].copy()
    s2_df = d_jr[d_jr['mgrp_raw'].astype(str).str.strip() == '조이 S2'].copy()
    sa_df = d_jr[d_jr['mgrp_raw'].astype(str).str.strip() == '조이A'].copy()

    s2_tot_v = float(s2_df['val_k'].sum()) if not s2_df.empty else 0.0
    sa_tot_v = float(sa_df['val_k'].sum()) if not sa_df.empty else 0.0

    def _row_stat(sub_x, label_name, top_cat_v, is_sub=False):
        q_val = float(sub_x['raw_sq'].sum()) if not sub_x.empty else 0.0
        v_val = float(sub_x['val_k'].sum()) if not sub_x.empty else 0.0
        pct_val = (v_val / top_cat_v * 100.0) if top_cat_v > 0 else 0.0
        return {
            '구분': label_name,
            'is_sub': is_sub,
            '세트수량': q_val,
            '계약액': v_val,
            '상위모델_계약액_비중': pct_val
        }

    p_s2 = s2_df['pname_raw'].astype(str)
    i_s2 = s2_df['iname_raw'].astype(str) if 'iname_raw' in s2_df.columns else pd.Series('', index=s2_df.index)

    is_s2_motion = p_s2.str.contains('모션', na=False)
    is_s2_lite_magic = (~is_s2_motion) & p_s2.str.contains('매직', na=False) & p_s2.str.contains(r'LITE|라이트', case=False, na=False)
    is_s2_magic = (~is_s2_motion) & (~is_s2_lite_magic) & p_s2.str.contains('매직', na=False)
    is_s2_func = is_s2_magic | is_s2_lite_magic

    is_s2_single = (~is_s2_motion) & (~is_s2_func) & (p_s2.str.contains('단독책상', na=False) | i_s2.str.contains('단독책상', na=False))
    is_s2_straight = (~is_s2_motion) & (~is_s2_func) & (~is_s2_single)

    s2_motion = s2_df[is_s2_motion]
    s2_lite_magic = s2_df[is_s2_lite_magic]
    s2_magic = s2_df[is_s2_magic]
    s2_func_all = s2_df[is_s2_func]
    s2_single = s2_df[is_s2_single]
    s2_straight = s2_df[is_s2_straight]
    s2_gen_all = s2_df[is_s2_single | is_s2_straight]

    s2_rows = [
        _row_stat(s2_df, '조이S2 전체', s2_tot_v, is_sub=False),
        _row_stat(s2_motion, '모션', s2_tot_v, is_sub=False),
        _row_stat(s2_gen_all, '일반', s2_tot_v, is_sub=False),
        _row_stat(s2_single, '└ 단독', s2_tot_v, is_sub=True),
        _row_stat(s2_straight, '└ 일자', s2_tot_v, is_sub=True),
        _row_stat(s2_func_all, '기능형', s2_tot_v, is_sub=False),
        _row_stat(s2_magic, '└ 매직', s2_tot_v, is_sub=True),
        _row_stat(s2_lite_magic, '└ LITE매직', s2_tot_v, is_sub=True),
    ]

    p_sa = sa_df['pname_raw'].astype(str)
    is_sa_motion = p_sa.str.contains('모션', na=False)
    sa_motion = sa_df[is_sa_motion]
    sa_gen = sa_df[~is_sa_motion]

    sa_rows = [
        _row_stat(sa_df, '조이A 전체', sa_tot_v, is_sub=False),
        _row_stat(sa_motion, '모션', sa_tot_v, is_sub=False),
        _row_stat(sa_gen, '일반', sa_tot_v, is_sub=False),
    ]

    return s2_df, sa_df, s2_tot_v, sa_tot_v, pd.DataFrame(s2_rows), pd.DataFrame(sa_rows)


def _render_joy_compare_table(df_curr_b, df_prev_b, title_txt, header_bg):
    st.markdown(f"<div style='font-size:15.5px;font-weight:900;color:#0f172a;margin:6px 0 6px 0;'>{title_txt}</div>", unsafe_allow_html=True)
    if df_curr_b.empty and df_prev_b.empty:
        st.info("해당 조건의 자녀방 조이 책상 실적이 없습니다.")
        return

    p_map = {}
    if not df_prev_b.empty:
        for _, pr in df_prev_b.iterrows():
            p_map[pr['구분']] = (float(pr['세트수량']), float(pr['계약액']), float(pr['상위모델_계약액_비중']))

    html_parts = [
        "<div class='vdt-table-container' style='max-height:50vh;'><table class='wow-table'><thead>",
        f"<tr style='background:{header_bg};color:white;'>"
        "<th rowspan='2' style='width:24%;border-right:2px solid #94a3b8;'>형태 구분</th>"
        f"<th colspan='3' style='background:#475569;border-right:2px solid #94a3b8;'>⬅️ {prev_short_lbl}</th>"
        f"<th colspan='3' style='background:#1e3a8a;border-right:2px solid #94a3b8;'>➡️ 조회 ({c_disp})</th>"
        "<th colspan='2' style='background:#334155;'>📊 비교</th></tr>",
        "<tr>"
        "<th class='sub-th'>수량</th><th class='sub-th'>계약액</th><th class='sub-th' style='border-right:2px solid #94a3b8;'>비중</th>"
        "<th class='sub-th'>수량</th><th class='sub-th'>계약액</th><th class='sub-th' style='border-right:2px solid #94a3b8;'>비중</th>"
        "<th class='sub-th'>금액 比</th><th class='sub-th'>비중 比</th>"
        "</tr></thead><tbody>"
    ]

    for _, cr in df_curr_b.iterrows():
        g_name = cr['구분']
        is_top_tot = str(g_name).endswith('전체')
        is_sub_r = bool(cr['is_sub'])
        row_bg = "background:#fef9c3;border-bottom:2px solid #eab308;" if is_top_tot else ("background:#f8fafc;" if is_sub_r else "background:#ffffff;")
        name_style = "text-align:left;padding:5px 8px;font-weight:900;color:#0f172a;" + ("padding-left:20px;color:#334155;" if is_sub_r else "")

        cq_v = float(cr['세트수량'])
        cv_v = float(cr['계약액'])
        cp_v = 100.0 if (is_top_tot and cv_v > 0) else float(cr['상위모델_계약액_비중'])

        pq_v, pv_v, pp_v = p_map.get(g_name, (0.0, 0.0, 0.0))
        if is_top_tot and pv_v > 0:
            pp_v = 100.0

        v_diff = cv_v - pv_v
        v_pct_s = f" ({v_diff/abs(pv_v)*100:+.0f}%)" if pv_v > 0 else ""
        v_diff_s = (
            f"<span style='color:#dc2626;'>+{v_diff:,.0f}{v_pct_s} ▲</span>" if v_diff > 0.05
            else (f"<span style='color:#2563eb;'>{v_diff:,.0f}{v_pct_s} ▼</span>" if v_diff < -0.05 else "<span class='wow-same'>-</span>")
        )
        p_diff = cp_v - pp_v
        p_diff_s = (
            f"<span style='color:#dc2626;'>{p_diff:+.1f}%p ▲</span>" if p_diff > 0.05
            else (f"<span style='color:#2563eb;'>{p_diff:+.1f}%p ▼</span>" if p_diff < -0.05 else "<span class='wow-same'>-</span>")
        )

        html_parts.append(
            f"<tr style='{row_bg}'>"
            f"<td style='{name_style}'>{g_name}</td>"
            f"<td class='sub-td' style='text-align:center;'>{pq_v:,.0f}개</td>"
            f"<td class='sub-td' style='text-align:right;padding-right:6px;'>{pv_v:,.0f}</td>"
            f"<td class='sub-td' style='text-align:center;border-right:2px solid #94a3b8;'>{pp_v:.1f}%</td>"
            f"<td style='text-align:center;color:#1d4ed8;'>{cq_v:,.0f}개</td>"
            f"<td style='text-align:right;padding-right:6px;color:#0f172a;'>{cv_v:,.0f}</td>"
            f"<td style='text-align:center;border-right:2px solid #94a3b8;color:#b91c1c;'>{cp_v:.1f}%</td>"
            f"<td style='text-align:center;background:#eff6ff;'>{v_diff_s}</td>"
            f"<td style='text-align:center;'>{p_diff_s}</td>"
            "</tr>"
        )
    html_parts.append("</tbody></table></div>")
    st.markdown("".join(html_parts), unsafe_allow_html=True)


def _clean_bed_model_name(raw_mg):
    s = re.sub(r'\s*침실\s*$', '', str(raw_mg or '').strip()).strip()
    return s if s else '기타 침대'


def _build_child_pkg_analytics(df_sub):
    empty_out = {
        'bed_models': pd.DataFrame(columns=['모델명', '세트수량', '계약액']),
        'bed_details': pd.DataFrame(columns=['모델명', '세트모델명', '상품명', '세트수량', '계약액']),
        'ss_matt_kinds': pd.DataFrame(columns=['매트리스종류', '수량', '계약액']),
        'ss_matt_details': pd.DataFrame(columns=['매트리스종류', '세트모델명', '상품명', '수량', '계약액']),
        'jr_tot_qty': 0.0,
        'jr_tot_ss_pct': 0.0,
        'jr_fresh_qty': 0.0,
        'jr_fresh_ss_pct': 0.0,
        'jr_ess_qty': 0.0,
        'jr_ess_ss_pct': 0.0,
        'c3_sites_cnt': 0,
        'c3_jr_site_pct': 0.0,
        'c3_fresh_site_pct': 0.0,
        'c3_ess_site_pct': 0.0,
        'c3_other_site_pct': 0.0,
        'c3_ss_tot_qty': 0.0,
        'c3_jr_qty': 0.0,
        'c3_jr_qty_pct': 0.0,
        'c3_fresh_qty': 0.0,
        'c3_fresh_qty_pct': 0.0,
        'c3_ess_qty': 0.0,
        'c3_ess_qty_pct': 0.0,
        'c3_other_qty': 0.0,
        'c3_other_qty_pct': 0.0,
        'desk_sites_cnt': 0,
        'desk_multi_sites': 0,
        'bed_multi_sites': 0,
        'mss_multi_sites': 0,
        'joy_desk_sites_cnt': 0,
        'jr_c1_only_cnt': 0,
        'jr_c1_only_pct': 0.0,
        'jr_c2_bed_cnt': 0,
        'jr_c2_bed_pct': 0.0,
        'jr_c3_bed_matt_cnt': 0,
        'jr_c3_bed_matt_pct': 0.0,
        'jr_c4_matt_only_cnt': 0,
        'jr_c4_matt_only_pct': 0.0,
        'light_qty': 0.0,
        'light_sites_cnt': 0,
        'light_pkg_pct': 0.0,
        'light_joy_sites_cnt': 0,
        'light_joy_pkg_pct': 0.0,
        'book_qty': 0.0,
        'book_sites_cnt': 0,
        'book_pkg_pct': 0.0,
        'book_joy_sites_cnt': 0,
        'book_joy_pkg_pct': 0.0,
        'chair_qty': 0.0,
        'chair_sites_cnt': 0,
        'chair_pkg_pct': 0.0,
        'chair_joy_sites_cnt': 0,
        'chair_joy_pkg_pct': 0.0,
        'combos': [],
        'other_combo_detail': ''
    }
    if df_sub is None or df_sub.empty:
        return empty_out

    d = df_sub.copy()
    d['_site'] = d['site_no'].astype(str).str.strip()
    d = d[d['_site'] != ''].copy()
    if d.empty:
        return empty_out

    rm_s = d['room_raw'].astype(str).str.strip()
    ig_s = d['igrp_raw'].astype(str).str.strip()
    in_s = d['iname_raw'].astype(str).str.strip() if 'iname_raw' in d.columns else pd.Series('', index=d.index)
    mg_s = d['mgrp_raw'].astype(str).str.strip()
    pn_s = d['pname_raw'].astype(str).str.strip()
    sm_s = d['set_mname_raw'].astype(str).str.strip() if 'set_mname_raw' in d.columns else pd.Series('', index=d.index)
    sq_num = pd.to_numeric(d['raw_sq'], errors='coerce').fillna(0.0)

    bed_mask = (rm_s == '자녀방') & (ig_s == '자녀방침대')
    bed_df = d[bed_mask].copy()
    jr_bed_sq_df = d[(rm_s == '자녀방') & (ig_s == '자녀방침대') & (sq_num > 0)]
    jr_bed_sq_sites = set(jr_bed_sq_df['_site'].unique())
    bed_site_q = jr_bed_sq_df.groupby('_site')['raw_sq'].sum() if not jr_bed_sq_df.empty else pd.Series(dtype=float)
    bed_multi_sites = int((bed_site_q >= 2).sum()) if not bed_site_q.empty else 0

    if not bed_df.empty:
        bed_df['_bed_lbl'] = bed_df['mgrp_raw'].apply(_clean_bed_model_name)
        bed_models = (
            bed_df.groupby('_bed_lbl', as_index=False)
            .agg(세트수량=('raw_sq', 'sum'), 계약액=('val_k', 'sum'))
            .rename(columns={'_bed_lbl': '모델명'})
            .sort_values('세트수량', ascending=False)
        )
        bed_details = (
            bed_df.assign(
                세트모델명=np.where(sm_s.loc[bed_df.index] != '', sm_s.loc[bed_df.index], bed_df['mname_raw']),
                상품명=bed_df['pname_raw']
            )
            .groupby(['_bed_lbl', '세트모델명', '상품명'], as_index=False)
            .agg(세트수량=('raw_sq', 'sum'), 계약액=('val_k', 'sum'))
            .rename(columns={'_bed_lbl': '모델명'})
            .sort_values('세트수량', ascending=False)
        )
    else:
        bed_models = pd.DataFrame(columns=['모델명', '세트수량', '계약액'])
        bed_details = pd.DataFrame(columns=['모델명', '세트모델명', '상품명', '세트수량', '계약액'])

    matt_ss_mask = (in_s == '침실매트리스 SS')
    matt_ss_df = d[matt_ss_mask].copy()
    matt_ss_qty = float(matt_ss_df['raw_sq'].sum()) if not matt_ss_df.empty else 0.0
    matt_ss_sq_df = d[matt_ss_mask & (sq_num > 0)]
    matt_ss_sq_sites = set(matt_ss_sq_df['_site'].unique())
    mss_site_q = matt_ss_sq_df.groupby('_site')['raw_sq'].sum() if not matt_ss_sq_df.empty else pd.Series(dtype=float)
    mss_multi_sites = int((mss_site_q >= 2).sum()) if not mss_site_q.empty else 0

    if not matt_ss_df.empty:
        matt_ss_df['_mkind'] = np.where(
            matt_ss_df['mgrp_raw'].astype(str).str.strip() != '',
            matt_ss_df['mgrp_raw'].astype(str).str.strip(),
            np.where(matt_ss_df['mname_raw'].astype(str).str.strip() != '', matt_ss_df['mname_raw'].astype(str).str.strip(), '기타 SS매트')
        )
        ss_matt_kinds = (
            matt_ss_df.groupby('_mkind', as_index=False)
            .agg(수량=('raw_sq', 'sum'), 계약액=('val_k', 'sum'))
            .rename(columns={'_mkind': '매트리스종류'})
            .sort_values('수량', ascending=False)
        )
        ss_matt_details = (
            matt_ss_df.assign(
                세트모델명=np.where(sm_s.loc[matt_ss_df.index] != '', sm_s.loc[matt_ss_df.index], matt_ss_df['mname_raw']),
                상품명=matt_ss_df['pname_raw']
            )
            .groupby(['_mkind', '세트모델명', '상품명'], as_index=False)
            .agg(수량=('raw_sq', 'sum'), 계약액=('val_k', 'sum'))
            .rename(columns={'_mkind': '매트리스종류'})
            .sort_values('수량', ascending=False)
        )
    else:
        ss_matt_kinds = pd.DataFrame(columns=['매트리스종류', '수량', '계약액'])
        ss_matt_details = pd.DataFrame(columns=['매트리스종류', '세트모델명', '상품명', '수량', '계약액'])

    jr_fresh_mask = matt_ss_mask & (mg_s == '포시즌 주니어 프레시 매트')
    jr_fresh_qty = float(d.loc[jr_fresh_mask, 'raw_sq'].sum()) if jr_fresh_mask.any() else 0.0
    jr_fresh_ss_pct = (jr_fresh_qty / matt_ss_qty * 100.0) if matt_ss_qty > 0 else 0.0

    jr_ess_mask = matt_ss_mask & (mg_s == '포시즌 주니어 에센셜 매트')
    jr_ess_qty = float(d.loc[jr_ess_mask, 'raw_sq'].sum()) if jr_ess_mask.any() else 0.0
    jr_ess_ss_pct = (jr_ess_qty / matt_ss_qty * 100.0) if matt_ss_qty > 0 else 0.0

    jr_tot_qty = jr_fresh_qty + jr_ess_qty
    jr_tot_ss_pct = (jr_tot_qty / matt_ss_qty * 100.0) if matt_ss_qty > 0 else 0.0

    desk_mask = (
        (rm_s == '자녀방') &
        ig_s.str.contains('책상', na=False) &
        (~ig_s.str.contains('의자', na=False)) &
        (~pn_s.str.contains('보조책상', na=False)) &
        (~in_s.str.contains('보조책상', na=False))
    )
    desk_df = d[desk_mask].copy()
    desk_sites = set(desk_df['_site'].unique())
    desk_site_q = desk_df.groupby('_site')['raw_sq'].sum() if not desk_df.empty else pd.Series(dtype=float)
    desk_multi_sites = int((desk_site_q >= 2).sum()) if not desk_site_q.empty else 0
    n_desk = len(desk_sites)

    c1_only = sum(1 for s in desk_sites if (s not in jr_bed_sq_sites) and (s not in matt_ss_sq_sites))
    c2_bed_only = sum(1 for s in desk_sites if (s in jr_bed_sq_sites) and (s not in matt_ss_sq_sites))
    c3_bed_matt = sum(1 for s in desk_sites if (s in jr_bed_sq_sites) and (s in matt_ss_sq_sites))
    c4_matt_only = sum(1 for s in desk_sites if (s not in jr_bed_sq_sites) and (s in matt_ss_sq_sites))

    jr_c1_only_pct = (c1_only / n_desk * 100.0) if n_desk > 0 else 0.0
    jr_c2_bed_pct = (c2_bed_only / n_desk * 100.0) if n_desk > 0 else 0.0
    jr_c3_bed_matt_pct = (c3_bed_matt / n_desk * 100.0) if n_desk > 0 else 0.0
    jr_c4_matt_only_pct = (c4_matt_only / n_desk * 100.0) if n_desk > 0 else 0.0

    # ③ 현장(자녀방책상 + 자녀방침대[세트수량>0] + 침실매트리스SS[세트수량>0]) 내 매트리스 비중
    c3_sites = {s for s in desk_sites if (s in jr_bed_sq_sites) and (s in matt_ss_sq_sites)}
    n_c3 = len(c3_sites)
    ss_in_c3 = d[(d['_site'].isin(c3_sites)) & matt_ss_mask & (sq_num > 0)].copy()

    c3_ss_tot_qty = float(ss_in_c3['raw_sq'].sum()) if not ss_in_c3.empty else 0.0
    c3_fresh_qty = float(ss_in_c3.loc[ss_in_c3['mgrp_raw'].astype(str).str.strip() == '포시즌 주니어 프레시 매트', 'raw_sq'].sum()) if not ss_in_c3.empty else 0.0
    c3_ess_qty = float(ss_in_c3.loc[ss_in_c3['mgrp_raw'].astype(str).str.strip() == '포시즌 주니어 에센셜 매트', 'raw_sq'].sum()) if not ss_in_c3.empty else 0.0
    c3_jr_qty = c3_fresh_qty + c3_ess_qty
    c3_other_qty = max(0.0, c3_ss_tot_qty - c3_jr_qty)

    c3_jr_qty_pct = (c3_jr_qty / c3_ss_tot_qty * 100.0) if c3_ss_tot_qty > 0 else 0.0
    c3_fresh_qty_pct = (c3_fresh_qty / c3_ss_tot_qty * 100.0) if c3_ss_tot_qty > 0 else 0.0
    c3_ess_qty_pct = (c3_ess_qty / c3_ss_tot_qty * 100.0) if c3_ss_tot_qty > 0 else 0.0
    c3_other_qty_pct = (c3_other_qty / c3_ss_tot_qty * 100.0) if c3_ss_tot_qty > 0 else 0.0

    jr_mg_set = {'포시즌 주니어 프레시 매트', '포시즌 주니어 에센셜 매트'}
    c3_jr_sites = len(set(ss_in_c3.loc[ss_in_c3['mgrp_raw'].astype(str).str.strip().isin(jr_mg_set), '_site'].unique())) if not ss_in_c3.empty else 0
    c3_fresh_sites = len(set(ss_in_c3.loc[ss_in_c3['mgrp_raw'].astype(str).str.strip() == '포시즌 주니어 프레시 매트', '_site'].unique())) if not ss_in_c3.empty else 0
    c3_ess_sites = len(set(ss_in_c3.loc[ss_in_c3['mgrp_raw'].astype(str).str.strip() == '포시즌 주니어 에센셜 매트', '_site'].unique())) if not ss_in_c3.empty else 0
    c3_other_sites = len(set(ss_in_c3.loc[~ss_in_c3['mgrp_raw'].astype(str).str.strip().isin(jr_mg_set), '_site'].unique())) if not ss_in_c3.empty else 0

    c3_jr_site_pct = (c3_jr_sites / n_c3 * 100.0) if n_c3 > 0 else 0.0
    c3_fresh_site_pct = (c3_fresh_sites / n_c3 * 100.0) if n_c3 > 0 else 0.0
    c3_ess_site_pct = (c3_ess_sites / n_c3 * 100.0) if n_c3 > 0 else 0.0
    c3_other_site_pct = (c3_other_sites / n_c3 * 100.0) if n_c3 > 0 else 0.0

    joy_desk_mask = desk_mask & mg_s.isin(['조이 S2', '조이A'])
    joy_desk_sites = set(d.loc[joy_desk_mask, '_site'].unique())
    n_joy_desk = len(joy_desk_sites)

    light_mask = (rm_s == '자녀방') & (ig_s == '자녀방ACC') & pn_s.str.contains('책상조명', na=False)
    light_qty = float(d.loc[light_mask, 'sale_qty'].sum()) if light_mask.any() else 0.0
    light_sites = set(d.loc[light_mask & (pd.to_numeric(d['sale_qty'], errors='coerce').fillna(0.0) > 0), '_site'].unique())
    light_pkg_sites = len(desk_sites & light_sites)
    light_pkg_pct = (light_pkg_sites / n_desk * 100.0) if n_desk > 0 else 0.0
    light_joy_sites = len(joy_desk_sites & light_sites)
    light_joy_pkg_pct = (light_joy_sites / n_joy_desk * 100.0) if n_joy_desk > 0 else 0.0

    book_mask = (rm_s == '자녀방') & (ig_s == '자녀방책장') & (~in_s.str.contains('책상장', na=False))
    book_qty = float(d.loc[book_mask, 'sale_qty'].sum()) if book_mask.any() else 0.0
    book_sites = set(d.loc[book_mask & (pd.to_numeric(d['sale_qty'], errors='coerce').fillna(0.0) > 0), '_site'].unique())
    book_pkg_sites = len(desk_sites & book_sites)
    book_pkg_pct = (book_pkg_sites / n_desk * 100.0) if n_desk > 0 else 0.0
    book_joy_sites = len(joy_desk_sites & book_sites)
    book_joy_pkg_pct = (book_joy_sites / n_joy_desk * 100.0) if n_joy_desk > 0 else 0.0

    chair_mask = (rm_s == '자녀방') & (ig_s == '자녀방책상의자')
    chair_qty = float(d.loc[chair_mask, 'sale_qty'].sum()) if chair_mask.any() else 0.0
    chair_sites = set(d.loc[chair_mask & (pd.to_numeric(d['sale_qty'], errors='coerce').fillna(0.0) > 0), '_site'].unique())
    chair_pkg_sites = len(desk_sites & chair_sites)
    chair_pkg_pct = (chair_pkg_sites / n_desk * 100.0) if n_desk > 0 else 0.0
    chair_joy_sites = len(joy_desk_sites & chair_sites)
    chair_joy_pkg_pct = (chair_joy_sites / n_joy_desk * 100.0) if n_joy_desk > 0 else 0.0

    cb_cnt = {
        '자녀방책상만': 0,
        '자녀방책상+조명만': 0,
        '자녀방책상+의자만': 0,
        '자녀방책상+책장만': 0,
        '자녀방책상+조명+의자': 0,
        '자녀방책상+조명+의자+책장': 0,
        '기타조합': 0
    }
    sub_other_cnt = {'조명+책장': 0, '의자+책장': 0}
    for s_id in desk_sites:
        hl = s_id in light_sites
        hc = s_id in chair_sites
        hb = s_id in book_sites
        if (not hl) and (not hc) and (not hb):
            cb_cnt['자녀방책상만'] += 1
        elif hl and (not hc) and (not hb):
            cb_cnt['자녀방책상+조명만'] += 1
        elif hc and (not hl) and (not hb):
            cb_cnt['자녀방책상+의자만'] += 1
        elif hb and (not hl) and (not hc):
            cb_cnt['자녀방책상+책장만'] += 1
        elif hl and hc and (not hb):
            cb_cnt['자녀방책상+조명+의자'] += 1
        elif hl and hc and hb:
            cb_cnt['자녀방책상+조명+의자+책장'] += 1
        else:
            cb_cnt['기타조합'] += 1
            if hl and hb and (not hc):
                sub_other_cnt['조명+책장'] += 1
            elif hc and hb and (not hl):
                sub_other_cnt['의자+책장'] += 1

    combos_list = [
        (k_cb, v_cb, (v_cb / n_desk * 100.0) if n_desk > 0 else 0.0)
        for k_cb, v_cb in cb_cnt.items()
    ]
    other_detail_txt = (
        f"조명+책장 {sub_other_cnt['조명+책장']}개 현장 ({sub_other_cnt['조명+책장']/n_desk*100 if n_desk else 0:.1f}%) · "
        f"의자+책장 {sub_other_cnt['의자+책장']}개 현장 ({sub_other_cnt['의자+책장']/n_desk*100 if n_desk else 0:.1f}%)"
    )

    return {
        'bed_models': bed_models,
        'bed_details': bed_details,
        'ss_matt_kinds': ss_matt_kinds,
        'ss_matt_details': ss_matt_details,
        'jr_tot_qty': jr_tot_qty,
        'jr_tot_ss_pct': jr_tot_ss_pct,
        'jr_fresh_qty': jr_fresh_qty,
        'jr_fresh_ss_pct': jr_fresh_ss_pct,
        'jr_ess_qty': jr_ess_qty,
        'jr_ess_ss_pct': jr_ess_ss_pct,
        'c3_sites_cnt': n_c3,
        'c3_jr_site_pct': c3_jr_site_pct,
        'c3_fresh_site_pct': c3_fresh_site_pct,
        'c3_ess_site_pct': c3_ess_site_pct,
        'c3_other_site_pct': c3_other_site_pct,
        'c3_ss_tot_qty': c3_ss_tot_qty,
        'c3_jr_qty': c3_jr_qty,
        'c3_jr_qty_pct': c3_jr_qty_pct,
        'c3_fresh_qty': c3_fresh_qty,
        'c3_fresh_qty_pct': c3_fresh_qty_pct,
        'c3_ess_qty': c3_ess_qty,
        'c3_ess_qty_pct': c3_ess_qty_pct,
        'c3_other_qty': c3_other_qty,
        'c3_other_qty_pct': c3_other_qty_pct,
        'desk_sites_cnt': n_desk,
        'desk_multi_sites': desk_multi_sites,
        'bed_multi_sites': bed_multi_sites,
        'mss_multi_sites': mss_multi_sites,
        'joy_desk_sites_cnt': n_joy_desk,
        'jr_c1_only_cnt': c1_only,
        'jr_c1_only_pct': jr_c1_only_pct,
        'jr_c2_bed_cnt': c2_bed_only,
        'jr_c2_bed_pct': jr_c2_bed_pct,
        'jr_c3_bed_matt_cnt': c3_bed_matt,
        'jr_c3_bed_matt_pct': jr_c3_bed_matt_pct,
        'jr_c4_matt_only_cnt': c4_matt_only,
        'jr_c4_matt_only_pct': jr_c4_matt_only_pct,
        'light_qty': light_qty,
        'light_sites_cnt': light_pkg_sites,
        'light_pkg_pct': light_pkg_pct,
        'light_joy_sites_cnt': light_joy_sites,
        'light_joy_pkg_pct': light_joy_pkg_pct,
        'book_qty': book_qty,
        'book_sites_cnt': book_pkg_sites,
        'book_pkg_pct': book_pkg_pct,
        'book_joy_sites_cnt': book_joy_sites,
        'book_joy_pkg_pct': book_joy_pkg_pct,
        'chair_qty': chair_qty,
        'chair_sites_cnt': chair_pkg_sites,
        'chair_pkg_pct': chair_pkg_pct,
        'chair_joy_sites_cnt': chair_joy_sites,
        'chair_joy_pkg_pct': chair_joy_pkg_pct,
        'combos': combos_list,
        'other_combo_detail': other_detail_txt
    }


def _render_child_pkg_tab(df_c_src, df_p_src):
    pk_c = _build_child_pkg_analytics(df_c_src)
    pk_p = _build_child_pkg_analytics(df_p_src)
    cmp_lbl = prev_short_lbl

    st.markdown(
        f"<div class='section-card' style='background:#f8fafc;border:1.5px solid #cbd5e1;font-size:13px;font-weight:800;color:#334155;'>"
        f"📌 조회 <b>{c_disp}</b> · 비교 <b>{cmp_lbl}</b></div>",
        unsafe_allow_html=True
    )

    # 1. 자녀방책상 기준 침대매트 PKG율 (4칸 2x2: ①·②·③·④ 합계 100%)
    st.markdown(
        "<div class='section-card' style='background:#eff6ff;border:1.5px solid #93c5fd;border-left:6px solid #1d4ed8;'>"
        "<div style='font-size:15.5px;font-weight:900;color:#1e3a8a;'>"
        "🛏️ 1. 자녀방책상 기준 침대매트 PKG율</div></div>",
        unsafe_allow_html=True
    )

    k1_top1, k1_top2 = st.columns(2)
    with k1_top1:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#475569;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#334155;'>① 자녀방책상만의 비중</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{pk_c['jr_c1_only_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c1_only_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (자녀방책상 2개 이상 {pk_c['desk_multi_sites']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#475569;margin-top:2px;'>{cmp_lbl} {pk_p['jr_c1_only_pct']:.1f}% ({pk_p['jr_c1_only_cnt']:,}개/{pk_p['desk_sites_cnt']:,}개 현장)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with k1_top2:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#0284c7;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#0369a1;'>② 자녀방책상 + 자녀방침대 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#1d4ed8;margin:4px 0;'>{pk_c['jr_c2_bed_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c2_bed_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·침대 {pk_c['bed_multi_sites']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#1e3a8a;margin-top:2px;'>{cmp_lbl} {pk_p['jr_c2_bed_pct']:.1f}% ({pk_p['jr_c2_bed_cnt']:,}개/{pk_p['desk_sites_cnt']:,}개 현장)</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    k1_bot1, k1_bot2 = st.columns(2)
    with k1_bot1:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#15803d;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#166534;'>③ 자녀방책상 + 자녀방침대 + SS매트 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#15803d;margin:4px 0;'>{pk_c['jr_c3_bed_matt_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c3_bed_matt_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·침대 {pk_c['bed_multi_sites']:,}·SS매트 {pk_c['mss_multi_sites']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#166534;margin-top:2px;'>{cmp_lbl} {pk_p['jr_c3_bed_matt_pct']:.1f}% ({pk_p['jr_c3_bed_matt_cnt']:,}개/{pk_p['desk_sites_cnt']:,}개 현장)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with k1_bot2:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#7c3aed;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#5b21b6;'>④ 자녀방책상 + SS매트 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#6d28d9;margin:4px 0;'>{pk_c['jr_c4_matt_only_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c4_matt_only_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·SS매트 {pk_c['mss_multi_sites']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#5b21b6;margin-top:2px;'>{cmp_lbl} {pk_p['jr_c4_matt_only_pct']:.1f}% ({pk_p['jr_c4_matt_only_cnt']:,}개/{pk_p['desk_sites_cnt']:,}개 현장)</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    # ③ 현장 내 포시즌 주니어 매트 비중(포시즌 합계 + 프레시 + 에센셜)
    jr_m_cols = st.columns(3)
    with jr_m_cols[0]:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#1d4ed8;min-height:122px;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#1e3a8a;'>포시즌 합계 (③ {pk_c['c3_sites_cnt']}개 현장 내)</div>"
            f"<div style='font-size:19px;font-weight:900;color:#0f172a;margin:3px 0;'>{pk_c['c3_jr_qty']:,.0f}개 "
            f"<span style='font-size:13px;color:#1d4ed8;'>(SS매트 중 {pk_c['c3_jr_qty_pct']:.1f}% · 기타 {pk_c['c3_other_qty_pct']:.1f}%)</span></div>"
            f"<div style='font-size:12px;font-weight:800;color:#334155;'>③ 현장 중 포시즌 선택 비중 {pk_c['c3_jr_site_pct']:.1f}% · {cmp_lbl} {pk_p['c3_jr_qty']:,.0f}개 ({pk_p['c3_jr_qty_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with jr_m_cols[1]:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#15803d;min-height:122px;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#166534;'>포시즌 주니어 프레시 매트</div>"
            f"<div style='font-size:19px;font-weight:900;color:#0f172a;margin:3px 0;'>{pk_c['c3_fresh_qty']:,.0f}개 "
            f"<span style='font-size:13px;color:#15803d;'>(SS매트 중 {pk_c['c3_fresh_qty_pct']:.1f}%)</span></div>"
            f"<div style='font-size:12px;font-weight:800;color:#334155;'>③ 현장 중 {pk_c['c3_fresh_site_pct']:.1f}% · {cmp_lbl} {pk_p['c3_fresh_qty']:,.0f}개 ({pk_p['c3_fresh_qty_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with jr_m_cols[2]:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#b45309;min-height:122px;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#92400e;'>포시즌 주니어 에센셜 매트</div>"
            f"<div style='font-size:19px;font-weight:900;color:#0f172a;margin:3px 0;'>{pk_c['c3_ess_qty']:,.0f}개 "
            f"<span style='font-size:13px;color:#b45309;'>(SS매트 중 {pk_c['c3_ess_qty_pct']:.1f}%)</span></div>"
            f"<div style='font-size:12px;font-weight:800;color:#334155;'>③ 현장 중 {pk_c['c3_ess_site_pct']:.1f}% · {cmp_lbl} {pk_p['c3_ess_qty']:,.0f}개 ({pk_p['c3_ess_qty_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    # 2. 자녀방책상·침대·매트 조합 비중 (2x2: ①·②·③·④ 합계 100%)
    st.markdown(
        f"<div class='section-card' style='background:#f0fdf4;border:1.5px solid #86efac;border-left:6px solid #15803d;margin-top:12px;'>"
        f"<div style='font-size:15.5px;font-weight:900;color:#14532d;'>"
        f"🪑 2. 자녀방책상·침대·매트 조합 비중 (자녀방책상 {pk_c['desk_sites_cnt']:,}개 현장 · 합계 100.0%)</div></div>",
        unsafe_allow_html=True
    )
    s2_r1 = st.columns(2)
    with s2_r1[0]:
        st.markdown(
            f"<div class='pkg-combo-card' style='border-top-color:#475569;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#334155;'>① 자녀방책상만의 비중</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{pk_c['jr_c1_only_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c1_only_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (자녀방책상 2개 이상 {pk_c['desk_multi_sites']:,}개 현장 · {cmp_lbl} {pk_p['jr_c1_only_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with s2_r1[1]:
        st.markdown(
            f"<div class='pkg-combo-card' style='border-top-color:#1d4ed8;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#1e3a8a;'>② 자녀방책상 + 자녀방침대 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#1d4ed8;margin:4px 0;'>{pk_c['jr_c2_bed_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c2_bed_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·침대 {pk_c['bed_multi_sites']:,}개 현장 · {cmp_lbl} {pk_p['jr_c2_bed_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    s2_r2 = st.columns(2)
    with s2_r2[0]:
        st.markdown(
            f"<div class='pkg-combo-card' style='border-top-color:#15803d;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#166534;'>③ 자녀방책상 + 자녀방침대 + SS매트 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#15803d;margin:4px 0;'>{pk_c['jr_c3_bed_matt_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c3_bed_matt_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·침대 {pk_c['bed_multi_sites']:,}·SS매트 {pk_c['mss_multi_sites']:,}개 현장 · {cmp_lbl} {pk_p['jr_c3_bed_matt_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with s2_r2[1]:
        st.markdown(
            f"<div class='pkg-combo-card' style='border-top-color:#7c3aed;margin-top:8px;'>"
            f"<div style='font-size:13.5px;font-weight:900;color:#5b21b6;'>④ 자녀방책상 + SS매트 PKG율</div>"
            f"<div style='font-size:20px;font-weight:900;color:#6d28d9;margin:4px 0;'>{pk_c['jr_c4_matt_only_pct']:.1f}%</div>"
            f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{pk_c['jr_c4_matt_only_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장 (2개 이상: 책상 {pk_c['desk_multi_sites']:,}·SS매트 {pk_c['mss_multi_sites']:,}개 현장 · {cmp_lbl} {pk_p['jr_c4_matt_only_pct']:.1f}%)</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    # 3. 자녀방책상 옵션 PKG율 (조이(S2+A) 강조)
    st.markdown(
        "<div class='section-card' style='background:#fffbeb;border:1.5px solid #fcd34d;border-left:6px solid #d97706;margin-top:12px;'>"
        "<div style='font-size:15.5px;font-weight:900;color:#78350f;'>"
        "💡 3. 자녀방책상 옵션 PKG율</div></div>",
        unsafe_allow_html=True
    )
    opt_c1, opt_c2, opt_c3 = st.columns(3)
    with opt_c1:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#2563eb;background:#f8fafc;'>"
            f"<div style='font-size:14px;font-weight:900;color:#1e3a8a;'>책상조명 (판매수량 {pk_c['light_qty']:,.0f}개)</div>"
            f"<div style='background:#dbeafe;border-radius:7px;padding:6px 9px;margin:4px 0;'>"
            f"<span style='font-size:13px;font-weight:900;color:#1e3a8a;'>조이(S2+A)</span> "
            f"<span style='font-size:20px;font-weight:900;color:#1d4ed8;'>{pk_c['light_joy_pkg_pct']:.1f}%</span> "
            f"<span style='font-size:12.5px;font-weight:800;color:#0f172a;'>({pk_c['light_joy_sites_cnt']:,}개/{pk_c['joy_desk_sites_cnt']:,}개 현장)</span></div>"
            f"<div style='font-size:13px;font-weight:800;color:#334155;'>전체 자녀방책상 {pk_c['light_pkg_pct']:.1f}% ({pk_c['light_sites_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#475569;margin-top:2px;'>{cmp_lbl}: 조이 {pk_p['light_joy_pkg_pct']:.1f}% ({pk_p['light_joy_sites_cnt']:,}/{pk_p['joy_desk_sites_cnt']:,}개 현장) · 전체 {pk_p['light_pkg_pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with opt_c2:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#0d9488;background:#f8fafc;'>"
            f"<div style='font-size:14px;font-weight:900;color:#0f766e;'>일반책장 (판매수량 {pk_c['book_qty']:,.0f}개)</div>"
            f"<div style='background:#ccfbf1;border-radius:7px;padding:6px 9px;margin:4px 0;'>"
            f"<span style='font-size:13px;font-weight:900;color:#115e59;'>조이(S2+A)</span> "
            f"<span style='font-size:20px;font-weight:900;color:#0f766e;'>{pk_c['book_joy_pkg_pct']:.1f}%</span> "
            f"<span style='font-size:12.5px;font-weight:800;color:#0f172a;'>({pk_c['book_joy_sites_cnt']:,}개/{pk_c['joy_desk_sites_cnt']:,}개 현장)</span></div>"
            f"<div style='font-size:13px;font-weight:800;color:#334155;'>전체 자녀방책상 {pk_c['book_pkg_pct']:.1f}% ({pk_c['book_sites_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#475569;margin-top:2px;'>{cmp_lbl}: 조이 {pk_p['book_joy_pkg_pct']:.1f}% ({pk_p['book_joy_sites_cnt']:,}/{pk_p['joy_desk_sites_cnt']:,}개 현장) · 전체 {pk_p['book_pkg_pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with opt_c3:
        st.markdown(
            f"<div class='pkg-kpi-card' style='border-left-color:#b45309;background:#f8fafc;'>"
            f"<div style='font-size:14px;font-weight:900;color:#92400e;'>책상의자 (판매수량 {pk_c['chair_qty']:,.0f}개)</div>"
            f"<div style='background:#fef3c7;border-radius:7px;padding:6px 9px;margin:4px 0;'>"
            f"<span style='font-size:13px;font-weight:900;color:#92400e;'>조이(S2+A)</span> "
            f"<span style='font-size:20px;font-weight:900;color:#b45309;'>{pk_c['chair_joy_pkg_pct']:.1f}%</span> "
            f"<span style='font-size:12.5px;font-weight:800;color:#0f172a;'>({pk_c['chair_joy_sites_cnt']:,}개/{pk_c['joy_desk_sites_cnt']:,}개 현장)</span></div>"
            f"<div style='font-size:13px;font-weight:800;color:#334155;'>전체 자녀방책상 {pk_c['chair_pkg_pct']:.1f}% ({pk_c['chair_sites_cnt']:,}개/{pk_c['desk_sites_cnt']:,}개 현장)</div>"
            f"<div style='font-size:12px;font-weight:800;color:#475569;margin-top:2px;'>{cmp_lbl}: 조이 {pk_p['chair_joy_pkg_pct']:.1f}% ({pk_p['chair_joy_sites_cnt']:,}/{pk_p['joy_desk_sites_cnt']:,}개 현장) · 전체 {pk_p['chair_pkg_pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    # 4. 자녀방책상 옵션 조합 비중 (기타조합 세부 내역 포함)
    st.markdown(
        "<div class='section-card' style='background:#f1f5f9;border:1.5px solid #94a3b8;border-left:6px solid #0f172a;margin-top:12px;'>"
        "<div style='font-size:15.5px;font-weight:900;color:#0f172a;'>"
        "🧩 4. 자녀방책상 옵션 조합 비중</div></div>",
        unsafe_allow_html=True
    )

    p_cb_map = {name_x: (cnt_x, pct_x) for name_x, cnt_x, pct_x in pk_p['combos']}
    cb_items_c = pk_c['combos']
    for row_start in range(0, len(cb_items_c), 3):
        row_chunk = cb_items_c[row_start:row_start + 3]
        cb_cols = st.columns(3)
        for c_idx, (cb_name, cb_cnt_v, cb_pct_v) in enumerate(row_chunk):
            prev_cb_cnt, prev_cb_pct = p_cb_map.get(cb_name, (0, 0.0))
            extra_sub = (
                f"<div style='font-size:11.5px;font-weight:800;color:#1e3a8a;margin-top:4px;border-top:1px dashed #cbd5e1;padding-top:3px;'>{pk_c['other_combo_detail']}</div>"
                if cb_name == '기타조합' else ""
            )
            with cb_cols[c_idx]:
                st.markdown(
                    f"<div class='pkg-combo-card'>"
                    f"<div style='font-size:13.5px;font-weight:900;color:#0f172a;'>{cb_name}</div>"
                    f"<div style='font-size:19px;font-weight:900;color:#1d4ed8;margin:4px 0;'>{cb_pct_v:.1f}%</div>"
                    f"<div style='font-size:12.5px;font-weight:800;color:#334155;'>{cb_cnt_v:,}개/{pk_c['desk_sites_cnt']:,}개 현장 ({cmp_lbl} {prev_cb_pct:.1f}% · {prev_cb_cnt:,}개/{pk_p['desk_sites_cnt']:,}개 현장)</div>"
                    f"{extra_sub}</div>",
                    unsafe_allow_html=True
                )

    # 가장 하단부: 침대 모델별 수량 & 매트리스 종류·상세
    bm_tbl = pk_c['bed_models']
    if not bm_tbl.empty:
        st.markdown("<div style='font-size:14.5px;font-weight:900;color:#0f172a;margin:14px 0 4px 2px;'>📋 침대 모델별 수량</div>", unsafe_allow_html=True)
        th_b = [
            "<div class='vdt-table-container' style='max-height:36vh;'><table class='wow-table'><thead>",
            "<tr style='background:#1e3a8a;color:white;'>"
            "<th style='width:40%;'>침대 모델명</th>"
            "<th style='width:30%;'>세트수량</th>"
            "<th style='width:30%;'>계약액(천원)</th></tr></thead><tbody>"
        ]
        for _, rb_row in bm_tbl.iterrows():
            th_b.append(
                f"<tr>"
                f"<td style='text-align:left;padding:5px 8px;color:#0f172a;'>{rb_row['모델명']}</td>"
                f"<td style='text-align:center;color:#1d4ed8;'>{float(rb_row['세트수량']):,.0f}개</td>"
                f"<td style='text-align:right;padding-right:8px;color:#0f172a;'>{float(rb_row['계약액']):,.0f}</td>"
                f"</tr>"
            )
        th_b.append("</tbody></table></div>")
        st.markdown("".join(th_b), unsafe_allow_html=True)

    ss_kinds_df = pk_c['ss_matt_kinds']
    ss_det_df = pk_c['ss_matt_details']
    if not ss_kinds_df.empty:
        kind_opts = ['전체 SS매트리스'] + ss_kinds_df['매트리스종류'].tolist()
        if st.session_state.get('pkg_ss_kind_sel') not in kind_opts:
            st.session_state['pkg_ss_kind_sel'] = '전체 SS매트리스'

        sel_cols = st.columns([4.2, 7.8])
        with sel_cols[0]:
            st.markdown("<div style='font-size:13.5px;font-weight:900;color:#1e3a8a;margin:8px 0 3px 0;'>매트리스 종류</div>", unsafe_allow_html=True)
            sel_kind = st.selectbox("매트리스 종류", kind_opts, key="pkg_ss_kind_sel", label_visibility="collapsed")

        show_det = ss_det_df if sel_kind == '전체 SS매트리스' else ss_det_df[ss_det_df['매트리스종류'] == sel_kind]
        if not show_det.empty:
            st.markdown("<div style='font-size:14px;font-weight:900;color:#0f172a;margin:8px 0 3px 2px;'>매트리스 상세</div>", unsafe_allow_html=True)
            th_d = [
                "<div class='vdt-table-container' style='max-height:36vh;'><table class='wow-table'><thead>",
                "<tr style='background:#334155;color:white;'>"
                "<th style='width:20%;'>매트리스 종류</th>"
                "<th style='width:26%;'>세트모델명</th>"
                "<th style='width:32%;'>상품명</th>"
                "<th style='width:11%;'>수량</th>"
                "<th style='width:11%;'>계약액</th></tr></thead><tbody>"
            ]
            for _, rd_row in show_det.head(50).iterrows():
                th_d.append(
                    f"<tr>"
                    f"<td style='text-align:left;padding:4px 7px;color:#0f172a;'>{rd_row['매트리스종류']}</td>"
                    f"<td style='text-align:left;padding:4px 7px;color:#1e3a8a;'>{rd_row['세트모델명']}</td>"
                    f"<td style='text-align:left;padding:4px 7px;color:#0f172a;'>{rd_row['상품명']}</td>"
                    f"<td style='text-align:center;color:#1d4ed8;'>{float(rd_row['수량']):,.0f}개</td>"
                    f"<td style='text-align:right;padding-right:6px;color:#0f172a;'>{float(rd_row['계약액']):,.0f}</td>"
                    f"</tr>"
                )
            th_d.append("</tbody></table></div>")
            st.markdown("".join(th_d), unsafe_allow_html=True)


def _render_top5_emp_card(title_lbl, items_list, accent_col):
    if not items_list:
        body_html = "<div style='font-size:13px;color:#64748b;padding:8px 0;'>해당 실적 없음</div>"
    else:
        lines = []
        for rank_i, line_txt in enumerate(items_list, start=1):
            badge_bg = "#fef08a" if rank_i == 1 else "#f1f5f9"
            lines.append(
                f"<div style='display:flex;align-items:center;justify-content:space-between;gap:6px;"
                f"background:{badge_bg};border-radius:6px;padding:6px 9px;margin-top:5px;font-size:13px;font-weight:900;color:#0f172a;'>"
                f"<span><b>{rank_i}등</b> · {line_txt[0]}</span>"
                f"<span style='color:{accent_col};white-space:nowrap;'>{line_txt[1]}</span></div>"
            )
        body_html = "".join(lines)

    st.markdown(
        f"<div class='rank-card' style='border-top-color:{accent_col};'>"
        f"<div style='font-size:14px;font-weight:900;color:#0f172a;margin-bottom:4px;'>{title_lbl}</div>"
        f"{body_html}</div>",
        unsafe_allow_html=True
    )


if dc1 == '학생방':
    if cur_emp == '전체 영업사원명':
        jr_all_emp = f_curr[f_curr['room_raw'].astype(str).str.strip() == '자녀방'].copy() if not f_curr.empty else _empty_prod_df()
        jr_all_emp = jr_all_emp[
            jr_all_emp['emp_name'].notna()
            & (jr_all_emp['emp_name'] != '')
            & (jr_all_emp['emp_name'] != '미상')
            & (~jr_all_emp['emp_name'].isin(EXCLUDED_HCS))
        ].copy()

        def _fmt_emp_with_store(df_sub_emp):
            if df_sub_emp is None or df_sub_emp.empty:
                return pd.Series([], dtype=str)
            st_map = (
                df_sub_emp.groupby('emp_name')['store_name']
                .agg(lambda s: " / ".join(sorted({str(x).strip() for x in s if str(x).strip() and str(x).strip() != '미분류'})))
            )
            return df_sub_emp['emp_name'].map(
                lambda nm: f"{nm} <span style='font-size:11.5px;color:#475569;'>({st_map.get(nm, '')})</span>" if st_map.get(nm, '') else nm
            )

        def _top5_by_metric(df_r, sort_by='val'):
            if df_r is None or df_r.empty:
                return []
            tmp_r = df_r.copy()
            tmp_r['emp_disp'] = _fmt_emp_with_store(tmp_r)
            g_emp = (
                tmp_r.groupby('emp_disp', as_index=False)
                .agg(val=('val_k', 'sum'), qty=('raw_sq', 'sum'))
            )
            if sort_by == 'qty':
                g_emp = g_emp.sort_values(['qty', 'val'], ascending=[False, False]).head(5)
                return [(r['emp_disp'], f"{r['qty']:,.0f}세트 ({r['val']:,.0f})") for _, r in g_emp.iterrows()]
            g_emp = g_emp.sort_values(['val', 'qty'], ascending=[False, False]).head(5)
            return [(r['emp_disp'], f"{r['val']:,.0f} ({r['qty']:,.0f}세트)") for _, r in g_emp.iterrows()]

        top5_jr_all = _top5_by_metric(jr_all_emp, sort_by='val')

        jr_desk_base = jr_all_emp[
            jr_all_emp['igrp_raw'].astype(str).str.contains('책상', na=False)
            & (~jr_all_emp['igrp_raw'].astype(str).str.contains('의자', na=False))
            & (~jr_all_emp['pname_raw'].astype(str).str.contains('보조책상', na=False))
        ]
        top5_joy_s2 = _top5_by_metric(jr_desk_base[jr_desk_base['mgrp_raw'].astype(str).str.strip() == '조이 S2'], sort_by='qty')
        top5_joy_a = _top5_by_metric(jr_desk_base[jr_desk_base['mgrp_raw'].astype(str).str.strip() == '조이A'], sort_by='qty')

        cp_jip_df = f_curr[f_curr['coupon_tag'] == '조이책상+집중팩할인'].copy() if not f_curr.empty else _empty_prod_df()
        cp_jip_df = cp_jip_df[
            cp_jip_df['emp_name'].notna()
            & (cp_jip_df['emp_name'] != '')
            & (cp_jip_df['emp_name'] != '미상')
            & (~cp_jip_df['emp_name'].isin(EXCLUDED_HCS))
        ].copy()
        top5_jip_emp = []
        if not cp_jip_df.empty:
            valid_jip_okeys = set()
            for ok, g_ok in cp_jip_df.groupby('order_key'):
                p_col = g_ok['pname_raw'].astype(str)
                sq_col = pd.to_numeric(g_ok['sale_qty'], errors='coerce').fillna(0.0)
                qh = float(sq_col[p_col.str.contains('거치대', na=False)].sum()) if p_col.str.contains('거치대', na=False).any() else 0.0
                qa = float(sq_col[p_col.str.contains(r'책상장\s*ACC', regex=True, na=False)].sum()) if p_col.str.contains(r'책상장\s*ACC', regex=True, na=False).any() else 0.0
                ql = float(sq_col[p_col.str.contains('책상조명', na=False)].sum()) if p_col.str.contains('책상조명', na=False).any() else 0.0
                if qh >= 1 and qa >= 1 and ql >= 1:
                    valid_jip_okeys.add(ok)
            v_df = cp_jip_df[cp_jip_df['order_key'].isin(valid_jip_okeys)].copy()
            if not v_df.empty:
                v_df['emp_disp'] = _fmt_emp_with_store(v_df)
                c_emp = (
                    v_df.groupby('emp_disp', as_index=False)['order_key']
                    .nunique()
                    .rename(columns={'order_key': 'cnt'})
                    .sort_values('cnt', ascending=False)
                    .head(5)
                )
                top5_jip_emp = [(r['emp_disp'], f"{int(r['cnt'])}건") for _, r in c_emp.iterrows()]

        st.markdown(
            "<div style='font-size:15px;font-weight:900;color:#0f172a;margin:10px 0 6px 2px;'>"
            "🏆 학생방 1~5등</div>",
            unsafe_allow_html=True
        )
        rk_c1, rk_c2, rk_c3, rk_c4 = st.columns(4)
        with rk_c1:
            _render_top5_emp_card("자녀방 계약액 1~5등", top5_jr_all, "#0f172a")
        with rk_c2:
            _render_top5_emp_card("조이S2 수량 1~5등", top5_joy_s2, "#1d4ed8")
        with rk_c3:
            _render_top5_emp_card("조이A 수량 1~5등", top5_joy_a, "#15803d")
        with rk_c4:
            _render_top5_emp_card("조이책상+집중팩 쿠폰 1~5등", top5_jip_emp, "#b45309")

    def _calc_coupon_summary(df_sub):
        if df_sub is None or df_sub.empty:
            return 0.0, 0.0, 0.0, {}
        jd_df = df_sub[df_sub['is_joy_desk'].astype(bool)]
        joy_base_cnt = float(jd_df['qty_cnt'].sum()) if not jd_df.empty else 0.0
        if joy_base_cnt <= 0 and not jd_df.empty:
            joy_base_cnt = float(jd_df['order_key'].nunique())

        s2_base_cnt = float(jd_df[jd_df['mgrp_raw'].astype(str).str.strip() == '조이 S2']['qty_cnt'].sum()) if not jd_df.empty else 0.0
        sa_base_cnt = float(jd_df[jd_df['mgrp_raw'].astype(str).str.strip() == '조이A']['qty_cnt'].sum()) if not jd_df.empty else 0.0

        res = {}

        c2_jd = jd_df[jd_df['coupon_tag'] == '조이책상할인']
        c2_tot_q = float(c2_jd['qty_cnt'].sum()) if not c2_jd.empty else 0.0
        c2_s2_q = float(c2_jd[c2_jd['mgrp_raw'].astype(str).str.strip() == '조이 S2']['qty_cnt'].sum()) if not c2_jd.empty else 0.0
        c2_sa_q = float(c2_jd[c2_jd['mgrp_raw'].astype(str).str.strip() == '조이A']['qty_cnt'].sum()) if not c2_jd.empty else 0.0
        c2_pct = (c2_tot_q / joy_base_cnt * 100.0) if joy_base_cnt > 0 else 0.0
        c2_site_q = c2_jd.groupby('site_no')['qty_cnt'].sum() if not c2_jd.empty else pd.Series(dtype=float)
        c2_multi_sites = int((c2_site_q >= 2).sum()) if not c2_site_q.empty else 0
        res['조이책상할인'] = {
            'cnt': int(round(c2_tot_q)),
            's2_cnt': int(round(c2_s2_q)),
            'sa_cnt': int(round(c2_sa_q)),
            'pct': c2_pct,
            'multi_sets': 0,
            'multi_sites': c2_multi_sites
        }

        for t_name in ['조이책상+집중팩할인', '집중팩+의자할인', '조이책상+집중팩+단품할인']:
            sub_t = df_sub[df_sub['coupon_tag'] == t_name]
            if sub_t.empty:
                res[t_name] = {'cnt': 0, 'pct': 0.0, 'multi_sets': 0, 'multi_sites': 0}
                continue

            if t_name == '조이책상+집중팩할인':
                ok_cnt = 0
                multi_2plus = 0
                for ok, g_ok in sub_t.groupby('order_key'):
                    p_col = g_ok['pname_raw'].astype(str)
                    sq_col = pd.to_numeric(g_ok['sale_qty'], errors='coerce').fillna(0.0)

                    m_holder = p_col.str.contains('거치대', na=False)
                    m_acc = p_col.str.contains(r'책상장\s*ACC', regex=True, na=False)
                    m_light = p_col.str.contains('책상조명', na=False)

                    q_holder = float(sq_col[m_holder].sum()) if m_holder.any() else 0.0
                    q_acc = float(sq_col[m_acc].sum()) if m_acc.any() else 0.0
                    q_light = float(sq_col[m_light].sum()) if m_light.any() else 0.0

                    if q_holder >= 1 and q_acc >= 1 and q_light >= 1:
                        ok_cnt += 1
                        if min(q_holder, q_acc, q_light) >= 2:
                            multi_2plus += 1
            else:
                ok_cnt = int(sub_t['order_key'].nunique())
                multi_2plus = 0

            pct_val = (ok_cnt / joy_base_cnt * 100.0) if joy_base_cnt > 0 else 0.0
            res[t_name] = {'cnt': ok_cnt, 'pct': pct_val, 'multi_sets': multi_2plus, 'multi_sites': 0}
        return joy_base_cnt, s2_base_cnt, sa_base_cnt, res

    jb_c, s2_c, sa_c, cp_c = _calc_coupon_summary(f_curr)
    jb_p, s2_p, sa_p, cp_p = _calc_coupon_summary(f_prev)

    st.markdown(
        "<div class='section-card' style='background:#fffbeb;border:1.5px solid #f59e0b;border-left:6px solid #d97706;margin-top:10px;margin-bottom:6px;'>"
        "<div style='font-size:15.5px;font-weight:900;color:#78350f;'>"
        "🎟️ 조이 쿠폰 체크</div>"
        "</div>",
        unsafe_allow_html=True
    )

    c2_i = cp_c.get('조이책상할인', {'cnt': 0, 's2_cnt': 0, 'sa_cnt': 0, 'pct': 0.0, 'multi_sites': 0})
    jip_i = cp_c.get('조이책상+집중팩할인', {'cnt': 0, 'pct': 0.0, 'multi_sets': 0})
    chr_i = cp_c.get('집중팩+의자할인', {'cnt': 0, 'pct': 0.0, 'multi_sets': 0})
    add_i = cp_c.get('조이책상+집중팩+단품할인', {'cnt': 0, 'pct': 0.0, 'multi_sets': 0})

    coupon_card_style = (
        "background:#fffbeb;border:1.5px solid #f59e0b;border-left:5px solid #d97706;"
        "border-radius:10px;padding:12px 14px;min-height:132px;height:100%;"
        "display:flex;flex-direction:column;justify-content:space-between;"
        "box-shadow:0 2px 6px rgba(120,53,15,0.08);"
    )

    cc1, cc2, cc3, cc4 = st.columns(4)
    with cc1:
        st.markdown(
            f"<div style='{coupon_card_style}'>"
            f"<div style='font-size:14px;font-weight:900;color:#78350f;'>조이책상할인</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{c2_i['cnt']}개</div>"
            f"<div style='font-size:13px;font-weight:900;color:#1e3a8a;'>조이S2 {c2_i['s2_cnt']}개 · 조이A {c2_i['sa_cnt']}개</div>"
            f"<div style='font-size:12px;font-weight:900;color:#c2410c;'>(1현장 2개 이상 계약 포함 · {c2_i.get('multi_sites', 0)}개 현장)</div>"
            f"<div style='font-size:13px;font-weight:900;color:#b91c1c;margin-top:2px;'>전체 자녀방 책상 比 사용률 {c2_i['pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with cc2:
        total_jip_cnt = int(jip_i['cnt']) + int(jip_i['multi_sets'])
        m_txt = (
            f"<div style='font-size:13px;font-weight:900;color:#c2410c;'>"
            f"(2set {jip_i['multi_sets']}개 현장 · 집중팩 총계약 {total_jip_cnt}건)</div>"
            if jip_i['multi_sets'] > 0
            else "<div style='font-size:13px;color:transparent;'>-</div>"
        )
        st.markdown(
            f"<div style='{coupon_card_style}'>"
            f"<div style='font-size:14px;font-weight:900;color:#78350f;'>조이책상+집중팩할인</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{jip_i['cnt']}개</div>"
            f"{m_txt}"
            f"<div style='font-size:13px;font-weight:900;color:#b91c1c;margin-top:4px;'>책상 계약 比 사용률 {jip_i['pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with cc3:
        st.markdown(
            f"<div style='{coupon_card_style}'>"
            f"<div style='font-size:14px;font-weight:900;color:#78350f;'>집중팩+의자할인</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{chr_i['cnt']}개</div>"
            f"<div style='font-size:13px;color:transparent;'>-</div>"
            f"<div style='font-size:13px;font-weight:900;color:#b91c1c;margin-top:4px;'>책상 계약 比 사용률 {chr_i['pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    with cc4:
        st.markdown(
            f"<div style='{coupon_card_style}'>"
            f"<div style='font-size:14px;font-weight:900;color:#78350f;'>조이책상+집중팩+단품할인</div>"
            f"<div style='font-size:20px;font-weight:900;color:#0f172a;margin:4px 0;'>{add_i['cnt']}개</div>"
            f"<div style='font-size:13px;color:transparent;'>-</div>"
            f"<div style='font-size:13px;font-weight:900;color:#b91c1c;margin-top:4px;'>책상 계약 比 사용률 {add_i['pct']:.1f}%</div>"
            f"</div>",
            unsafe_allow_html=True
        )

    if is_wk_view:
        w_cn = p_sc.split("(")[0].replace("▪️", "").strip()
        w_pn = p_sp.split("(")[0].replace("▪️", "").strip()

        def _wk_diff_badge(cur_val, prev_val, unit="개"):
            d_v = cur_val - prev_val
            if abs(d_v) < 0.05:
                return "<span style='color:#475569;font-weight:900;'>(전주 比 -)</span>"
            pct_t = f" ({d_v/abs(prev_val)*100:+.0f}%)" if prev_val > 0 else ""
            if d_v > 0:
                return f"<span style='color:#dc2626;font-weight:900;'>(전주 比 +{d_v:,.0f}{unit}{pct_t} ▲)</span>"
            return f"<span style='color:#2563eb;font-weight:900;'>(전주 比 {d_v:,.0f}{unit}{pct_t} ▼)</span>"

        st.markdown(
            f"<div style='font-size:15px;font-weight:900;color:#1e3a8a;margin:10px 0 6px 2px;'>"
            f"📌 주간 비교 ({w_cn} vs {w_pn})</div>",
            unsafe_allow_html=True
        )
        wk_s1, wk_s2 = st.columns(2)
        with wk_s1:
            st.markdown(
                f"<div class='wk-sector-card'>"
                f"<div style='font-size:14px;font-weight:900;color:#1e3a8a;margin-bottom:6px;'>📘 조이 책상 주간 비교</div>"
                f"<div style='font-size:13.5px;color:#0f172a;line-height:1.7;font-weight:800;'>"
                f"• <b>조이 책상(S2+A)</b>: {w_cn} <b>{jb_c:,.0f}개</b> vs {w_pn} <b>{jb_p:,.0f}개</b> {_wk_diff_badge(jb_c, jb_p, '개')}<br>"
                f"• <b>조이 S2</b>: {w_cn} <b>{s2_c:,.0f}개</b> vs {w_pn} <b>{s2_p:,.0f}개</b> {_wk_diff_badge(s2_c, s2_p, '개')}<br>"
                f"• <b>조이A</b>: {w_cn} <b>{sa_c:,.0f}개</b> vs {w_pn} <b>{sa_p:,.0f}개</b> {_wk_diff_badge(sa_c, sa_p, '개')}"
                f"</div></div>",
                unsafe_allow_html=True
            )
        with wk_s2:
            c2_p_cnt = cp_p.get('조이책상할인', {}).get('cnt', 0)
            jip_p_cnt = cp_p.get('조이책상+집중팩할인', {}).get('cnt', 0)
            st.markdown(
                f"<div class='wk-sector-card'>"
                f"<div style='font-size:14px;font-weight:900;color:#1e3a8a;margin-bottom:6px;'>🎟️ 조이 쿠폰 주간 비교</div>"
                f"<div style='font-size:13.5px;color:#0f172a;line-height:1.7;font-weight:800;'>"
                f"• <b>조이책상할인</b>: {w_cn} <b>{c2_i['cnt']}개</b> vs {w_pn} <b>{c2_p_cnt}개</b> {_wk_diff_badge(c2_i['cnt'], c2_p_cnt, '개')}<br>"
                f"• <b>조이책상+집중팩할인</b>: {w_cn} <b>{jip_i['cnt']}개</b> vs {w_pn} <b>{jip_p_cnt}개</b> {_wk_diff_badge(jip_i['cnt'], jip_p_cnt, '개')}"
                f"</div></div>",
                unsafe_allow_html=True
            )

    tab_std, tab_joy, tab_pkg = st.tabs([
        "📊 학생방 요약 비교표",
        "🧩 조이S2·조이A 세분화",
        "📦 자녀방 PKG·조합 분석"
    ])
    with tab_std:
        _render_standard_chart_and_table()
    with tab_joy:
        s2_df_c, sa_df_c, s2_tv_c, sa_tv_c, s2_tbl_c, sa_tbl_c = _build_joy_detail_breakdown(f_curr)
        s2_df_p, sa_df_p, s2_tv_p, sa_tv_p, s2_tbl_p, sa_tbl_p = _build_joy_detail_breakdown(f_prev)

        s2_q_c = float(s2_df_c['raw_sq'].sum()) if not s2_df_c.empty else 0.0
        sa_q_c = float(sa_df_c['raw_sq'].sum()) if not sa_df_c.empty else 0.0
        s2_q_p = float(s2_df_p['raw_sq'].sum()) if not s2_df_p.empty else 0.0
        sa_q_p = float(sa_df_p['raw_sq'].sum()) if not sa_df_p.empty else 0.0

        s2_diff_lbl, s2_diff_c = _amt_compare_badge(s2_tv_c, s2_tv_p)
        sa_diff_lbl, sa_diff_c = _amt_compare_badge(sa_tv_c, sa_tv_p)

        k1, k2 = st.columns(2)
        with k1:
            st.markdown(
                f"<div class='section-card' style='background:#dbeafe;border:1.5px solid #93c5fd;border-left:6px solid #1d4ed8;'>"
                f"<div style='font-size:13.5px;font-weight:900;color:#1e3a8a;'>조이S2 책상 ({c_disp} · 비교 {prev_short_lbl}: {s2_q_p:,.0f}개/{s2_tv_p:,.0f})</div>"
                f"<div style='font-size:18px;font-weight:900;color:#0f172a;margin-top:4px;'>{s2_q_c:,.0f}개 · <span style='color:#1d4ed8;'>{s2_tv_c:,.0f}</span> "
                f"<span style='font-size:13px;color:{s2_diff_c};'>({s2_diff_lbl})</span></div></div>",
                unsafe_allow_html=True
            )
        with k2:
            st.markdown(
                f"<div class='section-card' style='background:#dcfce7;border:1.5px solid #86efac;border-left:6px solid #16a34a;'>"
                f"<div style='font-size:13.5px;font-weight:900;color:#166534;'>조이A 책상 ({c_disp} · 비교 {prev_short_lbl}: {sa_q_p:,.0f}개/{sa_tv_p:,.0f})</div>"
                f"<div style='font-size:18px;font-weight:900;color:#0f172a;margin-top:4px;'>{sa_q_c:,.0f}개 · <span style='color:#15803d;'>{sa_tv_c:,.0f}</span> "
                f"<span style='font-size:13px;color:{sa_diff_c};'>({sa_diff_lbl})</span></div></div>",
                unsafe_allow_html=True
            )

        sub_c1, sub_c2 = st.columns(2)
        with sub_c1:
            _render_joy_compare_table(s2_tbl_c, s2_tbl_p, "📘 조이S2 세분화 (S2 전체 계약액 대비)", "#1e3a8a")
        with sub_c2:
            _render_joy_compare_table(sa_tbl_c, sa_tbl_p, "📗 조이A 세분화 (A 전체 계약액 대비)", "#166534")

        p_pct_lookup = {}
        if not s2_tbl_p.empty:
            for _, r_p2 in s2_tbl_p[~s2_tbl_p['구분'].str.endswith('전체')].iterrows():
                p_pct_lookup[f"S2 · {r_p2['구분'].replace('└ ', '')}"] = float(r_p2['상위모델_계약액_비중'])
        if not sa_tbl_p.empty:
            for _, r_p1 in sa_tbl_p[~sa_tbl_p['구분'].str.endswith('전체')].iterrows():
                p_pct_lookup[f"A · {r_p1['구분'].replace('└ ', '')}"] = float(r_p1['상위모델_계약액_비중'])

        chart_items = []
        if not s2_tbl_c.empty:
            for _, r_s2 in s2_tbl_c[~s2_tbl_c['구분'].str.endswith('전체')].iterrows():
                lbl_k = f"S2 · {r_s2['구분'].replace('└ ', '')}"
                chart_items.append((lbl_k, float(r_s2['상위모델_계약액_비중']), p_pct_lookup.get(lbl_k, 0.0), float(r_s2['계약액'])))
        if not sa_tbl_c.empty:
            for _, r_sa in sa_tbl_c[~sa_tbl_c['구분'].str.endswith('전체')].iterrows():
                lbl_k = f"A · {r_sa['구분'].replace('└ ', '')}"
                chart_items.append((lbl_k, float(r_sa['상위모델_계약액_비중']), p_pct_lookup.get(lbl_k, 0.0), float(r_sa['계약액'])))

        if chart_items:
            c_df = pd.DataFrame(chart_items, columns=['lbl', 'c_pct', 'p_pct', 'c_amt']).iloc[::-1]
            fig_joy = go.Figure()
            fig_joy.add_trace(go.Bar(
                name=f"{prev_short_lbl}",
                y=[f"<b>{x}</b>" for x in c_df['lbl']],
                x=c_df['p_pct'],
                orientation='h',
                marker_color='#94a3b8',
                text=[f"<b>{p:.1f}%</b>" for p in c_df['p_pct']],
                textposition='outside',
                cliponaxis=False,
                textfont=dict(size=12, color='#334155')
            ))
            fig_joy.add_trace(go.Bar(
                name=f"조회 ({c_disp})",
                y=[f"<b>{x}</b>" for x in c_df['lbl']],
                x=c_df['c_pct'],
                orientation='h',
                marker_color='#2563eb',
                text=[f"<b>{p:.1f}%</b> ({a:,.0f})" for p, a in zip(c_df['c_pct'], c_df['c_amt'])],
                textposition='outside',
                cliponaxis=False,
                textfont=dict(size=12.5, color='#0f172a')
            ))
            max_pct_x = max(float(c_df['c_pct'].max()), float(c_df['p_pct'].max()), 10.0)
            fig_joy.update_layout(
                title=dict(text="<b>조이S2 · 조이A 세분화 계약액 비중 (%)</b>", font=dict(size=15, color='#0f172a')),
                barmode='group',
                bargap=0.22,
                bargroupgap=0.08,
                height=max(360, 110 + len(c_df) * 48),
                margin=dict(l=15, r=170, t=55, b=28),
                plot_bgcolor='white',
                legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1, font=dict(size=12)),
                xaxis=dict(range=[0, max_pct_x * 1.45], ticksuffix="%", gridcolor='#f1f5f9', tickfont=dict(size=11.5)),
                yaxis=dict(tickfont=dict(size=13, color='#0f172a'))
            )
            st.plotly_chart(fig_joy, use_container_width=True)
    with tab_pkg:
        _render_child_pkg_tab(f_curr, f_prev)
else:
    _render_standard_chart_and_table()

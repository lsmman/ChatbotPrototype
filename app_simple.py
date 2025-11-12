# -*- coding: utf-8 -*-
"""
COSWORD - 실무 용어집 학습 챗봇 (간소화 버전)
최종 디자인에 맞춘 UI
"""

import io
import re
import difflib
import unicodedata
import pandas as pd
import gradio as gr
from jamo import h2j, j2hcj

# ===== 전역 변수 =====
term_index = {}
df_std = None
CATEGORIES = []
ALL_TERMS = []

# ===== 유틸리티 함수 =====
def _safe_str(x):
    """원문 보존을 위해 변형/트림하지 않음. NaN만 빈문자로."""
    return "" if pd.isna(x) else str(x)

def normalize_search_key(s: str) -> str:
    """검색 키 정규화"""
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    s = re.sub(r"[\s\-_/.'`'""™®·•]+", "", s)
    return s

def hangul_to_english(text: str) -> str:
    """한글을 영어 발음으로 변환"""
    direct_map = {
        '코인': 'coin', '에어': 'air', '케이스': 'case',
        '카피': 'copy', '클라우드': 'cloud', '데이터': 'data',
    }
    
    text_lower = text.lower().strip()
    if text_lower in direct_map:
        return direct_map[text_lower]
    
    chosung_map = ['g', 'kk', 'n', 'd', 'tt', 'r', 'm', 'b', 'pp', 's', 'ss', '', 'j', 'jj', 'ch', 'c', 't', 'p', 'h']
    jungsung_map = ['a', 'ae', 'ya', 'yae', 'eo', 'e', 'yeo', 'ye', 'o', 'wa', 'wae', 'oe', 'yo', 'u', 'wo', 'we', 'wi', 'yu', 'eu', 'ui', 'i']
    jongsung_map = ['', 'k', 'k', 'k', 'n', 'n', 'n', 't', 'l', 'k', 'm', 'p', 'l', 't', 'p', 'l', 'm', 'p', 'p', 't', 't', 'ng', 't', 't', 'k', 't', 'p', 't']
    
    result = []
    try:
        for char in text:
            if '가' <= char <= '힣':
                code = ord(char) - 0xAC00
                cho_idx = code // (21 * 28)
                jung_idx = (code % (21 * 28)) // 28
                jong_idx = code % 28
                
                result.append(chosung_map[cho_idx])
                result.append(jungsung_map[jung_idx])
                result.append(jongsung_map[jong_idx])
            elif char.isalnum():
                result.append(char.lower())
    except:
        return text.lower()
    
    return ''.join(result)

def _add_entry(term, desc, cat=None):
    """용어사전 인덱스에 항목 추가"""
    if not term or not desc:
        return
    k = normalize_search_key(term)
    term_index.setdefault(k, []).append({
        "term": term,
        "desc": desc,
        "cat":  cat or ""
    })

# ===== 엑셀 파일 처리 =====
def load_excel_file(file_path):
    """엑셀 파일을 읽어 용어 데이터베이스 구축"""
    global term_index, df_std, CATEGORIES, ALL_TERMS
    
    try:
        if isinstance(file_path, str):
            with open(file_path, 'rb') as f:
                excel_bytes = io.BytesIO(f.read())
        else:
            with open(file_path.path, 'rb') as f:
                excel_bytes = io.BytesIO(f.read())
        
        term_index = {}
        xls = pd.ExcelFile(excel_bytes)
        
        for sheet in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet, header=None, dtype=str)
            df = df.where(pd.notnull(df), "")
            
            if df.shape[1] >= 3:
                for _, row in df.iterrows():
                    cat = _safe_str(row.iloc[0])
                    term = _safe_str(row.iloc[1])
                    desc = _safe_str(row.iloc[2])
                    if term and desc and len(desc) > 10:
                        _add_entry(term, desc, cat)
        
        if not term_index:
            return False
        
        all_data = []
        for entries in term_index.values():
            for e in entries:
                all_data.append({
                    "분류": e["cat"],
                    "용어": e["term"],
                    "설명": e["desc"]
                })
        
        df_std = pd.DataFrame(all_data)
        CATEGORIES = sorted([c for c in df_std["분류"].unique() if str(c).strip()])
        ALL_TERMS = sorted(df_std["용어"].unique().tolist())
        
        return True
        
    except Exception as e:
        print(f"Error loading Excel: {e}")
        return False

# ===== 검색 함수 =====
def extract_term_from_question(query):
    """자연어 질문에서 핵심 용어 추출"""
    patterns = [
        r'(.+?)(?:가|이)\s*뭐야',
        r'(.+?)(?:가|이)\s*무슨\s*뜻',
        r'(.+?)\s*설명해',
        r'(.+?)\s*알려줘',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, query, re.IGNORECASE)
        if match:
            term = match.group(1).strip()
            term = re.sub(r'\s*(이|가|을|를|은|는)$', '', term)
            return term
    
    return query

def search_term(query):
    """용어 검색"""
    if not term_index:
        return "❌ 데이터를 로드하지 못했습니다."
    
    if not query or not query.strip():
        return ""
    
    original_query = query.strip()
    q = extract_term_from_question(original_query)
    q_key = normalize_search_key(q)
    
    # 정확 일치
    if q_key in term_index:
        entries = term_index[q_key]
        entry = entries[0]
        return entry['desc']
    
    # 한글→영어 변환
    has_hangul = any('가' <= c <= '힣' for c in q)
    if has_hangul:
        romanized = hangul_to_english(q)
        romanized_key = normalize_search_key(romanized)
        
        if romanized_key in term_index:
            entries = term_index[romanized_key]
            entry = entries[0]
            return entry['desc']
    
    # 유사 용어 제안
    all_keys = list(term_index.keys())
    matches = difflib.get_close_matches(q_key, all_keys, n=3, cutoff=0.6)
    
    if matches:
        suggestions = []
        for mk in matches[:3]:
            suggestions.append(term_index[mk][0]['term'])
        return f"❓ '{q}'를 찾을 수 없습니다.\n\n혹시 이런 용어를 찾으시나요?\n" + "\n".join(f"• {s}" for s in suggestions)
    
    return f"❌ '{q}'에 대한 정보를 찾을 수 없습니다."

# ===== CSS 스타일 =====
CSS = """
/* 전체 배경 */
.gradio-container {
    background: linear-gradient(135deg, #FFF1F2 0%, #F3E8FF 100%) !important;
    font-family: 'Segoe UI', sans-serif !important;
}

/* 사이드바 */
.sidebar {
    background: white !important;
    border-radius: 24px !important;
    padding: 24px !important;
    box-shadow: 0 4px 6px rgba(0,0,0,0.05) !important;
}

/* 로고 */
.sidebar-logo img {
    width: 280px !important;
    object-fit: contain !important;
    margin-bottom: 16px !important;
}

/* New Chat 버튼 (검은색 둥근 버튼) */
.new-chat-btn {
    background: #000000 !important;
    color: white !important;
    border-radius: 32px !important;
    padding: 14px 24px !important;
    font-size: 15px !important;
    font-weight: 600 !important;
    border: none !important;
    margin-bottom: 24px !important;
    width: 100% !important;
}

.new-chat-btn:hover {
    background: #1a1a1a !important;
}

/* 학습하기 버튼들 */
.learn-btn {
    background: white !important;
    border: 2px solid #e5e7eb !important;
    border-radius: 16px !important;
    padding: 16px !important;
    margin-bottom: 12px !important;
    text-align: left !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    display: flex !important;
    align-items: center !important;
    gap: 12px !important;
}

.learn-btn:hover {
    border-color: #EF4444 !important;
    background: #FEF2F2 !important;
}

/* 메인 영역 */
.main-area {
    background: transparent !important;
}

/* 입력창 */
.chat-input input {
    border-radius: 24px !important;
    border: 2px solid #e5e7eb !important;
    padding: 16px 24px !important;
    font-size: 15px !important;
    background: white !important;
}

.chat-input input:focus {
    border-color: #EF4444 !important;
    box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.1) !important;
}

/* 전송 버튼 */
button[variant="primary"] {
    background: #EF4444 !important;
    border-radius: 50% !important;
    width: 48px !important;
    height: 48px !important;
    padding: 0 !important;
}

/* 북마크 버튼 */
.bookmark-btn {
    background: #000000 !important;
    color: white !important;
    border-radius: 12px !important;
    padding: 12px 16px !important;
    font-size: 18px !important;
}

.bookmark-btn:hover {
    background: #1a1a1a !important;
}

/* 챗봇 */
.chatbot {
    border-radius: 16px !important;
    background: white !important;
    padding: 16px !important;
}
"""

# ===== Gradio UI =====
DEFAULT_EXCEL_PATH = "default_glossary.xlsx"

def auto_load():
    """앱 시작 시 자동 로드"""
    import os
    if os.path.exists(DEFAULT_EXCEL_PATH):
        success = load_excel_file(DEFAULT_EXCEL_PATH)
        if success:
            return gr.update(visible=True), gr.update(visible=True)
    return gr.update(visible=False), gr.update(visible=False)

theme = gr.themes.Soft(primary_hue="red", neutral_hue="slate")

with gr.Blocks(title="COSWORD", css=CSS, theme=theme) as demo:
    # 상태 관리
    chat_history = gr.State([])
    favorites = gr.State([])
    
    with gr.Row():
        # 좌측 사이드바
        with gr.Column(scale=2, min_width=350, elem_classes="sidebar", visible=False) as sidebar:
            # ① COSWORD 로고
            gr.Image(
                "cosword_logo.png",
                show_label=False,
                show_download_button=False,
                container=False,
                elem_classes="sidebar-logo"
            )
            
            # ② + New Chat 버튼
            new_chat_btn = gr.Button("+ New Chat", elem_classes="new-chat-btn")
            
            # ③ 직무분야별 학습
            with gr.Row():
                gr.Image(
                    "search_icon.png",
                    width=48,
                    height=48,
                    show_label=False,
                    show_download_button=False,
                    container=False,
                    scale=1
                )
                category_btn = gr.Button(
                    "직무분야별 실무용어 학습하기",
                    elem_classes="learn-btn",
                    scale=5
                )
            
            # ④ 알파벳·가나다순 학습
            with gr.Row():
                gr.Image(
                    "alphabet_icon.png",
                    width=48,
                    height=48,
                    show_label=False,
                    show_download_button=False,
                    container=False,
                    scale=1
                )
                alphabet_btn = gr.Button(
                    "알파벳·가나다순 실무용어 학습하기",
                    elem_classes="learn-btn",
                    scale=5
                )
        
        # 우측 메인 영역
        with gr.Column(scale=5, elem_classes="main-area", visible=False) as main_area:
            # ⑥ 상단 북마크 버튼
            with gr.Row():
                gr.Markdown("")  # 빈 공간
                bookmark_btn = gr.Button("⭐", elem_classes="bookmark-btn", scale=0)
            
            # 챗봇 영역
            chatbot = gr.Chatbot(
                label=None,
                height=500,
                show_copy_button=True,
                type="messages",
                show_label=False,
                elem_classes="chatbot"
            )
            
            # ⑤ 입력창 "COSWORD에게 물어보기"
            with gr.Row():
                user_input = gr.Textbox(
                    placeholder="COSWORD에게 물어보기",
                    show_label=False,
                    container=False,
                    elem_classes="chat-input",
                    scale=10
                )
                send_btn = gr.Button("💬", scale=0, variant="primary")
    
    # ===== 이벤트 =====
    
    # 앱 로드 시 자동 로드
    demo.load(
        fn=auto_load,
        outputs=[sidebar, main_area]
    )
    
    # 검색
    def chat(query, history):
        if not query.strip():
            return history, ""
        
        answer = search_term(query)
        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": answer})
        return history, ""
    
    send_btn.click(
        fn=chat,
        inputs=[user_input, chatbot],
        outputs=[chatbot, user_input]
    )
    
    user_input.submit(
        fn=chat,
        inputs=[user_input, chatbot],
        outputs=[chatbot, user_input]
    )
    
    # New Chat
    new_chat_btn.click(
        fn=lambda: [],
        outputs=[chatbot]
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=5000)

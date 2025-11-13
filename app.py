# -*- coding: utf-8 -*-
"""
COSWORD - 실무 용어집 학습 챗봇
Gradio 기반 용어 검색 및 학습 시스템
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

# ===== 1) 유틸리티 함수 =====
def _safe_str(x):
    """원문 보존을 위해 변형/트림하지 않음. NaN만 빈문자로."""
    return "" if pd.isna(x) else str(x)

def normalize_search_key(s: str) -> str:
    """
    검색 키 정규화: 띄어쓰기, 대소문자, 특수문자 무시
    예: "Air Cloud" -> "aircloud"
        "18-MEA" -> "18mea"
    """
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    s = re.sub(r"[\s\-_/.'`'""™®·•]+", "", s)
    return s

def hangul_to_english(text: str) -> str:
    """
    한글을 영어 발음으로 변환 (로마자 표기법)
    예: "코인" -> "coin", "에어" -> "air"
    """
    # 자주 쓰이는 단어 직접 매핑 (가장 정확함)
    direct_map = {
        '코인': 'coin',
        '에어': 'air',
        '케이스': 'case',
        '카피': 'copy',
        '클라우드': 'cloud',
        '데이터': 'data',
        '파일': 'file',
        '미팅': 'meeting',
        '팀': 'team',
        '프로젝트': 'project',
        '매니저': 'manager',
        '리더': 'leader',
        '비전': 'vision',
        '미션': 'mission',
        '피드백': 'feedback',
    }
    
    # 직접 매핑에 있으면 바로 반환
    text_lower = text.lower().strip()
    if text_lower in direct_map:
        return direct_map[text_lower]
    
    # 초성/중성/종성 매핑
    CHOSUNG = ['ㄱ', 'ㄲ', 'ㄴ', 'ㄷ', 'ㄸ', 'ㄹ', 'ㅁ', 'ㅂ', 'ㅃ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅉ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
    JUNGSUNG = ['ㅏ', 'ㅐ', 'ㅑ', 'ㅒ', 'ㅓ', 'ㅔ', 'ㅕ', 'ㅖ', 'ㅗ', 'ㅘ', 'ㅙ', 'ㅚ', 'ㅛ', 'ㅜ', 'ㅝ', 'ㅞ', 'ㅟ', 'ㅠ', 'ㅡ', 'ㅢ', 'ㅣ']
    JONGSUNG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
    
    chosung_map = ['g', 'kk', 'n', 'd', 'tt', 'r', 'm', 'b', 'pp', 's', 'ss', '', 'j', 'jj', 'ch', 'c', 't', 'p', 'h']
    jungsung_map = ['a', 'ae', 'ya', 'yae', 'eo', 'e', 'yeo', 'ye', 'o', 'wa', 'wae', 'oe', 'yo', 'u', 'wo', 'we', 'wi', 'yu', 'eu', 'ui', 'i']
    jongsung_map = ['', 'k', 'k', 'k', 'n', 'n', 'n', 't', 'l', 'k', 'm', 'p', 'l', 't', 'p', 'l', 'm', 'p', 'p', 't', 't', 'ng', 't', 't', 'k', 't', 'p', 't']
    
    result = []
    try:
        for char in text:
            if '가' <= char <= '힣':
                # 한글 음절 분해
                code = ord(char) - 0xAC00
                cho_idx = code // (21 * 28)
                jung_idx = (code % (21 * 28)) // 28
                jong_idx = code % 28
                
                result.append(chosung_map[cho_idx])
                result.append(jungsung_map[jung_idx])
                result.append(jongsung_map[jong_idx])
            elif char.isalnum():
                result.append(char.lower())
            # 공백, 특수문자는 무시
    except:
        return text.lower()
    
    return ''.join(result)

def _add_entry(term, desc, cat=None):
    """용어사전 인덱스에 항목 추가"""
    if not term or not desc:
        return
    # 정규화된 키로 저장
    k = normalize_search_key(term)
    term_index.setdefault(k, []).append({
        "term": term,     # 표기 원형 보존
        "desc": desc,     # 설명 원문 보존 (줄바꿈/기호 포함)
        "cat":  cat or "" # 분류가 있으면 보존
    })

def kor_bucket(term: str) -> str:
    """한글 초성 그룹 분류"""
    t = str(term).strip()
    if not t:
        return "기타"
    ch = t[0]
    if "가" <= ch <= "낳": return "ㄱ-ㄴ"
    elif "다" <= ch <= "맇": return "ㄷ-ㄹ"
    elif "마" < ch <= "삫": return "ㅁ-ㅂ"
    elif "사" <= ch <= "잏": return "ㅅ-ㅇ"
    elif "자" <= ch <= "찿": return "ㅈ-ㅊ"
    elif "카" <= ch <= "탷": return "ㅋ-ㅌ"
    elif "파" <= ch <= "힣": return "ㅍ-ㅎ"
    return "기타"

# ===== 2) 엑셀 파일 처리 함수 =====
def load_excel_file(file_obj):
    """엑셀 파일을 읽어 용어 데이터베이스 구축"""
    global term_index, df_std, CATEGORIES, ALL_TERMS
    
    if file_obj is None:
        return "❌ 엑셀 파일을 업로드해주세요.", gr.update(visible=False), gr.update(visible=False)
    
    try:
        # Gradio 5에서 file_obj는 FileData 객체 또는 파일 경로
        if hasattr(file_obj, 'path'):
            # FileData 객체인 경우
            with open(file_obj.path, 'rb') as f:
                excel_bytes = io.BytesIO(f.read())
        elif isinstance(file_obj, str):
            # 파일 경로 문자열인 경우
            with open(file_obj, 'rb') as f:
                excel_bytes = io.BytesIO(f.read())
        else:
            # raw bytes인 경우
            excel_bytes = io.BytesIO(file_obj)
        
        # 전체 시트 스캔
        term_index = {}
        xls = pd.ExcelFile(excel_bytes)
        
        for sheet in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet, header=None, dtype=str)
            df = df.where(pd.notnull(df), "")
            
            # 패턴 인식: 0열=분류, 1열=용어, 2열=설명
            def looks_like_main_pattern(df):
                if df.shape[1] < 3:
                    return False
                sample = df[[1,2]].head(30).values.tolist()
                cnt = 0
                for t, d in sample:
                    t, d = _safe_str(t), _safe_str(d)
                    if t and d and len(d) >= max(20, len(t) + 5):
                        cnt += 1
                return cnt >= max(3, len(sample)//5)
            
            if df.shape[1] >= 3 and looks_like_main_pattern(df):
                for _, row in df.iterrows():
                    cat = _safe_str(row.iloc[0])
                    term = _safe_str(row.iloc[1])
                    desc = _safe_str(row.iloc[2])
                    if term and desc:
                        _add_entry(term, desc, cat)
            else:
                # 자동 추정
                ncol = df.shape[1]
                candidates = []
                for tcol in range(ncol):
                    for dcol in range(ncol):
                        if dcol == tcol:
                            continue
                        sample = df[[tcol, dcol]].head(40).values.tolist()
                        long_desc = 0
                        valid = 0
                        for t, d in sample:
                            t, d = _safe_str(t), _safe_str(d)
                            if t or d:
                                valid += 1
                                if d and len(d) >= max(20, len(t) + 5):
                                    long_desc += 1
                        if valid > 0:
                            score = long_desc / valid
                            candidates.append((score, tcol, dcol))
                candidates.sort(reverse=True)
                
                for score, tcol, dcol in candidates[:3]:
                    for _, row in df.iterrows():
                        term = _safe_str(row.iloc[tcol])
                        desc = _safe_str(row.iloc[dcol])
                        cat  = _safe_str(row.iloc[0]) if tcol != 0 else ""
                        if term and desc and len(desc) >= max(10, len(term)):
                            _add_entry(term, desc, cat)
        
        if not term_index:
            return "❌ 엑셀에서 용어와 설명을 찾지 못했습니다.", gr.update(visible=False), gr.update(visible=False)
        
        # DataFrame 표준화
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
        
        msg = f"✅ 엑셀 파일이 로드되었습니다!\n📚 총 {len(term_index)}개의 용어가 등록되었습니다."
        return msg, gr.update(visible=True), gr.update(visible=True)
        
    except Exception as e:
        return f"❌ 파일 로드 중 오류 발생: {str(e)}", gr.update(visible=False), gr.update(visible=False)

# ===== 3) 검색 함수 =====
def extract_term_from_question(query):
    """
    자연어 질문에서 핵심 용어 추출
    예: "KPI가 뭐야?" → "KPI"
        "코인이 무슨 뜻이야?" → "코인"
    """
    # 질문 패턴 정의
    patterns = [
        r'(.+?)(?:가|이)\s*뭐야',
        r'(.+?)(?:가|이)\s*무슨\s*뜻',
        r'(.+?)\s*설명해',
        r'(.+?)\s*알려줘',
        r'(.+?)\s*뭐야',
        r'(.+?)\s*이야\?',
        r'(.+?)\s*뜻',
        r'(.+?)(?:에|에)\s*대해',
        r'(.+?)(?:란|이란)\s*',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, query, re.IGNORECASE)
        if match:
            # 추출된 용어 정리
            term = match.group(1).strip()
            # 불필요한 조사 제거
            term = re.sub(r'\s*(이|가|을|를|은|는)$', '', term)
            return term
    
    # 패턴 매칭 실패시 원본 쿼리 반환
    return query

def lookup_definition(query):
    """용어 검색 - 정확 일치 우선, 한영 변환, 유사 용어 제안"""
    if not term_index:
        return "먼저 엑셀 파일을 업로드해주세요."
    
    if not query or not query.strip():
        return "용어를 입력하세요."
    
    # 자연어 질문에서 용어 추출
    original_query = query.strip()
    q = extract_term_from_question(original_query)
    q_key = normalize_search_key(q)
    
    # 1단계: 정확 일치
    if q_key in term_index:
        entries = term_index[q_key]
        entry = entries[0]
        
        # 해시태그 추가
        cat_tag = f"\n\n#{entry['cat']} 실무용어" if entry['cat'] else ""
        return f"{entry['desc']}{cat_tag}"
    
    # 2단계: 한글→영어 변환 시도
    has_hangul = any('가' <= c <= '힣' for c in q)
    romanized_key = None
    
    if has_hangul:
        romanized = hangul_to_english(q)
        romanized_key = normalize_search_key(romanized)
        
        if romanized_key in term_index:
            entries = term_index[romanized_key]
            entry = entries[0]
            cat_tag = f"\n\n#{entry['cat']} 실무용어" if entry['cat'] else ""
            return f"{entry['desc']}{cat_tag}"
    
    # 3단계: 근사치 후보 제안 (fuzzy search)
    all_keys = list(term_index.keys())
    
    # 원본 키로 fuzzy search
    candidates = difflib.get_close_matches(q_key, all_keys, n=5, cutoff=0.6)
    
    # 한글 입력인 경우 변환된 키로도 fuzzy search
    if has_hangul and romanized_key:
        romanized_candidates = difflib.get_close_matches(romanized_key, all_keys, n=5, cutoff=0.6)
        # 중복 제거하면서 합치기
        candidates = list(dict.fromkeys(candidates + romanized_candidates))[:5]
    
    if candidates:
        suggestions = [term_index[c][0]["term"] for c in candidates]
        return (
            f"해당 용어를 찾지 못했습니다: '{q}'\n\n"
            f"혹시 다음 중 하나를 찾으셨나요?\n\n" + 
            "\n".join([f"• {s}" for s in suggestions])
        )
    
    # 4단계: 부분 포함 검색
    partials = []
    for entries in term_index.values():
        for e in entries:
            if q.lower() in e["term"].lower():
                partials.append(e["term"])
    
    if partials:
        return (
            f"정확 일치 항목 없음: '{q}'\n\n"
            f"다음 용어들이 포함됩니다:\n\n" + 
            "\n".join([f"• {s}" for s in sorted(set(partials))[:10]])
        )
    
    return f"❌ 용어를 찾지 못했습니다: '{q}'"

# ===== 4) 대화 관리 함수 =====
def search_and_add_to_chat(user_msg, chat_history, favorites):
    """사용자 질문 처리 및 챗봇 응답 - 새 검색시 이전 내용 리셋"""
    if not user_msg.strip():
        return chat_history, "", gr.update(visible=False), None, ""
    
    answer = lookup_definition(user_msg)
    
    # 새로운 검색 시 이전 대화 내용 리셋 (1개 용어만 표시)
    chat_history = []
    chat_history.append({"role": "user", "content": user_msg})
    chat_history.append({"role": "assistant", "content": answer})
    
    # 성공적으로 용어를 찾은 경우 현재 용어 저장 및 피드백 버튼 표시
    current_term = None
    q_key = normalize_search_key(user_msg)
    
    # 한글 입력인 경우 변환도 시도
    has_hangul = any('가' <= c <= '힣' for c in user_msg)
    if has_hangul:
        romanized = hangul_to_english(user_msg)
        romanized_key = normalize_search_key(romanized)
        if romanized_key in term_index and q_key not in term_index:
            q_key = romanized_key
    
    if q_key in term_index:
        current_term = term_index[q_key][0]["term"]
        
        # 즐겨찾기 버튼 텍스트 업데이트
        is_favorited = current_term in favorites
        star_text = "⭐ 저장 해제" if is_favorited else "⭐ 용어 저장하기"
        
        # 피드백 Row 표시 + 별표 버튼 텍스트 업데이트
        return chat_history, "", gr.update(visible=True), current_term, star_text
    
    # 용어를 찾지 못한 경우에도 피드백 버튼 표시 (응답이 있으므로)
    return chat_history, "", gr.update(visible=True), None, "⭐ 용어 저장하기"

def new_chat(chat_history):
    """새 대화 시작"""
    return [], "", gr.update(visible=False), None, ""

# ===== 5) 직무분야별 필터링 =====
def show_category_buttons():
    """직무분야 카테고리 버튼 표시"""
    if not CATEGORIES:
        return gr.update(visible=False)
    return gr.update(visible=True, choices=CATEGORIES)

def filter_by_category(category, favorites):
    """선택한 카테고리의 용어 목록을 카드 형식으로 표시"""
    if not category or df_std is None:
        return ""
    
    # 해당 카테고리의 모든 용어와 설명 가져오기
    category_data = df_std[df_std["분류"] == category]
    
    # HTML 카드 형식으로 렌더링
    result = f'<div style="padding: 10px;">'
    result += f'<h3 style="color: #EF4444; margin-bottom: 20px;">📁 {category}</h3>'
    
    for idx, row in category_data.iterrows():
        term = row["용어"]
        desc = row["설명"]
        
        # 저장 여부에 따라 별 모양 결정
        is_saved = term in favorites
        star_icon = "⭐" if is_saved else "☆"
        
        # JavaScript 안전을 위해 용어명 이스케이프
        term_escaped = term.replace("'", "\\'").replace('"', '\\"')
        
        # 각 용어를 카드 형식으로 표시
        result += f'''
        <div style="background: white; border: 2px solid #e5e7eb; border-radius: 12px; padding: 16px; margin-bottom: 12px; position: relative;">
            <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                <div style="flex: 1;">
                    <div style="display: flex; align-items: center; margin-bottom: 8px;">
                        <span style="width: 8px; height: 8px; background: #EF4444; border-radius: 50%; display: inline-block; margin-right: 8px;"></span>
                        <h4 style="color: #EF4444; margin: 0; font-size: 16px; font-weight: 600;">{term}</h4>
                    </div>
                    <p style="color: #1F2937; margin: 0; font-size: 14px; line-height: 1.6;">{desc}</p>
                </div>
                <div style="margin-left: 12px;">
                    <span onclick="toggleStar('{term_escaped}', this)" style="font-size: 20px; cursor: pointer; user-select: none;">{star_icon}</span>
                </div>
            </div>
        </div>
        '''
    
    result += '</div>'
    
    return result

# ===== 6) 알파벳·가나다순 정렬 =====
def filter_by_alphabet(filter_key, favorites):
    """알파벳 또는 한글 초성별 용어 목록을 카드 형식으로 표시"""
    if not filter_key or not ALL_TERMS:
        return '<div style="padding: 20px; text-align: center; color: #6B7280;">용어가 없습니다.</div>'
    
    filtered = []
    
    # 숫자
    if filter_key == "1-9":
        filtered = [t for t in ALL_TERMS if t[0].isdigit()]
    # 영문
    elif filter_key == "A-Z":
        filtered = [t for t in ALL_TERMS if t[0].upper() >= 'A' and t[0].upper() <= 'Z']
    # 한글
    else:
        filtered = [t for t in ALL_TERMS if kor_bucket(t) == filter_key]
    
    if not filtered:
        return f'<div style="padding: 20px; text-align: center; color: #6B7280;">{filter_key}로 시작하는 용어가 없습니다.</div>'
    
    # HTML 카드 형식으로 렌더링
    result = '<div style="padding: 10px;">'
    result += f'<h3 style="color: #EF4444; margin-bottom: 20px;">🔤 {filter_key}</h3>'
    
    for term in sorted(filtered):
        # 용어 정보 가져오기
        q_key = normalize_search_key(term)
        if q_key in term_index:
            entry = term_index[q_key][0]
            term_display = entry["term"]
            desc = entry["desc"]
            cat = entry["cat"] if entry["cat"] else "기타"
            
            # 저장 여부에 따라 별 모양 결정
            is_saved = term_display in favorites
            star_icon = "⭐" if is_saved else "☆"
            
            # JavaScript 안전을 위해 용어명 이스케이프
            term_escaped = term_display.replace("'", "\\'").replace('"', '\\"')
            
            # 각 용어를 카드 형식으로 표시
            result += f'''
            <div style="background: white; border: 2px solid #e5e7eb; border-radius: 12px; padding: 16px; margin-bottom: 12px; position: relative;">
                <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                    <div style="flex: 1;">
                        <div style="display: flex; align-items: center; margin-bottom: 8px;">
                            <span style="width: 8px; height: 8px; background: #EF4444; border-radius: 50%; display: inline-block; margin-right: 8px;"></span>
                            <h4 style="color: #EF4444; margin: 0; font-size: 16px; font-weight: 600;">{term_display}</h4>
                        </div>
                        <p style="color: #6B7280; margin: 0 0 8px 0; font-size: 12px;">📁 {cat}</p>
                        <p style="color: #1F2937; margin: 0; font-size: 14px; line-height: 1.6;">{desc}</p>
                    </div>
                    <div style="margin-left: 12px;">
                        <span onclick="toggleStar('{term_escaped}', this)" style="font-size: 20px; cursor: pointer; user-select: none;">{star_icon}</span>
                    </div>
                </div>
            </div>
            '''
    
    result += '</div>'
    return result

# ===== 7) 피드백 및 즐겨찾기 관리 =====
def save_feedback_to_db(term, feedback_type, supplement_text=None):
    """피드백 데이터베이스에 저장"""
    import os
    import psycopg2
    
    try:
        conn = psycopg2.connect(os.environ['DATABASE_URL'])
        cur = conn.cursor()
        
        # 테이블 생성 (없으면)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id SERIAL PRIMARY KEY,
                term TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                supplement_text TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        if supplement_text:
            cur.execute(
                "INSERT INTO feedback (term, feedback_type, supplement_text) VALUES (%s, %s, %s)",
                (term, feedback_type, supplement_text)
            )
        else:
            cur.execute(
                "INSERT INTO feedback (term, feedback_type) VALUES (%s, %s)",
                (term, feedback_type)
            )
        
        conn.commit()
        cur.close()
        conn.close()
        return True
    except Exception as e:
        print(f"DB 저장 오류: {e}")
        return False

# ===== 관리자 전용 함수 =====
ADMIN_PASSWORD = "112210083"

def verify_admin_password(password):
    """관리자 비밀번호 검증 (서버 사이드)"""
    if password == ADMIN_PASSWORD:
        return True, gr.update(visible=True), ""
    else:
        return False, gr.update(visible=False), "❌ 비밀번호가 틀렸습니다."

def get_all_feedback():
    """모든 피드백 데이터 조회"""
    import os
    import psycopg2
    
    try:
        conn = psycopg2.connect(os.environ['DATABASE_URL'])
        cur = conn.cursor()
        cur.execute("""
            SELECT id, term, feedback_type, supplement_text, timestamp 
            FROM feedback 
            ORDER BY timestamp DESC
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows
    except Exception as e:
        print(f"피드백 조회 오류: {e}")
        return []

def load_feedback_dataframe():
    """피드백을 DataFrame으로 반환"""
    rows = get_all_feedback()
    
    if not rows:
        return pd.DataFrame(columns=["ID", "용어", "피드백 유형", "보충 설명", "시간"])
    
    data = []
    for row in rows:
        data.append({
            "ID": row[0],
            "용어": row[1],
            "피드백 유형": row[2],
            "보충 설명": row[3] if row[3] else "",
            "시간": row[4].strftime("%Y-%m-%d %H:%M:%S") if row[4] else ""
        })
    
    return pd.DataFrame(data)

def get_feedback_stats():
    """피드백 통계 텍스트"""
    rows = get_all_feedback()
    
    total = len(rows)
    likes = sum(1 for r in rows if r[2] == 'like')
    dislikes = sum(1 for r in rows if r[2] == 'dislike')
    supplements = sum(1 for r in rows if r[2] == 'supplement')
    
    return f"""
### 📊 피드백 통계

- **전체 피드백**: {total}개
- **👍 좋아요**: {likes}개
- **👎 싫어요**: {dislikes}개
- **✍️ 보충 설명**: {supplements}개
"""

def load_supplement_dataframe():
    """보충 설명만 DataFrame으로 반환"""
    import os
    import psycopg2
    
    try:
        conn = psycopg2.connect(os.environ['DATABASE_URL'])
        cur = conn.cursor()
        cur.execute("""
            SELECT id, term, supplement_text, timestamp 
            FROM feedback 
            WHERE feedback_type = 'supplement' AND supplement_text IS NOT NULL
            ORDER BY timestamp DESC
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        
        if not rows:
            return pd.DataFrame(columns=["ID", "용어", "보충 설명", "시간"]), []
        
        data = []
        terms = []
        for row in rows:
            data.append({
                "ID": row[0],
                "용어": row[1],
                "보충 설명": row[2],
                "시간": row[3].strftime("%Y-%m-%d %H:%M:%S") if row[3] else ""
            })
            terms.append(row[1])
        
        return pd.DataFrame(data), terms
    except Exception as e:
        print(f"보충 설명 조회 오류: {e}")
        return pd.DataFrame(columns=["ID", "용어", "보충 설명", "시간"]), []

def update_term_description(term, new_description):
    """용어 설명 업데이트"""
    global term_index, df_std
    
    if not term or not new_description:
        return "❌ 용어와 설명을 모두 입력해주세요."
    
    try:
        key = normalize_search_key(term)
        
        if key not in term_index:
            return "❌ 용어를 찾을 수 없습니다."
        
        # term_index 업데이트
        for entry in term_index[key]:
            if entry["term"] == term:
                entry["desc"] = new_description
                break
        
        # DataFrame 재생성 (한글 컬럼명 사용)
        all_entries = []
        for entries in term_index.values():
            for e in entries:
                all_entries.append({
                    "용어": e["term"],
                    "설명": e["desc"],
                    "분류": e["cat"]
                })
        
        df_std = pd.DataFrame(all_entries)
        
        return "✅ 용어 설명이 업데이트되었습니다."
        
    except Exception as e:
        return f"❌ 업데이트 실패: {str(e)}"

def merge_excel_file(file):
    """엑셀 파일 업로드 및 중복 제거 병합"""
    global term_index, df_std, ALL_TERMS, CATEGORIES
    
    if file is None:
        return "❌ 파일을 선택해주세요.", ""
    
    try:
        file_path = file.name if hasattr(file, 'name') else file
        
        # 기존 용어 수
        old_count = len(term_index)
        
        # 새 파일 읽기
        xls = pd.ExcelFile(file_path, engine='openpyxl')
        
        new_data = []
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            
            term_col = None
            desc_col = None
            cat_col = None
            
            for col in df.columns:
                col_lower = str(col).lower()
                if '용어' in col_lower or 'term' in col_lower:
                    term_col = col
                elif '설명' in col_lower or 'desc' in col_lower or '정의' in col_lower:
                    desc_col = col
                elif '분류' in col_lower or 'cat' in col_lower or '카테고리' in col_lower:
                    cat_col = col
            
            if term_col and desc_col:
                for idx, row in df.iterrows():
                    term = row[term_col]
                    desc = row[desc_col]
                    cat = row[cat_col] if cat_col else ""
                    
                    if pd.notna(term) and pd.notna(desc):
                        new_data.append({
                            "term": str(term).strip(),
                            "desc": str(desc).strip(),
                            "cat": str(cat).strip() if pd.notna(cat) else ""
                        })
        
        if not new_data:
            return "❌ 엑셀 파일에서 용어를 찾을 수 없습니다.", ""
        
        # 중복 제거하며 병합
        added_count = 0
        skipped_count = 0
        
        for entry in new_data:
            key = normalize_search_key(entry["term"])
            
            # 중복 체크
            if key in term_index:
                skipped_count += 1
                continue
            
            # 새 용어 추가
            if key not in term_index:
                term_index[key] = []
            term_index[key].append(entry)
            added_count += 1
        
        # DataFrame 재생성 (한글 컬럼명 사용)
        all_entries_df = []
        for entries in term_index.values():
            for e in entries:
                all_entries_df.append({
                    "용어": e["term"],
                    "설명": e["desc"],
                    "분류": e["cat"]
                })
        
        df_std = pd.DataFrame(all_entries_df)
        ALL_TERMS = sorted(set([e["term"] for entries in term_index.values() for e in entries]))
        CATEGORIES = sorted(set([e["cat"] for entries in term_index.values() for e in entries if e["cat"]]))
        
        stats_text = f"""
✅ 업로드 완료!

- 추가된 용어: {added_count}개
- 중복 제외: {skipped_count}개
- 전체 용어: {len(term_index)}개
"""
        
        return f"✅ {added_count}개 용어 추가, {skipped_count}개 중복 제외", stats_text
        
    except Exception as e:
        return f"❌ 오류: {str(e)}", ""

def handle_like(current_term):
    """좋아요 피드백"""
    if not current_term:
        return "피드백을 저장할 용어가 없습니다."
    
    if save_feedback_to_db(current_term, 'like'):
        return "좋아요를 눌렀습니다."
    else:
        return f"⚠️ 피드백 저장 중 오류가 발생했습니다."

def handle_dislike(current_term):
    """싫어요 피드백"""
    if not current_term:
        return "피드백을 저장할 용어가 없습니다."
    
    if save_feedback_to_db(current_term, 'dislike'):
        return "싫어요를 눌렀습니다."
    else:
        return f"⚠️ 피드백 저장 중 오류가 발생했습니다."

def handle_supplement():
    """설명 보충하기 - 입력창 플레이스홀더 변경"""
    return (
        "",  # feedback_status (메시지 없음)
        gr.update(placeholder="용어 설명을 보충해주세요"),  # user_input
        True  # supplement_mode (보충 모드 활성화)
    )

def add_term_to_favorites(term_name, favorites):
    """드롭다운에서 선택한 용어를 즐겨찾기에 추가"""
    if not term_name:
        return favorites, "❌ 용어를 선택해주세요."
    
    if term_name in favorites:
        return favorites, f"ℹ️ '{term_name}'는 이미 즐겨찾기에 있습니다."
    
    favorites.append(term_name)
    return favorites, f"✅ '{term_name}'를 즐겨찾기에 추가했습니다!"

def toggle_favorite(current_term, favorites):
    """즐겨찾기 추가/제거"""
    if not current_term:
        return favorites, gr.update(), ""
    
    if current_term in favorites:
        favorites.remove(current_term)
        return favorites, gr.update(value="⭐ 나의 용어 저장"), "용어 저장을 해제했습니다."
    else:
        favorites.append(current_term)
        return favorites, gr.update(value="✓ 저장됨"), "용어를 저장했습니다."

def show_favorites(favorites):
    """즐겨찾기 목록을 카드 형식으로 표시"""
    if not favorites:
        return '<div style="padding: 20px; text-align: center; color: #6B7280;">⭐ 저장된 용어가 없습니다.</div>'
    
    # HTML 카드 형식으로 렌더링
    result = '<div style="padding: 10px;">'
    result += '<h3 style="color: #EF4444; margin-bottom: 20px;">⭐ 나만의 실무용어집</h3>'
    
    for term in favorites:
        # 용어 정보 가져오기
        q_key = normalize_search_key(term)
        if q_key in term_index:
            entry = term_index[q_key][0]
            term_display = entry["term"]
            desc = entry["desc"]
            cat = entry["cat"] if entry["cat"] else "기타"
            
            # JavaScript 안전을 위해 용어명 이스케이프
            term_escaped = term_display.replace("'", "\\'").replace('"', '\\"')
            
            # 각 용어를 카드 형식으로 표시
            result += f'''
            <div style="background: white; border: 2px solid #e5e7eb; border-radius: 12px; padding: 16px; margin-bottom: 12px; position: relative;">
                <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                    <div style="flex: 1;">
                        <div style="display: flex; align-items: center; margin-bottom: 8px;">
                            <span style="width: 8px; height: 8px; background: #EF4444; border-radius: 50%; display: inline-block; margin-right: 8px;"></span>
                            <h4 style="color: #EF4444; margin: 0; font-size: 16px; font-weight: 600;">{term_display}</h4>
                        </div>
                        <p style="color: #6B7280; margin: 0 0 8px 0; font-size: 12px;">📁 {cat}</p>
                        <p style="color: #1F2937; margin: 0; font-size: 14px; line-height: 1.6;">{desc}</p>
                    </div>
                    <div style="margin-left: 12px;">
                        <span class="star-toggle" data-term="{term_escaped}" onclick="toggleStar('{term_escaped}', this)" style="cursor: pointer; font-size: 24px; user-select: none;">⭐</span>
                    </div>
                </div>
            </div>
            '''
    
    result += '</div>'
    return result

def show_favorites_from_json(favorites_json):
    """localStorage에서 받은 JSON 문자열로 즐겨찾기 표시"""
    import json
    try:
        favorites = json.loads(favorites_json) if favorites_json else []
    except:
        favorites = []
    return show_favorites(favorites)

# ===== 8) UI 스타일 정의 =====
CSS = """
/* 전체 배경: 분홍에서 라일락으로 그라데이션 */
.gradio-container {
  background: linear-gradient(135deg, #FFF1F2 0%, #F3E8FF 100%) !important;
  font-family: 'Segoe UI', 'Apple SD Gothic Neo', sans-serif !important;
}

/* 메인 컨테이너 */
.main-container {
  max-width: 1000px !important;
  margin: 0 auto !important;
  background: white !important;
  border-radius: 24px !important;
  padding: 32px !important;
  box-shadow: 0 4px 12px rgba(0,0,0,0.08) !important;
}

/* 헤더 로고 */
.header-logo {
  margin-bottom: 20px !important;
  text-align: center !important;
}

.header-logo img {
  width: 100% !important;
  max-width: 400px !important;
  height: auto !important;
  object-fit: contain !important;
  display: block !important;
  margin: 0 auto !important;
  text-align: center !important;
}

/* New Chat 버튼 (검은색 둥근 버튼) */
button.new-chat-btn {
  background: #000000 !important;
  color: white !important;
  border-radius: 32px !important;
  padding: 14px 24px !important;
  font-size: 15px !important;
  font-weight: 600 !important;
  border: none !important;
  margin-bottom: 28px !important;
  width: 100% !important;
}

button.new-chat-btn:hover {
  background: #1a1a1a !important;
}

/* 학습하기 버튼 - 카테고리 */
button.category-img-btn {
  background: #EF4444 !important;
  color: white !important;
  width: 100% !important;
  height: 52px !important;
  padding: 14px 24px !important;
  margin-bottom: 16px !important;
  border-radius: 32px !important;
  border: none !important;
  cursor: pointer !important;
  transition: all 0.2s ease !important;
  font-size: 16px !important;
  font-weight: 600 !important;
}

button.category-img-btn:hover {
  background: #DC2626 !important;
  transform: translateY(-2px) !important;
}

/* 학습하기 버튼 - 알파벳 */
button.alphabet-img-btn {
  background: #EF4444 !important;
  color: white !important;
  width: 100% !important;
  height: 52px !important;
  padding: 14px 24px !important;
  margin-bottom: 16px !important;
  border-radius: 32px !important;
  border: none !important;
  cursor: pointer !important;
  transition: all 0.2s ease !important;
  font-size: 16px !important;
  font-weight: 600 !important;
}

button.alphabet-img-btn:hover {
  background: #DC2626 !important;
  transform: translateY(-2px) !important;
}

/* 용어 목록 스크롤 영역 */
.term-list-scroll {
  max-height: 500px !important;
  overflow-y: auto !important;
  padding: 16px !important;
  background: #f9fafb !important;
  border-radius: 12px !important;
  margin-top: 16px !important;
}

/* 용어 선택 드롭다운 (하얀색) */
.term-dropdown-white {
  background: white !important;
  border: 1px solid #d1d5db !important;
  border-radius: 8px !important;
}

.term-dropdown-white .wrap,
.term-dropdown-white .wrap-inner,
.term-dropdown-white label,
.term-dropdown-white > div {
  background: white !important;
  border: none !important;
}

.term-dropdown-white select,
.term-dropdown-white input {
  background: white !important;
  color: black !important;
  border: 1px solid #d1d5db !important;
  border-radius: 8px !important;
  padding: 10px 12px !important;
  height: 44px !important;
  font-size: 14px !important;
  font-weight: 500 !important;
}

/* 즐겨찾기 추가 버튼 (하얀색) */
button.add-fav-btn-white {
  background: white !important;
  color: black !important;
  border: 1px solid #d1d5db !important;
  border-radius: 8px !important;
  padding: 10px 20px !important;
  height: 44px !important;
  font-size: 14px !important;
  font-weight: 500 !important;
}

button.add-fav-btn-white:hover {
  background: #f3f4f6 !important;
}

/* 북마크 버튼 (우측 상단) */
button.bookmark-btn-top {
  background: white !important;
  color: #000000 !important;
  border: 1px solid #d1d5db !important;
  border-radius: 8px !important;
  padding: 10px 14px !important;
  font-size: 18px !important;
  min-width: 48px !important;
  float: right !important;
  margin-left: auto !important;
}

button.bookmark-btn-top:hover {
  background: #f3f4f6 !important;
}

/* 테마 토글 버튼 */
button.theme-toggle-btn {
  background: white !important;
  color: #000000 !important;
  border: 1px solid #d1d5db !important;
  border-radius: 8px !important;
  padding: 10px 14px !important;
  font-size: 18px !important;
  min-width: 48px !important;
  float: right !important;
  margin-left: auto !important;
  margin-right: 8px !important;
}

button.theme-toggle-btn:hover {
  background: #f3f4f6 !important;
}

/* CSS 변수로 테마 팔레트 정의 */
:root {
  --chat-bg: #000000;
  --chat-text: #FFFFFF;
  --user-msg-bg: #FFFFFF;
  --user-msg-text: #000000;
  --ai-msg-bg: #1F2937;
  --ai-msg-text: #FFFFFF;
}

/* 라이트 모드 */
body.light-mode {
  --chat-bg: #FFFFFF !important;
  --chat-text: #000000 !important;
  --user-msg-bg: #F3F4F6 !important;
  --user-msg-text: #000000 !important;
  --ai-msg-bg: #F9FAFB !important;
  --ai-msg-text: #1F2937 !important;
}

/* 메인 영역 */
.main-area {
  background: var(--chat-bg) !important;
}

/* 채팅 영역 배경 */
.chat-area,
[data-testid="column"] {
  background: var(--chat-bg) !important;
}

/* 검색창 (상단) */
.search-input input {
  border-radius: 24px !important;
  border: 2px solid #e5e7eb !important;
  padding: 12px 20px !important;
  font-size: 14px !important;
  background: white !important;
  color: #000000 !important;
}

.search-input input:focus {
  border-color: #EF4444 !important;
  box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.1) !important;
}

/* 작은 검색 버튼 */
button.search-small-btn {
  background: #EF4444 !important;
  color: white !important;
  border-radius: 20px !important;
  padding: 10px 20px !important;
  font-size: 14px !important;
  font-weight: 500 !important;
  border: none !important;
}

button.search-small-btn:hover {
  background: #DC2626 !important;
}

/* 입력창 영역 배경 */
.chat-input {
  background: white !important;
  padding: 20px 32px !important;
  border-radius: 0 0 16px 16px !important;
  margin-top: 0 !important;
}

/* 입력창 컨테이너 (둥근 사각형) */
.chat-input > div {
  background: #FFFFFF !important;
  border-radius: 12px !important;
  border: 2px solid #E5E7EB !important;
  padding: 8px 12px !important;
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
}

/* 입력창 (하얀색 배경) */
.chat-input input {
  border-radius: 0 !important;
  border: none !important;
  padding: 8px 12px !important;
  font-size: 15px !important;
  background: #FFFFFF !important;
  color: #000000 !important;
  flex: 1 !important;
}

.chat-input input::placeholder {
  color: #6B7280 !important;
  font-weight: 700 !important;
}

.chat-input input:focus {
  border: none !important;
  outline: none !important;
  box-shadow: none !important;
  background: white !important;
}

/* Enter 전송 버튼 (코스워드 메인 색상, 입력창과 동일 높이) */
button[variant="primary"] {
  background: #EF4444 !important;
  border-radius: 8px !important;
  padding: 8px 24px !important;
  font-size: 15px !important;
  font-weight: 600 !important;
  border: none !important;
  color: white !important;
  cursor: pointer !important;
  min-width: auto !important;
  height: 44px !important;
  width: auto !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
}

button[variant="primary"]:hover {
  background: #DC2626 !important;
}

/* 피드백 버튼 영역 */
.feedback-row {
  background: var(--chat-bg) !important;
  padding: 0 32px 20px 32px !important;
  margin: 0 !important;
}

/* 피드백 버튼들 */
button[size="sm"] {
  font-size: 13px !important;
  padding: 14px 18px !important;
  border-radius: 8px !important;
  background: white !important;
  border: 1px solid #D1D5DB !important;
  color: #000000 !important;
  height: 44px !important;
}

button[size="sm"]:hover {
  background: #F3F4F6 !important;
  border-color: #EF4444 !important;
}

/* 채팅 영역 컨테이너 */
.chat-area {
  background: transparent !important;
  width: 100% !important;
}

/* 챗봇 컨테이너 배경 검정색 */
.chatbot,
.chatbot > *,
.chatbot .pending,
.chatbot .message-wrap,
.chatbot .message-row,
.chatbot [data-testid="chatbot"],
[data-testid="chatbot"] {
  background: var(--chat-bg) !important;
  background-color: var(--chat-bg) !important;
}

.chatbot {
  border-radius: 16px 16px 0 0 !important;
  padding: 32px !important;
  border: none !important;
  width: 100% !important;
  margin-bottom: 0 !important;
}

/* 자동 생성 버튼 숨기기 */
.chatbot button[aria-label],
.chatbot .message-buttons-footer,
.chatbot .message-buttons,
.chatbot .action-button,
.chatbot button.icon,
button[aria-label="like"],
button[aria-label="dislike"],
button[aria-label="copy"],
.copy-button,
.like-button,
.dislike-button {
  display: none !important;
}

/* 메시지 행 간격 */
.message-row,
.user-row,
.bot-row {
  margin-bottom: 4px !important;
}

/* 사용자 메시지 (말풍선 없음, 테마별 색상) */
.user-row .message,
.user .message,
[data-testid="user-message"],
.message.user {
  background: transparent !important;
  color: var(--chat-text) !important;
  border-radius: 0 !important;
  padding: 8px 0 !important;
  max-width: 100% !important;
  width: auto !important;
  display: block !important;
  border: none !important;
  box-shadow: none !important;
  line-height: 1.6 !important;
  font-size: 15px !important;
  text-align: left !important;
  margin-bottom: 8px !important;
}

.user-row .message p,
.user .message p,
.message.user p {
  margin: 0 !important;
  padding: 0 !important;
  line-height: 1.6 !important;
  text-align: left !important;
}

.user-row .message *,
.user .message *,
[data-testid="user-message"] *,
.message.user * {
  background: transparent !important;
  color: var(--chat-text) !important;
}

/* AI 메시지 (말풍선 없음, 테마별 색상) */
.bot-row .message,
.bot .message,
[data-testid="bot-message"],
.message.bot {
  background: transparent !important;
  color: var(--chat-text) !important;
  border-radius: 0 !important;
  padding: 8px 0 !important;
  max-width: 100% !important;
  width: auto !important;
  display: block !important;
  border: none !important;
  box-shadow: none !important;
  line-height: 1.6 !important;
  font-size: 15px !important;
  text-align: left !important;
  margin-bottom: 8px !important;
}

.bot-row .message p,
.bot .message p,
.message.bot p {
  margin: 0 !important;
  padding: 0 !important;
  line-height: 1.6 !important;
  text-align: left !important;
}

.bot-row .message *,
.bot .message *,
[data-testid="bot-message"] *,
.message.bot * {
  background: transparent !important;
  color: var(--chat-text) !important;
}

/* 아바타 컨테이너 원형 제거 및 크기 설정 */
.avatar-container,
.avatar,
[data-testid="avatar"] {
  border-radius: 0 !important;
  background: transparent !important;
  background-color: transparent !important;
  border: none !important;
  box-shadow: none !important;
  width: 100px !important;
  height: 100px !important;
  min-width: 100px !important;
  min-height: 100px !important;
  overflow: visible !important;
}

/* 아바타 이미지 스타일 (코스워드 캐릭터, 원본 비율 유지) */
.avatar-container img,
.avatar img,
[data-testid="avatar"] img {
  width: auto !important;
  height: 100px !important;
  max-width: 100px !important;
  max-height: 100px !important;
  border-radius: 0 !important;
  object-fit: contain !important;
  background: transparent !important;
  background-color: transparent !important;
  padding: 0 !important;
  margin: 0 !important;
  box-shadow: none !important;
  border: none !important;
}

/* 그리드 컨테이너 배경 */
.category-grid,
.alphabet-grid {
  background: white !important;
  background-color: white !important;
  padding: 20px !important;
  border-radius: 12px !important;
}

.category-grid > *,
.alphabet-grid > *,
.category-grid .block,
.alphabet-grid .block,
.category-grid [data-testid],
.alphabet-grid [data-testid] {
  background: white !important;
  background-color: white !important;
}

/* 그리드 버튼 (직무분야, 알파벳) */
.category-grid button,
.alphabet-grid button {
  background: #F9FAFB !important;
  color: #1F2937 !important;
  border: 1px solid #E5E7EB !important;
  padding: 24px 12px !important;
  font-size: 14px !important;
  font-weight: 500 !important;
  border-radius: 10px !important;
  min-height: 64px !important;
}

.category-grid button:hover,
.alphabet-grid button:hover {
  background: #FECACA !important;
  border-color: #EF4444 !important;
}

/* 스크롤바 */
::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 10px;
}

::-webkit-scrollbar-thumb {
  background: #D1D5DB;
  border-radius: 10px;
}

::-webkit-scrollbar-thumb:hover {
  background: #9CA3AF;
}

/* Hidden star controls */
.hidden-components, #star-controls {
  position: absolute !important;
  width: 1px !important;
  height: 1px !important;
  padding: 0 !important;
  margin: -1px !important;
  overflow: hidden !important;
  clip: rect(0, 0, 0, 0) !important;
  white-space: nowrap !important;
  border: 0 !important;
  opacity: 0 !important;
  pointer-events: none !important;
}

/* 관리자 페이지 버튼 */
button.admin-page-btn {
  background: #EF4444 !important;
  color: white !important;
  border-radius: 12px !important;
  padding: 16px 32px !important;
  font-size: 16px !important;
  font-weight: 600 !important;
  margin-top: 20px !important;
  width: 100% !important;
  max-width: 400px !important;
  margin-left: auto !important;
  margin-right: auto !important;
  display: block !important;
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.3) !important;
  transition: all 0.2s ease !important;
}

button.admin-page-btn:hover {
  background: #DC2626 !important;
  transform: translateY(-2px) !important;
  box-shadow: 0 6px 16px rgba(239, 68, 68, 0.4) !important;
}

/* 관리자 모달 */
.admin-modal-container {
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  width: 100vw !important;
  height: 100vh !important;
  background: rgba(0, 0, 0, 0.7) !important;
  display: flex !important;
  justify-content: center !important;
  align-items: center !important;
  z-index: 9999 !important;
  padding: 20px !important;
}

.admin-modal-content {
  background: white !important;
  border-radius: 16px !important;
  padding: 32px !important;
  max-width: 500px !important;
  width: 100% !important;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3) !important;
}

.admin-dashboard-container {
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  width: 100vw !important;
  height: 100vh !important;
  background: rgba(0, 0, 0, 0.9) !important;
  overflow-y: auto !important;
  z-index: 9999 !important;
  padding: 40px 20px !important;
}

.admin-dashboard-container > div {
  max-width: 1200px !important;
  margin: 0 auto !important;
  background: white !important;
  border-radius: 16px !important;
  padding: 32px !important;
}
"""

JAVASCRIPT = """
<script type="text/javascript">
// localStorage 키
const FAVORITES_KEY = 'cosword_favorites';
const THEME_KEY = 'cosword_theme';

// 테마 관리
function getTheme() {
    return localStorage.getItem(THEME_KEY) || 'dark';
}

function setTheme(theme) {
    localStorage.setItem(THEME_KEY, theme);
    applyTheme(theme);
}

function applyTheme(theme) {
    if (theme === 'light') {
        document.body.classList.add('light-mode');
    } else {
        document.body.classList.remove('light-mode');
    }
    updateThemeButton(theme);
}

function updateThemeButton(theme) {
    const btn = document.querySelector('#theme_toggle_btn button') || 
                document.querySelector('#theme_toggle_btn');
    if (btn) {
        btn.textContent = theme === 'light' ? '☀️' : '🌙';
    }
}

function toggleTheme() {
    const currentTheme = getTheme();
    const newTheme = currentTheme === 'light' ? 'dark' : 'light';
    setTheme(newTheme);
}

// 페이지 로드 시 저장된 테마 적용 (깜빡임 방지)
(function() {
    const savedTheme = getTheme();
    applyTheme(savedTheme);
})();

// localStorage 기반 즐겨찾기 관리

// 즐겨찾기 가져오기
function getFavorites() {
    const stored = localStorage.getItem(FAVORITES_KEY);
    return stored ? JSON.parse(stored) : [];
}

// 즐겨찾기 저장
function saveFavorites(favorites) {
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(favorites));
}

// 즐겨찾기 추가/제거
function toggleFavorite(term) {
    const favorites = getFavorites();
    const index = favorites.indexOf(term);
    
    if (index > -1) {
        favorites.splice(index, 1);
    } else {
        favorites.push(term);
    }
    
    saveFavorites(favorites);
    return favorites.includes(term);
}

// 즐겨찾기 확인
function isFavorite(term) {
    return getFavorites().includes(term);
}

// 별 클릭 핸들러 함수 - localStorage 기반
window.toggleStar = function(term, element) {
    // localStorage에서 토글
    const isFav = toggleFavorite(term);
    
    // UI 업데이트
    element.textContent = isFav ? '⭐' : '☆';
    
    // 현재 보고 있는 페이지가 즐겨찾기 페이지라면 새로고침
    const favoritesGrid = document.querySelector('#favorites_grid');
    if (favoritesGrid && favoritesGrid.style.display !== 'none') {
        updateFavoritesDisplay();
    }
}

// 페이지 로드 시 모든 별 상태 업데이트
function updateAllStars() {
    const favorites = getFavorites();
    document.querySelectorAll('.star-toggle').forEach(star => {
        const term = star.getAttribute('data-term');
        if (term && favorites.includes(term)) {
            star.textContent = '⭐';
        } else {
            star.textContent = '☆';
        }
    });
}

// 즐겨찾기 목록 표시 업데이트
function updateFavoritesDisplay() {
    const favorites = getFavorites();
    const displayElement = document.querySelector('#favorites_list_display');
    
    if (!displayElement) return;
    
    if (favorites.length === 0) {
        displayElement.innerHTML = '<div style="padding: 20px; text-align: center; color: #6B7280;">⭐ 저장된 용어가 없습니다.</div>';
        return;
    }
    
    // Hidden input에 즐겨찾기 목록 전달하여 서버에서 HTML 생성
    const hiddenInput = document.querySelector('#favorites_loader_input textarea') || 
                       document.querySelector('#favorites_loader_input input');
    const hiddenButton = document.querySelector('#favorites_loader_btn button') || 
                        document.querySelector('#favorites_loader_btn');
    
    if (hiddenInput && hiddenButton) {
        hiddenInput.value = JSON.stringify(favorites);
        hiddenInput.dispatchEvent(new Event('input', { bubbles: true }));
        setTimeout(() => hiddenButton.click(), 50);
    }
}

// 즐겨찾기 그리드가 보이는지 확인하는 함수
function isFavoritesGridVisible() {
    const favoritesGrid = document.querySelector('#favorites_grid');
    if (!favoritesGrid) return false;
    
    // Gradio visible 속성 확인 (여러 방법 시도)
    const style = window.getComputedStyle(favoritesGrid);
    const isVisible = style.display !== 'none' && 
                     style.visibility !== 'hidden' && 
                     style.opacity !== '0' &&
                     favoritesGrid.offsetParent !== null;
    return isVisible;
}

// 즐겨찾기 버튼 클릭 감지 및 자동 로드
function setupFavoritesAutoLoad() {
    // 즐겨찾기 버튼 찾기
    const favBtn = document.querySelector('.bookmark-btn-top button') || 
                   document.querySelector('.bookmark-btn-top');
    
    if (favBtn) {
        favBtn.addEventListener('click', () => {
            // 버튼 클릭 후 잠시 대기 (Gradio UI 업데이트 대기)
            setTimeout(() => {
                if (isFavoritesGridVisible()) {
                    updateFavoritesDisplay();
                }
            }, 300);
        });
    }
}

// DOM 변경 감지하여 별 상태 업데이트 및 즐겨찾기 페이지 감지
const observer = new MutationObserver((mutations) => {
    updateAllStars();
    
    // 즐겨찾기 그리드가 표시되면 자동으로 로드
    if (isFavoritesGridVisible()) {
        const displayElement = document.querySelector('#favorites_list_display');
        if (displayElement) {
            const html = displayElement.innerHTML || '';
            // 로딩 중이거나 비어있으면 로드
            if (html.includes('로딩') || html.trim() === '') {
                updateFavoritesDisplay();
            }
        }
    }
});

// 페이지 로드 시 초기화
document.addEventListener('DOMContentLoaded', () => {
    updateAllStars();
    setupFavoritesAutoLoad();  // 즐겨찾기 자동 로드 설정
    
    // DOM 변경 감지 시작
    observer.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ['style']
    });
});

// Gradio 로드 후 초기화
setTimeout(() => {
    updateAllStars();
    applyTheme(getTheme());  // 테마 재적용
    
    // 테마 토글 버튼 이벤트 리스너
    const themeBtn = document.querySelector('#theme_toggle_btn button') || 
                     document.querySelector('#theme_toggle_btn');
    if (themeBtn) {
        themeBtn.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            toggleTheme();
        });
    }
    
    // 즐겨찾기 자동 로드 설정
    setupFavoritesAutoLoad();
    
    observer.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ['style']
    });
}, 1000);
</script>
"""

# ===== 9) 기본 엑셀 파일 자동 로드 =====
DEFAULT_EXCEL_PATH = "default_glossary.xlsx"

def auto_load_default_file():
    """앱 시작 시 기본 엑셀 파일 자동 로드"""
    import os
    if os.path.exists(DEFAULT_EXCEL_PATH):
        try:
            msg, _, main_vis = load_excel_file(DEFAULT_EXCEL_PATH)
            return msg, main_vis, gr.update(visible=False)
        except:
            return "기본 파일 로드 실패. 엑셀 파일을 업로드해주세요.", gr.update(visible=False), gr.update(visible=True)
    return "엑셀 파일을 업로드해주세요.", gr.update(visible=False), gr.update(visible=True)

# ===== 10) Gradio UI 구성 =====
theme = gr.themes.Soft(primary_hue="red", neutral_hue="slate")

with gr.Blocks(title="COSWORD", css=CSS, theme=theme, head=JAVASCRIPT) as demo:
    # 상태 관리
    chat_state = gr.State([])
    favorites_state = gr.State([])
    current_term_state = gr.State(None)
    supplement_mode_state = gr.State(False)
    
    # 파일 업로드 (조건부 표시)
    with gr.Row(visible=True) as upload_section:
        with gr.Column(scale=1):
            file_upload = gr.File(
                label="📁 엑셀 파일 업로드",
                file_types=[".xlsx", ".xls"]
            )
            upload_status = gr.Markdown("엑셀 파일을 업로드하면 용어 데이터베이스가 자동으로 구축됩니다.")
    
    # 메인 레이아웃 (1열 구조)
    main_ui = gr.Column(visible=False)
    
    with main_ui:
        with gr.Column(elem_classes="main-container"):
            # 상단 영역
            with gr.Row():
                with gr.Column(scale=10):
                    # ① COSWORD 로고 (중앙)
                    gr.Image(
                        "cosword_logo.png",
                        show_label=False,
                        show_download_button=False,
                        container=False,
                        elem_classes="header-logo"
                    )
                with gr.Column(scale=1, min_width=120):
                    with gr.Row():
                        # 테마 토글 버튼
                        theme_toggle_btn = gr.Button(
                            "🌙",
                            elem_id="theme_toggle_btn",
                            elem_classes="theme-toggle-btn"
                        )
                        # 우측 상단 북마크 버튼
                        fav_view_btn = gr.Button(
                            "⭐",
                            elem_classes="bookmark-btn-top"
                        )
            
            # ② New Chat 버튼 (전체 너비)
            new_chat_btn = gr.Button("+ New Chat", elem_classes="new-chat-btn")
            
            # ③ 직무분야별 학습 (이미지 버튼)
            category_nav_btn = gr.Button(
                "직무분야별 실무용어 학습하기",
                elem_classes="category-img-btn"
            )
            
            # ④ 알파벳·가나다순 학습 (이미지 버튼)
            alphabet_nav_btn = gr.Button(
                "알파벳·가나다순 실무용어 학습하기",
                elem_classes="alphabet-img-btn"
            )
            
            # 채팅 영역 (홈 화면)
            with gr.Column(visible=True) as chat_area:
                # 챗봇 영역
                chatbot = gr.Chatbot(
                    label=None,
                    height=400,
                    show_copy_button=False,
                    show_share_button=False,
                    type="messages",
                    show_label=False,
                    elem_classes="chatbot",
                    layout="bubble",
                    avatar_images=(None, "cosword_character.png")
                )
                
                # 피드백 버튼들 (말풍선 바로 아래 표시)
                with gr.Row(visible=False) as feedback_row:
                    like_btn = gr.Button("👍 좋아요", size="sm", scale=1)
                    dislike_btn = gr.Button("👎 싫어요", size="sm", scale=1)
                    supplement_btn = gr.Button("📝 용어 설명 보충하기", size="sm", scale=1)
                    star_toggle_btn = gr.Button("⭐ 나의 용어 저장", size="sm", scale=1)
                
                # 피드백 상태 메시지
                feedback_status = gr.Markdown("")
                
                # ⑤ 입력창 "COSWORD에 물어보세요"
                with gr.Row(elem_classes="chat-input"):
                    user_input = gr.Textbox(
                        placeholder="COSWORD에 물어보세요",
                        show_label=False,
                        container=False,
                        scale=10
                    )
                    send_btn = gr.Button("Enter", scale=0, variant="primary")
            
            # 직무분야별 버튼 그리드 (3x3)
            with gr.Column(visible=False) as category_grid:
                gr.Markdown("### 직무분야별 실무용어")
                with gr.Row():
                    cat_btn_1 = gr.Button("R&I", scale=1)
                    cat_btn_2 = gr.Button("생산", scale=1)
                    cat_btn_3 = gr.Button("품질", scale=1)
                with gr.Row():
                    cat_btn_4 = gr.Button("구매/수출/수입", scale=1)
                    cat_btn_5 = gr.Button("영업/마케팅/트렌드", scale=1)
                    cat_btn_6 = gr.Button("디자인", scale=1)
                with gr.Row():
                    cat_btn_7 = gr.Button("IT", scale=1)
                    cat_btn_8 = gr.Button("경영관리", scale=1)
                    cat_btn_9 = gr.Button("HR", scale=1)
                
                # 용어 목록 표시 영역 (스크롤 가능)
                term_list_display = gr.HTML(
                    "",
                    elem_classes="term-list-scroll"
                )
            
            # 알파벳·가나다순 버튼 그리드 (3x3)
            with gr.Column(visible=False) as alphabet_grid:
                with gr.Row():
                    alpha_btn_1 = gr.Button("1-9", scale=1)
                    alpha_btn_2 = gr.Button("A-Z", scale=1)
                    alpha_btn_3 = gr.Button("ㄱ-ㄴ", scale=1)
                with gr.Row():
                    alpha_btn_4 = gr.Button("ㄷ-ㄹ", scale=1)
                    alpha_btn_5 = gr.Button("ㅁ-ㅂ", scale=1)
                    alpha_btn_6 = gr.Button("ㅅ-ㅇ", scale=1)
                with gr.Row():
                    alpha_btn_7 = gr.Button("ㅈ-ㅊ", scale=1)
                    alpha_btn_8 = gr.Button("ㅋ-ㅌ", scale=1)
                    alpha_btn_9 = gr.Button("ㅍ-ㅎ", scale=1)
                
                # 용어 목록 표시 영역 (스크롤 가능)
                alphabet_list_display = gr.HTML(
                    "",
                    elem_classes="term-list-scroll"
                )
            
            # 나만의 실무용어집 그리드
            with gr.Column(visible=False) as favorites_grid:
                # 용어 목록 표시 영역 (스크롤 가능)
                favorites_list_display = gr.HTML(
                    "",
                    elem_classes="term-list-scroll"
                )
            
            # 관리자 버튼
            gr.Markdown("---")
            admin_open_btn = gr.Button(
                "🔐 관리자 전용",
                elem_classes="admin-page-btn",
                size="lg"
            )
            
            # 관리자 모달 (숨김)
            with gr.Column(visible=False, elem_classes="admin-modal-container") as admin_modal:
                with gr.Column(elem_classes="admin-modal-content"):
                    gr.Markdown("### 🔐 관리자 로그인")
                    
                    admin_password_input = gr.Textbox(
                        label="비밀번호",
                        type="password",
                        placeholder="관리자 비밀번호 입력..."
                    )
                    
                    with gr.Row():
                        admin_login_btn = gr.Button("로그인", variant="primary", scale=1)
                        admin_close_btn = gr.Button("취소", scale=1)
                    
                    admin_error = gr.Markdown("", visible=False)
            
            # 관리자 대시보드 (로그인 후 표시)
            with gr.Column(visible=False, elem_classes="admin-dashboard-container") as admin_dashboard:
                with gr.Row():
                    gr.Markdown("## 🛠️ 관리자 대시보드")
                    admin_dashboard_close_btn = gr.Button("❌ 닫기", size="sm", scale=0)
                
                with gr.Tabs():
                    # 탭 1: 피드백 조회
                    with gr.Tab("📊 피드백 조회"):
                        with gr.Row():
                            with gr.Column(scale=2):
                                feedback_stats = gr.Markdown(get_feedback_stats())
                            with gr.Column(scale=1):
                                refresh_feedback_btn = gr.Button("🔄 새로고침", size="sm")
                        
                        feedback_table = gr.Dataframe(
                            value=load_feedback_dataframe(),
                            label="전체 피드백 데이터",
                            interactive=False,
                            wrap=True
                        )
                    
                    # 탭 2: 보충 설명 관리
                    with gr.Tab("✍️ 보충 설명 관리"):
                        gr.Markdown("### 사용자가 제안한 보충 설명을 검토하고 용어 설명을 업데이트할 수 있습니다.")
                        
                        refresh_supplement_btn = gr.Button("🔄 새로고침", size="sm")
                        
                        supplement_table = gr.Dataframe(
                            value=load_supplement_dataframe()[0],
                            label="보충 설명 목록",
                            interactive=False,
                            wrap=True
                        )
                        
                        gr.Markdown("---")
                        gr.Markdown("### 용어 설명 업데이트")
                        
                        with gr.Row():
                            with gr.Column(scale=2):
                                update_term_select = gr.Dropdown(
                                    choices=load_supplement_dataframe()[1],
                                    label="업데이트할 용어 선택",
                                    interactive=True
                                )
                            with gr.Column(scale=3):
                                update_desc_input = gr.Textbox(
                                    label="새로운 설명",
                                    placeholder="새로운 용어 설명을 입력하세요...",
                                    lines=4
                                )
                        
                        update_term_btn = gr.Button("✅ 용어 설명 업데이트", variant="primary")
                        update_result = gr.Markdown("")
                    
                    # 탭 3: 엑셀 업로드
                    with gr.Tab("📁 엑셀 업로드"):
                        gr.Markdown("""
                        ### 새로운 용어 엑셀 파일을 업로드하여 데이터베이스에 추가합니다.
                        
                        - 엑셀 파일에는 "용어"와 "설명" 컬럼이 포함되어야 합니다.
                        - 중복 용어는 자동으로 제외됩니다.
                        """)
                        
                        with gr.Row():
                            with gr.Column(scale=2):
                                admin_excel_file = gr.File(
                                    label="엑셀 파일 선택 (.xlsx)",
                                    file_types=[".xlsx", ".xls"]
                                )
                                
                                upload_excel_btn = gr.Button("📤 업로드 및 병합", variant="primary", size="lg")
                            
                            with gr.Column(scale=1):
                                upload_result = gr.Markdown("")
                                upload_stats = gr.Markdown("")
            
            # Hidden components for star toggle
            with gr.Row(visible=True, elem_classes="hidden-components", elem_id="star-controls"):
                hidden_star_term = gr.Textbox(
                    value="",
                    elem_id="hidden_star_term",
                    container=False,
                    show_label=False,
                    scale=0,
                    min_width=1
                )
                hidden_star_btn = gr.Button(
                    "Toggle",
                    elem_id="hidden_star_btn",
                    size="sm",
                    scale=0,
                    min_width=1
                )
            
            # Hidden components for favorites loader
            with gr.Row(visible=True, elem_classes="hidden-components", elem_id="favorites-loader"):
                favorites_loader_input = gr.Textbox(
                    value="",
                    elem_id="favorites_loader_input",
                    container=False,
                    show_label=False,
                    scale=0,
                    min_width=1
                )
                favorites_loader_btn = gr.Button(
                    "Load",
                    elem_id="favorites_loader_btn",
                    size="sm",
                    scale=0,
                    min_width=1
                )
    
    # ===== 이벤트 바인딩 =====
    
    # 앱 로드 시 기본 파일 자동 로드
    demo.load(
        fn=auto_load_default_file,
        outputs=[upload_status, main_ui, upload_section]
    )
    
    # 파일 업로드
    file_upload.change(
        fn=lambda f: (load_excel_file(f)[0], load_excel_file(f)[2], gr.update(visible=False)),
        inputs=[file_upload],
        outputs=[upload_status, main_ui, upload_section]
    )
    
    # 검색
    def search_with_placeholder_reset(query, chat_history, favorites, supplement_mode, current_term):
        """검색 후 플레이스홀더 원래대로 복원"""
        # 보충 모드일 때
        if supplement_mode and query:
            # 보충 내용을 데이터베이스에 저장 (텍스트 포함)
            save_feedback_to_db(current_term, 'supplement', query)
            
            return (
                chat_history,  # chatbot (변경 없음)
                gr.update(value="", placeholder="COSWORD에 물어보세요"),  # user_input (플레이스홀더 복원)
                gr.update(),  # feedback_row (변경 없음)
                current_term,  # current_term_state (유지)
                gr.update(),  # star_toggle_btn (변경 없음)
                False,  # supplement_mode (비활성화)
                "용어 설명을 보충했습니다."  # feedback_status
            )
        
        # 일반 검색 모드
        result = search_and_add_to_chat(query, chat_history, favorites)
        # result: (chatbot, user_input, feedback_row, current_term_state, star_toggle_btn)
        return (
            result[0],  # chatbot
            gr.update(value="", placeholder="COSWORD에 물어보세요"),  # user_input (플레이스홀더 복원)
            result[2],  # feedback_row
            result[3],  # current_term_state
            result[4],  # star_toggle_btn
            False,  # supplement_mode (비활성화)
            ""  # feedback_status (일반 검색 시에는 빈 문자열)
        )
    
    send_btn.click(
        fn=search_with_placeholder_reset,
        inputs=[user_input, chatbot, favorites_state, supplement_mode_state, current_term_state],
        outputs=[chatbot, user_input, feedback_row, current_term_state, star_toggle_btn, supplement_mode_state, feedback_status]
    )
    
    user_input.submit(
        fn=search_with_placeholder_reset,
        inputs=[user_input, chatbot, favorites_state, supplement_mode_state, current_term_state],
        outputs=[chatbot, user_input, feedback_row, current_term_state, star_toggle_btn, supplement_mode_state, feedback_status]
    )
    
    # New Chat (홈 화면으로 복귀)
    def reset_to_home(chat_history):
        """홈 화면으로 복귀 - 플레이스홀더도 원래대로 복원"""
        return (
            [],  # chatbot
            gr.update(value="", placeholder="COSWORD에 물어보세요"),  # user_input (플레이스홀더 복원)
            gr.update(visible=False),  # feedback_row
            "",  # current_term_state
            gr.update(value="⭐ 나의 용어 저장"),  # star_toggle_btn
            gr.update(visible=True),  # chat_area
            gr.update(visible=False),  # category_grid
            gr.update(visible=False),  # alphabet_grid
            gr.update(visible=False)  # favorites_grid
        )
    
    new_chat_btn.click(
        fn=reset_to_home,
        inputs=[chatbot],
        outputs=[chatbot, user_input, feedback_row, current_term_state, star_toggle_btn, chat_area, category_grid, alphabet_grid, favorites_grid]
    )
    
    # 피드백 버튼들
    like_btn.click(
        fn=handle_like,
        inputs=[current_term_state],
        outputs=[feedback_status]
    )
    
    dislike_btn.click(
        fn=handle_dislike,
        inputs=[current_term_state],
        outputs=[feedback_status]
    )
    
    supplement_btn.click(
        fn=handle_supplement,
        outputs=[feedback_status, user_input, supplement_mode_state]
    )
    
    # 직무분야 네비게이션 (채팅창 숨기고 카테고리 그리드 표시)
    def show_category_grid():
        """채팅창 숨기고 카테고리 그리드 표시"""
        return gr.update(visible=False), gr.update(visible=True), gr.update(visible=False), gr.update(visible=False)
    
    category_nav_btn.click(
        fn=show_category_grid,
        outputs=[chat_area, category_grid, alphabet_grid, favorites_grid]
    )
    
    # 카테고리 버튼 클릭 이벤트 (9개)
    cat_buttons = [cat_btn_1, cat_btn_2, cat_btn_3, cat_btn_4, cat_btn_5, cat_btn_6, cat_btn_7, cat_btn_8, cat_btn_9]
    cat_labels = ["R&I", "생산", "품질", "구매/수출/수입", "영업/마케팅/트렌드", "디자인", "IT", "경영관리", "HR"]
    current_category_state = gr.State(None)
    
    for btn, label in zip(cat_buttons, cat_labels):
        btn.click(
            fn=lambda f, l=label: (filter_by_category(l, f), l),
            inputs=[favorites_state],
            outputs=[term_list_display, current_category_state]
        )
    
    # 알파벳·가나다순 네비게이션 (그리드 토글)
    def toggle_alphabet_grid(current_visible):
        """알파벳 그리드 토글"""
        return gr.update(visible=False), gr.update(visible=not current_visible), gr.update(visible=False), not current_visible
    
    alphabet_nav_btn.click(
        fn=toggle_alphabet_grid,
        inputs=[gr.State(False)],
        outputs=[category_grid, alphabet_grid, favorites_grid, gr.State()]
    )
    
    # 알파벳 버튼 클릭 이벤트 (9개)
    alpha_buttons = [alpha_btn_1, alpha_btn_2, alpha_btn_3, alpha_btn_4, alpha_btn_5, alpha_btn_6, alpha_btn_7, alpha_btn_8, alpha_btn_9]
    alpha_labels = ["1-9", "A-Z", "ㄱ-ㄴ", "ㄷ-ㄹ", "ㅁ-ㅂ", "ㅅ-ㅇ", "ㅈ-ㅊ", "ㅋ-ㅌ", "ㅍ-ㅎ"]
    current_alpha_state = gr.State(None)
    
    for btn, label in zip(alpha_buttons, alpha_labels):
        btn.click(
            fn=lambda f, l=label: (filter_by_alphabet(l, f), l),
            inputs=[favorites_state],
            outputs=[alphabet_list_display, current_alpha_state]
        )
    
    # 즐겨찾기 토글
    star_toggle_btn.click(
        fn=toggle_favorite,
        inputs=[current_term_state, favorites_state],
        outputs=[favorites_state, star_toggle_btn, feedback_status]
    )
    
    # Hidden star button click handler
    def handle_star_toggle_from_grid(term, favorites, current_cat, current_alpha):
        """카드의 별 클릭 시 즐겨찾기 토글"""
        if not term:
            return favorites, "", ""
        
        # 즐겨찾기 토글
        if term in favorites:
            favorites.remove(term)
        else:
            favorites.append(term)
        
        # 현재 보고 있는 그리드 업데이트
        cat_html = ""
        alpha_html = ""
        
        if current_cat:
            cat_html = filter_by_category(current_cat, favorites)
        
        if current_alpha:
            alpha_html = filter_by_alphabet(current_alpha, favorites)
        
        return favorites, cat_html, alpha_html
    
    hidden_star_btn.click(
        fn=handle_star_toggle_from_grid,
        inputs=[hidden_star_term, favorites_state, current_category_state, current_alpha_state],
        outputs=[favorites_state, term_list_display, alphabet_list_display]
    )
    
    # 즐겨찾기 보기 (그리드 전환)
    def show_favorites_grid():
        """즐겨찾기 그리드 표시 (localStorage 기반)"""
        return (
            gr.update(visible=False),  # chat_area
            gr.update(visible=False),  # category_grid
            gr.update(visible=False),  # alphabet_grid
            gr.update(visible=True),   # favorites_grid
            '<div style="padding: 20px; text-align: center; color: #6B7280;">⭐ 로딩 중...</div>'  # favorites_list_display
        )
    
    # favorites_loader 이벤트 (localStorage에서 받은 데이터로 HTML 생성)
    favorites_loader_btn.click(
        fn=show_favorites_from_json,
        inputs=[favorites_loader_input],
        outputs=[favorites_list_display]
    )
    
    fav_view_btn.click(
        fn=show_favorites_grid,
        inputs=[],
        outputs=[chat_area, category_grid, alphabet_grid, favorites_grid, favorites_list_display]
    )
    
    # ===== 관리자 섹션 이벤트 =====
    
    # 관리자 모달 열기
    admin_open_btn.click(
        fn=lambda: gr.update(visible=True),
        inputs=[],
        outputs=[admin_modal]
    )
    
    # 관리자 모달 닫기
    admin_close_btn.click(
        fn=lambda: (gr.update(visible=False), gr.update(value=""), gr.update(value="", visible=False)),
        inputs=[],
        outputs=[admin_modal, admin_password_input, admin_error]
    )
    
    # 관리자 로그인
    def admin_login(password):
        is_valid, dashboard_update, error_msg = verify_admin_password(password)
        if is_valid:
            return dashboard_update, gr.update(visible=False), gr.update(value=""), gr.update(value="", visible=False)
        else:
            return gr.update(visible=False), gr.update(visible=True), gr.update(value=""), gr.update(value=error_msg, visible=True)
    
    admin_login_btn.click(
        fn=admin_login,
        inputs=[admin_password_input],
        outputs=[admin_dashboard, admin_modal, admin_password_input, admin_error]
    )
    
    # 피드백 새로고침
    def refresh_feedback_data():
        return load_feedback_dataframe(), get_feedback_stats()
    
    refresh_feedback_btn.click(
        fn=refresh_feedback_data,
        inputs=[],
        outputs=[feedback_table, feedback_stats]
    )
    
    # 보충 설명 새로고침
    def refresh_supplement_data():
        df, terms = load_supplement_dataframe()
        return df, gr.update(choices=terms, value=terms[0] if terms else None)
    
    refresh_supplement_btn.click(
        fn=refresh_supplement_data,
        inputs=[],
        outputs=[supplement_table, update_term_select]
    )
    
    # 용어 설명 업데이트
    update_term_btn.click(
        fn=update_term_description,
        inputs=[update_term_select, update_desc_input],
        outputs=[update_result]
    )
    
    # 엑셀 업로드
    upload_excel_btn.click(
        fn=merge_excel_file,
        inputs=[admin_excel_file],
        outputs=[upload_result, upload_stats]
    )
    
    # 관리자 대시보드 닫기
    admin_dashboard_close_btn.click(
        fn=lambda: gr.update(visible=False),
        inputs=[],
        outputs=[admin_dashboard]
    )

# 앱 실행
if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=5000)

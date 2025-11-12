"""
COSWORD 공통 데이터 및 유틸리티 모듈
app.py와 admin.py에서 공유하는 함수들
"""

import os
import re
import unicodedata
import pandas as pd
import psycopg2
from jamo import h2j, j2hcj

# ===== 전역 변수 =====
term_index = {}
df_std = None
ALL_TERMS = []
CATEGORIES = []

# ===== 1) 데이터베이스 유틸리티 =====

def get_db_connection():
    """PostgreSQL 연결"""
    return psycopg2.connect(os.environ['DATABASE_URL'])

def create_feedback_table():
    """피드백 테이블 생성 (없으면)"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id SERIAL PRIMARY KEY,
                term TEXT NOT NULL,
                feedback_type TEXT NOT NULL,
                supplement_text TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        cur.close()
        conn.close()
        return True
    except Exception as e:
        print(f"테이블 생성 오류: {e}")
        return False

def get_all_feedback():
    """모든 피드백 데이터 조회"""
    try:
        conn = get_db_connection()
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

def get_supplement_feedback():
    """보충 설명만 조회"""
    try:
        conn = get_db_connection()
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
        return rows
    except Exception as e:
        print(f"보충 설명 조회 오류: {e}")
        return []

def save_feedback_to_db(term, feedback_type, supplement_text=None):
    """피드백 저장"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        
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

# ===== 2) 텍스트 정규화 =====

def normalize_search_key(s):
    """검색 키 정규화"""
    s2 = unicodedata.normalize('NFKC', s)
    s2 = s2.lower()
    s2 = re.sub(r'[\s\-_/·,.\(\)\[\]]+', '', s2)
    return s2

def kor_bucket(term):
    """한글 초성 그룹화"""
    if not term:
        return "기타"
    first_char = term[0]
    if not ('가' <= first_char <= '힣'):
        return "기타"
    
    jamo_str = j2hcj(h2j(first_char))
    if not jamo_str:
        return "기타"
    
    cho = jamo_str[0]
    cho_list = ['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ']
    return cho if cho in cho_list else "기타"

# ===== 3) 엑셀 로딩 =====

def load_excel_data(file_path):
    """
    엑셀 파일을 로드하여 term_index, df_std, ALL_TERMS, CATEGORIES 업데이트
    Returns: (success: bool, message: str, stats: dict)
    """
    global term_index, df_std, ALL_TERMS, CATEGORIES
    
    try:
        # 엑셀 파일 읽기
        xls = pd.ExcelFile(file_path, engine='openpyxl')
        
        all_data = []
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            
            # 용어와 설명 컬럼 찾기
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
                        all_data.append({
                            "term": str(term).strip(),
                            "desc": str(desc).strip(),
                            "cat": str(cat).strip() if pd.notna(cat) else ""
                        })
        
        if not all_data:
            return False, "엑셀 파일에서 용어와 설명을 찾을 수 없습니다.", {}
        
        # term_index 구축
        term_index.clear()
        for entry in all_data:
            key = normalize_search_key(entry["term"])
            if key not in term_index:
                term_index[key] = []
            term_index[key].append(entry)
        
        # DataFrame 생성
        df_std = pd.DataFrame(all_data)
        
        # ALL_TERMS, CATEGORIES 업데이트
        ALL_TERMS = sorted(set([e["term"] for e in all_data]))
        CATEGORIES = sorted(set([e["cat"] for e in all_data if e["cat"]]))
        
        stats = {
            "total_terms": len(all_data),
            "unique_terms": len(term_index),
            "categories": len(CATEGORIES)
        }
        
        return True, f"✅ {stats['total_terms']}개 용어 로드 완료!", stats
        
    except Exception as e:
        return False, f"❌ 엑셀 로드 실패: {str(e)}", {}

def merge_excel_data(new_file_path, remove_duplicates=True):
    """
    새 엑셀 파일을 기존 데이터와 병합
    remove_duplicates=True면 중복 용어 제거
    Returns: (success: bool, message: str, stats: dict)
    """
    global term_index, df_std, ALL_TERMS, CATEGORIES
    
    try:
        # 기존 데이터 백업
        old_term_index = term_index.copy()
        old_count = len(term_index)
        
        # 새 파일 로드
        xls = pd.ExcelFile(new_file_path, engine='openpyxl')
        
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
            return False, "새 엑셀 파일에서 용어를 찾을 수 없습니다.", {}
        
        # 중복 제거 (선택적)
        added_count = 0
        skipped_count = 0
        
        for entry in new_data:
            key = normalize_search_key(entry["term"])
            
            if remove_duplicates and key in term_index:
                skipped_count += 1
                continue
            
            if key not in term_index:
                term_index[key] = []
            term_index[key].append(entry)
            added_count += 1
        
        # DataFrame 재생성
        all_entries = []
        for entries in term_index.values():
            all_entries.extend(entries)
        
        df_std = pd.DataFrame(all_entries)
        ALL_TERMS = sorted(set([e["term"] for e in all_entries]))
        CATEGORIES = sorted(set([e["cat"] for e in all_entries if e["cat"]]))
        
        stats = {
            "added": added_count,
            "skipped": skipped_count,
            "total": len(term_index)
        }
        
        message = f"✅ {added_count}개 용어 추가"
        if skipped_count > 0:
            message += f", {skipped_count}개 중복 제외"
        
        return True, message, stats
        
    except Exception as e:
        # 오류 시 기존 데이터 복원
        term_index = old_term_index
        return False, f"❌ 병합 실패: {str(e)}", {}

# ===== 4) 용어 업데이트 =====

def update_term_description(term, new_description):
    """용어 설명 업데이트"""
    global term_index, df_std
    
    try:
        key = normalize_search_key(term)
        
        if key not in term_index:
            return False, "용어를 찾을 수 없습니다."
        
        # term_index 업데이트
        for entry in term_index[key]:
            if entry["term"] == term:
                entry["desc"] = new_description
                break
        
        # DataFrame 재생성
        all_entries = []
        for entries in term_index.values():
            all_entries.extend(entries)
        
        df_std = pd.DataFrame(all_entries)
        
        return True, "✅ 용어 설명이 업데이트되었습니다."
        
    except Exception as e:
        return False, f"❌ 업데이트 실패: {str(e)}"

# ===== 초기화 =====
create_feedback_table()

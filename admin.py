"""
COSWORD 관리자 페이지
- 피드백 조회
- 보충 설명 관리
- 엑셀 업로드 및 중복 제거
"""

import gradio as gr
import pandas as pd
from datetime import datetime
import shared_data

# ===== 보안: 비밀번호 확인 =====
ADMIN_PASSWORD = "112210083"

def verify_password(password):
    """비밀번호 검증"""
    if password == ADMIN_PASSWORD:
        return gr.update(visible=False), gr.update(visible=True), ""
    else:
        return gr.update(visible=True), gr.update(visible=False), "❌ 비밀번호가 틀렸습니다."

# ===== 1) 피드백 데이터 조회 =====

def load_feedback_data():
    """모든 피드백 데이터를 DataFrame으로 반환"""
    rows = shared_data.get_all_feedback()
    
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
    """피드백 통계"""
    rows = shared_data.get_all_feedback()
    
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

# ===== 2) 보충 설명 관리 =====

def load_supplements():
    """보충 설명 목록 조회"""
    rows = shared_data.get_supplement_feedback()
    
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

def update_term_from_supplement(term, supplement_text):
    """보충 설명으로 용어 설명 업데이트"""
    if not term or not supplement_text:
        return "❌ 용어와 보충 설명을 입력해주세요."
    
    success, message = shared_data.update_term_description(term, supplement_text)
    return message

# ===== 3) 엑셀 업로드 =====

def upload_excel(file, remove_duplicates):
    """엑셀 파일 업로드 및 병합"""
    if file is None:
        return "❌ 파일을 선택해주세요.", ""
    
    try:
        # 파일 경로 처리
        file_path = file.name if hasattr(file, 'name') else file
        
        # 데이터 병합
        success, message, stats = shared_data.merge_excel_data(file_path, remove_duplicates)
        
        if success:
            stats_text = f"""
            ✅ 업로드 완료!
            
            - 추가된 용어: {stats['added']}개
            - 중복 제외: {stats['skipped']}개
            - 전체 용어: {stats['total']}개
            """
            return message, stats_text
        else:
            return message, ""
            
    except Exception as e:
        return f"❌ 오류: {str(e)}", ""

def refresh_feedback():
    """피드백 데이터 새로고침"""
    df = load_feedback_data()
    stats = get_feedback_stats()
    return df, stats

def refresh_supplements():
    """보충 설명 데이터 새로고침"""
    df, terms = load_supplements()
    return df, gr.update(choices=terms, value=terms[0] if terms else None)

# ===== UI 구성 =====

CSS = """
.admin-container {
    max-width: 1400px;
    margin: 0 auto;
    padding: 20px;
}

.stats-box {
    background: #F3F4F6;
    padding: 20px;
    border-radius: 12px;
    margin-bottom: 20px;
}

.password-box {
    max-width: 400px;
    margin: 100px auto;
    padding: 40px;
    background: white;
    border-radius: 16px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
}

h1 {
    color: #EF4444;
    text-align: center;
}

.dataframe {
    font-size: 14px;
}
"""

with gr.Blocks(title="COSWORD 관리자", css=CSS, theme=gr.themes.Soft(primary_hue="red")) as demo:
    
    # 비밀번호 입력 화면
    with gr.Column(visible=True, elem_classes="password-box") as password_screen:
        gr.Markdown("# 🔐 COSWORD 관리자 페이지")
        gr.Markdown("### 관리자 비밀번호를 입력하세요")
        
        password_input = gr.Textbox(
            label="비밀번호",
            type="password",
            placeholder="비밀번호 입력..."
        )
        password_error = gr.Markdown("")
        login_btn = gr.Button("로그인", variant="primary", size="lg")
    
    # 관리자 대시보드 (로그인 후 표시)
    with gr.Column(visible=False, elem_classes="admin-container") as admin_dashboard:
        gr.Markdown("# 🛠️ COSWORD 관리자 대시보드")
        
        with gr.Tabs():
            # ===== 탭 1: 피드백 조회 =====
            with gr.Tab("📊 피드백 조회"):
                with gr.Row():
                    with gr.Column(scale=2):
                        stats_display = gr.Markdown(get_feedback_stats())
                    with gr.Column(scale=1):
                        refresh_feedback_btn = gr.Button("🔄 새로고침", size="sm")
                
                feedback_table = gr.Dataframe(
                    value=load_feedback_data(),
                    label="전체 피드백 데이터",
                    interactive=False,
                    wrap=True
                )
            
            # ===== 탭 2: 보충 설명 관리 =====
            with gr.Tab("✍️ 보충 설명 관리"):
                gr.Markdown("""
                ### 사용자가 제안한 보충 설명을 검토하고 용어 설명을 업데이트할 수 있습니다.
                """)
                
                refresh_supplement_btn = gr.Button("🔄 새로고침", size="sm")
                
                supplement_table = gr.Dataframe(
                    value=load_supplements()[0],
                    label="보충 설명 목록",
                    interactive=False,
                    wrap=True
                )
                
                gr.Markdown("---")
                gr.Markdown("### 용어 설명 업데이트")
                
                with gr.Row():
                    with gr.Column(scale=2):
                        update_term_select = gr.Dropdown(
                            choices=load_supplements()[1],
                            label="업데이트할 용어 선택",
                            interactive=True
                        )
                    with gr.Column(scale=3):
                        update_desc_input = gr.Textbox(
                            label="새로운 설명",
                            placeholder="새로운 용어 설명을 입력하세요...",
                            lines=4
                        )
                
                update_btn = gr.Button("✅ 용어 설명 업데이트", variant="primary")
                update_result = gr.Markdown("")
            
            # ===== 탭 3: 엑셀 업로드 =====
            with gr.Tab("📁 엑셀 업로드"):
                gr.Markdown("""
                ### 새로운 용어 엑셀 파일을 업로드하여 데이터베이스에 추가합니다.
                
                - 엑셀 파일에는 "용어"와 "설명" 컬럼이 포함되어야 합니다.
                - 중복 제거 옵션을 선택하면 기존 용어와 중복되는 항목은 자동으로 제외됩니다.
                """)
                
                with gr.Row():
                    with gr.Column(scale=2):
                        excel_file = gr.File(
                            label="엑셀 파일 선택 (.xlsx)",
                            file_types=[".xlsx", ".xls"]
                        )
                        
                        remove_dup_check = gr.Checkbox(
                            label="중복 용어 자동 제거",
                            value=True
                        )
                        
                        upload_btn = gr.Button("📤 업로드 및 병합", variant="primary", size="lg")
                    
                    with gr.Column(scale=1):
                        upload_result = gr.Markdown("")
                        upload_stats = gr.Markdown("")
    
    # ===== 이벤트 바인딩 =====
    
    # 로그인
    login_btn.click(
        fn=verify_password,
        inputs=[password_input],
        outputs=[password_screen, admin_dashboard, password_error]
    )
    
    # 피드백 새로고침
    refresh_feedback_btn.click(
        fn=refresh_feedback,
        inputs=[],
        outputs=[feedback_table, stats_display]
    )
    
    # 보충 설명 새로고침
    refresh_supplement_btn.click(
        fn=refresh_supplements,
        inputs=[],
        outputs=[supplement_table, update_term_select]
    )
    
    # 용어 업데이트
    update_btn.click(
        fn=update_term_from_supplement,
        inputs=[update_term_select, update_desc_input],
        outputs=[update_result]
    )
    
    # 엑셀 업로드
    upload_btn.click(
        fn=upload_excel,
        inputs=[excel_file, remove_dup_check],
        outputs=[upload_result, upload_stats]
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=5001)

import base64
import json
from collections import Counter
from copy import deepcopy

import streamlit as st


def render(seeds, ai, parse):
    st.set_page_config(page_title='美「跡」可循', layout='wide')
    st.title('美「跡」可循')
    st.caption('AI Customer 360｜僅使用虛構資料')
    if 'cases' not in st.session_state:
        st.session_state.cases = [dict(row, reviewed=False) for row in deepcopy(list(seeds.values()))]
    cases = st.session_state.cases

    with st.sidebar:
        page = st.radio('功能', ['營運儀表板', '資料匯入與 AI', '客戶全景與複核', '智慧搜尋', '分群與洞察', '效益與治理'])
        key = st.text_input('API Key', type='password')
        model = st.text_input('模型', 'gpt-4.1-mini')
        consent = st.checkbox('確認僅使用虛構資料，允許傳送至 AI API')
    options = {'key': key, 'model': model, 'consent': consent}

    def table(records):
        st.dataframe([
            {'客戶': row['id'] + ' ' + row.get('name', ''), '摘要': row['summary'], '標籤': '、'.join(row['tags'])}
            for row in records
        ], hide_index=True)

    def extract(note, images=()):
        result = parse(ai(options, '僅依虛構資料萃取，不猜測、不診斷。圖片僅轉錄文字。'
                          '回傳純 JSON，summary 為繁體中文摘要，tags 為字串陣列。資料：' + note, images))
        if not isinstance(result['summary'], str) or not isinstance(result['tags'], list) or not all(
            isinstance(tag, str) for tag in result['tags']
        ):
            raise ValueError('AI 回傳格式錯誤')
        return result

    st.header(page)
    counts = Counter(tag for row in cases for tag in row['tags'])
    if page == '營運儀表板':
        customers, reviewed, total = st.columns(3)
        customers.metric('客戶數', len(cases))
        reviewed.metric('已複核', sum(row['reviewed'] for row in cases))
        total.metric('案例累計消費', f"NT$ {sum(row.get('total', 0) for row in cases):,}")
        table(cases)
        if counts:
            st.bar_chart({'標籤': list(counts), '次數': list(counts.values())}, x='標籤', y='次數')
    elif page == '資料匯入與 AI':
        case_id = st.text_input('新客戶代碼', 'C04-0001').strip()
        note = st.text_area('虛構諮詢或療程紀錄')
        text_file = st.file_uploader('文字檔', type=['txt'])
        files = st.file_uploader('虛構圖片', type=['png', 'jpg', 'jpeg'], accept_multiple_files=True)
        if st.button('AI 萃取並儲存'):
            try:
                if not case_id or any(row['id'] == case_id for row in cases):
                    raise ValueError('請輸入未使用的客戶代碼')
                if text_file:
                    note += '\n' + text_file.getvalue().decode('utf-8-sig')
                if sum(file.size for file in files) > 14_000_000:
                    raise ValueError('圖片合計超過 14 MB')
                images = [
                    f"data:{file.type};base64,{base64.b64encode(file.getvalue()).decode('ascii')}"
                    for file in files
                ]
                result = extract(note, images)
                cases.append(dict(result, id=case_id, note=note, reviewed=False))
                st.success('已儲存，請至客戶全景複核。')
                st.text(result['summary'])
            except (ValueError, KeyError, OSError) as error:
                st.error(str(error))
    elif page == '客戶全景與複核':
        by_label = {' '.join(filter(None, [row['id'], row.get('name')])): row for row in cases}
        row = by_label[st.selectbox('客戶', list(by_label))]
        case_id = row['id']
        st.caption('已複核' if row['reviewed'] else '待複核')
        summary_key, tags_key = f'summary_{case_id}', f'tags_{case_id}'
        if st.button('重新 AI 分析'):
            try:
                result = extract(row['note'])
                st.session_state[summary_key] = result['summary']
                st.session_state[tags_key] = '、'.join(result['tags'])
            except (ValueError, KeyError, OSError) as error:
                st.error(str(error))
        summary = st.text_area('摘要', value=row['summary'], key=summary_key)
        tags = st.text_input('標籤（以頓號分隔）', value='、'.join(row['tags']), key=tags_key)
        if st.button('確認並儲存修正'):
            row.update(summary=summary, tags=[tag.strip() for tag in tags.split('、') if tag.strip()], reviewed=True)
            st.rerun()
        for title, body in row.get('blocks', {'原始歷程': row['note']}).items():
            with st.expander(title):
                st.text(body)
        for field, title in [('service', '服務建議'), ('insight', '商業洞見')]:
            if row.get(field):
                with st.expander(title):
                    st.text(row[field])
    elif page == '智慧搜尋':
        query = st.text_input('搜尋案例')
        if st.button('AI 自然語言搜尋'):
            try:
                labels = [(row['id'], row['tags']) for row in cases]
                found = parse(ai(options, '依匿名標籤搜尋。回傳符合代碼的純 JSON 陣列，不猜測。查詢：'
                                 + query + '\n' + json.dumps(labels, ensure_ascii=False)))
                table([row for row in cases if row['id'] in found])
            except (ValueError, TypeError, OSError) as error:
                st.error(str(error))
        else:
            table([row for row in cases if query.casefold() in ' '.join(
                [row['id'], row.get('name', ''), row['note'], row['summary'], *row['tags']]
            ).casefold()])
    elif page == '分群與洞察':
        tags = st.multiselect('標籤', sorted(counts))
        table([row for row in cases if all(tag in row['tags'] for tag in tags)])
        if st.button('生成 AI 經營洞察'):
            try:
                st.text(ai(options, '依匿名標籤統計提出三項經營改善假設及驗證方式，不作醫療建議：'
                           + json.dumps(counts, ensure_ascii=False)))
            except (ValueError, OSError) as error:
                st.error(str(error))
    else:
        st.write('規畫目標：查找時間縮短 75%、歷史療程完整率至少 90%、分群標籤覆蓋率至少 80%。')
        st.write('只使用虛構資料，所有 AI 結果須人工複核。匯入與複核保留在目前的瀏覽器工作階段。')


if __name__ == '__main__':
    from app import SEEDS, ai, parse

    render(SEEDS, ai, parse)

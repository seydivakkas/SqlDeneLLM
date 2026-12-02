import streamlit as st
from sqldene.rag import catalog, Hybrid, retrieve
from sqldene.runtime import live_catalog, generate, execute

st.set_page_config(page_title='SqlDeneLLM',layout='wide')
st.title('SqlDeneLLM — Türkçe Text-to-SQL Laboratuvarı')
st.caption('PostgreSQL verileri bilir, RAG veritabanını tanır, MeMo iş kurallarını öğrenir, Qwen SQL üretir.')
mode=st.sidebar.radio('Deney',['demo','base','rag','memo'],format_func=lambda x:{'demo':'RAG önizleme (sentetik)','base':'E0: Şema + Qwen','rag':'E1: 4 bileşenli RAG + Qwen','memo':'E2: RAG + ayrı MeMo + Qwen'}[x])
question=st.text_area('Türkçe soru','Kasım 2026\'da müşteri başına ciro ne kadar?')
@st.cache_resource
def get_hybrid(demo): return Hybrid(demo=demo)
if st.button('Çalıştır') and question.strip():
    try:
        data=catalog() if mode=='demo' else live_catalog()
        context=retrieve(question,data,get_hybrid(mode=='demo') if mode!='base' else None,mode)
        if mode=='demo':
            st.warning('Önizleme: karakter trigram benzerliği kullanılır; gerçek embedding, LLM veya DB çalıştırılmaz.')
            st.json(context)
        else:
            sql,context=generate(question,context,mode)
            st.subheader('Getirilen bağlam'); st.json(context)
            st.subheader('Üretilen SQL'); st.code(sql,language='sql')
            cols,rows=execute(sql,data['tables'])
            st.subheader('Gerçek PostgreSQL sonucu')
            import pandas as pd
            frame=pd.DataFrame(rows,columns=cols); st.dataframe(frame)
            if len(cols)==2 and len(rows)>0:
                numbers=pd.to_numeric(frame.iloc[:,1],errors='coerce')
                if numbers.notna().all():
                    plot=frame.copy(); plot.iloc[:,1]=numbers; st.bar_chart(plot,x=cols[0],y=cols[1])
            st.download_button('CSV indir',frame.to_csv(index=False).encode('utf-8-sig'),'sonuc.csv')
    except Exception as exc: st.error(str(exc))


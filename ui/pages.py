import io
import json
import csv
import zipfile
from collections import Counter
from pathlib import Path
import pandas as pd
import streamlit as st
from benchmark.data_factory import generate as fixtures, FIELDS, SEEDS
from benchmark.cases import cases
from benchmark.robustness import variants
from sqldene.rag import catalog, Hybrid, retrieve, graph_expand, bm25, grams, cosine
from sqldene.runtime import live_catalog, generate, execute, validate
from sqldene.reflection import splits
from sqldene.evaluate import normalize
from benchmark.run import equal
from .evidence import parse_report, summary, load_local

ACTIONS='https://github.com/seydivakkas/SqlDeneLLM/actions/workflows/benchmark.yml'
MODES={'base':'E0 — Qwen','rag':'E1 — Qwen + RAG','memo':'E2 — Qwen + RAG + MeMo','demo':'Sentetik RAG önizleme'}

@st.cache_resource
def hybrid(demo=False):
    return Hybrid(demo=demo)

def source(key):
    choice=st.radio('Katalog kaynağı',['Sentetik katalog','Canlı PostgreSQL'],horizontal=True,key=key)
    return live_catalog() if choice=='Canlı PostgreSQL' else catalog()

def json_download(label,name,data):
    st.download_button(label,json.dumps(data,ensure_ascii=False,indent=2,default=str).encode('utf-8'),name,mime='application/json')

def reports():
    return st.session_state.get('reports',{})

def table_of_reports(data):
    if not data:
        st.info('Henüz rapor yüklenmedi. Benchmark Dashboard ekranından aynı çalıştırmaya ait JSON dosyalarını seçin.')
        return
    rows=[]
    for d in data.values():
        s=summary(d); rows.append({'Mimari':MODES.get(s['mode'],'Oracle'),'Kapsam':s['scope'],'Doğru':s['passed'],'Toplam':s['n'],'Oran (%)':None if s['accuracy'] is None else round(s['accuracy']*100,2)})
    st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)

def dashboard():
    c=catalog()
    cols=st.columns(4)
    for col,label,value in zip(cols,['Tablo','FK ilişkisi','İş kuralı','Gold soru'],[len(c['tables']),len(c['edges']),len(c['rules']),len(cases())]):
        col.metric(label,value)
    st.subheader('Deney sonuçları')
    table_of_reports(reports())
    st.markdown('**İşlem hattı:** Veri → PostgreSQL → RAG + MeMo → Qwen → SQL doğrulama → Sonuç')
    st.link_button('GitHub deneylerini aç',ACTIONS)

def datasets():
    seed=st.selectbox('Sentetik veri dağılımı',SEEDS)
    st.caption('CSV oluşturma PostgreSQL içeriğini değiştirmez.')
    if st.button('Veri setini üret'):
        rows=fixtures(seed); buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for name,fields in FIELDS.items():
                s=io.StringIO(newline=''); w=csv.writer(s); w.writerow(fields); w.writerows(rows[name]); z.writestr(name+'.csv',s.getvalue().encode('utf-8'))
        st.session_state['dataset_bundle']=(seed,buf.getvalue(),{k:len(v) for k,v in rows.items()},{k:v[:10] for k,v in rows.items()})
    bundle=st.session_state.get('dataset_bundle')
    if bundle and bundle[0]==seed:
        st.metric('Kayıt',sum(bundle[2].values()))
        st.dataframe(pd.DataFrame(list(bundle[2].items()),columns=['Tablo','Kayıt']),hide_index=True)
        name=st.selectbox('Önizleme tablosu',list(FIELDS))
        st.dataframe(pd.DataFrame(bundle[3][name],columns=FIELDS[name]),hide_index=True)
        st.download_button('CSV ZIP indir',bundle[1],f'seed_{seed}.zip','application/zip')
    if st.button('Canlı tablo kayıt sayılarını kontrol et'):
        c=live_catalog()
        rows=[(t,execute(f'SELECT COUNT(*) FROM lab.{t}',c['tables'])[1][0][0]) for t in c['tables']]
        st.dataframe(pd.DataFrame(rows,columns=['Tablo','Kayıt']))
    st.code('docker compose up -d --wait\npython -m benchmark.run --mode oracle',language='bash')
    st.caption('Veri yükleme yalnızca izole benchmark veritabanında CLI/CI üzerinden yapılır; bu ekran TRUNCATE çalıştırmaz.')

def schema():
    c=source('schema_source')
    table=st.selectbox('Tablo',list(c['tables']))
    st.write(c['tables'][table]['description'])
    st.dataframe(pd.DataFrame(list(c['tables'][table]['columns'].items()),columns=['Sütun','Açıklama']),hide_index=True)
    json_download('Şema sözlüğünü indir','schema_dictionary.json',c['tables'])

def synonyms():
    # This is a read-only view of lexical metadata used by the current RAG,
    # not a new synonym expansion engine.
    c=catalog(); records=[]
    for t,meta in c['tables'].items():
        records.append({'Hedef':t,'Sözlük açıklaması':meta['description']})
        records += [{'Hedef':t+'.'+col,'Sözlük açıklaması':desc} for col,desc in meta['columns'].items()]
    q=st.text_input('Kavramı ara').casefold()
    st.dataframe(pd.DataFrame([r for r in records if not q or q in (r['Hedef']+' '+r['Sözlük açıklaması']).casefold()],columns=['Hedef','Sözlük açıklaması']),hide_index=True)
    st.info('Mevcut katalog sözcükleri RAG tarafından kullanılır. Bağımsız 200 eş anlamlı veri seti ve otomatik synonym expansion henüz uygulanmadı.')
    json_download('Mevcut sözlük kayıtlarını indir','lexical_metadata.json',records)

def search():
    c=source('search_source')
    demo=st.checkbox('Trigram önizleme (E5 değildir)',value=True)
    q=st.text_input('Aranacak Türkçe soru','Kasım ayında toplam hasılat nedir?')
    if st.button('Arama bileşenlerini karşılaştır') and q.strip():
        h=hybrid(demo)
        docs=[(t+'.'+col,t+' '+col+' '+desc) for t,m in c['tables'].items() for col,desc in m['columns'].items()]
        texts=[x[1] for x in docs]; lex=bm25(q,texts)
        if demo: sem=[cosine(grams(q),grams(t)) for t in texts]
        else:
            v=h.model.encode(['query: '+q]+['passage: '+t for t in texts],normalize_embeddings=True)
            sem=(v[1:]@v[0]).tolist()
        rank=h.rank(q,texts)
        rows=[{'Alan':docs[i][0],'BM25':lex[i],'Trigram' if demo else 'E5 cosine':sem[i],'RRF sırası':j+1} for j,i in enumerate(rank)]
        st.dataframe(pd.DataFrame(rows),hide_index=True)
        st.subheader('Gerçek retrieval bağlamı')
        st.json(retrieve(q,c,h,'rag'))
    st.caption('E5 seçildiğinde yerel model dosyası gereklidir; sessiz fallback yapılmaz.')

def graph():
    c=source('graph_source')
    st.graphviz_chart('digraph FK { rankdir=LR; '+ '; '.join('"'+a+'" -> "'+b+'" [label="'+ac+' → '+bc+'"]' for a,ac,b,bc in c['edges'])+'; }')
    st.dataframe(pd.DataFrame(c['edges'],columns=['FK tablo','FK sütun','PK tablo','PK sütun']),hide_index=True)
    selected=st.multiselect('Başlangıç tabloları',list(c['tables']),default=list(c['tables'])[:2])
    st.write('Graf genişletme:',graph_expand(selected,c['edges']))
    json_download('FK ilişkilerini indir','foreign_keys.json',c['edges'])

def few_shot():
    c=catalog(); examples=c['examples']
    st.metric('Mevcut örnek sayısı',len(examples))
    for e in examples:
        with st.expander(e['id']+' — '+e['question']):
            st.code(e['sql'],language='sql')
            if st.button('PostgreSQL üzerinde dene',key='fs_'+e['id']):
                live=live_catalog(); cols,rows=execute(e['sql'],live['tables']); st.dataframe(pd.DataFrame(rows,columns=cols))
    json_download('Few-shot koleksiyonunu indir','few_shot.json',examples)
    st.caption('SQL çalıştırma sonucu semantik doğruluk sertifikası değildir. 60 örnek hedefi henüz tamamlanmadı.')

def memory():
    c=catalog(); data=splits()
    cols=st.columns(4)
    for col,label,val in zip(cols,['Kural','Eğitim','Validation','Test'],[len(c['rules']),len(data['train']),len(data['dev']),len(data['test'])]):
        col.metric(label,val)
    st.dataframe(pd.DataFrame(c['rules']),hide_index=True)
    split=st.selectbox('QA koleksiyonu',list(data))
    st.dataframe(pd.DataFrame([{'Kural':r['rule_id'],'Soru':r['messages'][0]['content'],'Yanıt':r['messages'][1]['content']} for r in data[split]]),hide_index=True)
    st.download_button('QA JSONL indir','\n'.join(json.dumps(x,ensure_ascii=False) for x in data[split])+'\n',f'reflection_{split}.jsonl')
    st.caption('Şablon tabanlı QA; eğitim başarısı değildir.')
    qa=st.file_uploader('Gerçek MeMo QA raporu (qa.json)',type='json',key='memo_qa')
    if qa:
        d=json.loads(qa.getvalue())
        rows=d.get('results',[])
        if not rows or not all(isinstance(r.get('pass'),bool) for r in rows): raise ValueError('Geçersiz QA raporu')
        st.metric('Yüklenen rapor exact match',f"{sum(r['pass'] for r in rows)/len(rows):.1%}")
        st.dataframe(pd.DataFrame(rows),hide_index=True)
    st.link_button('MeMo eğitim ve test çalıştırmaları',ACTIONS)

def query():
    mode=st.radio('Deney',list(MODES),format_func=lambda m:MODES[m],horizontal=True)
    q=st.text_area('Türkçe soru',"Kasım 2026'da müşteri başına ciro ne kadar?")
    if st.button('Sorguyu çalıştır') and q.strip():
        c=catalog() if mode=='demo' else live_catalog()
        ctx=retrieve(q,c,None if mode=='base' else hybrid(mode=='demo'),mode)
        if mode=='demo':
            st.warning('Sentetik trigram önizlemesi; LLM veya PostgreSQL çalıştırılmadı.')
            st.json(ctx); return
        sql,ctx=generate(q,ctx,mode)
        st.subheader('Getirilen bağlam'); st.json(ctx)
        st.subheader('Üretilen SQL'); st.code(sql,language='sql')
        cols,rows=execute(sql,c['tables']); frame=pd.DataFrame(rows,columns=cols)
        st.dataframe(frame,hide_index=True)
        if len(cols)==2 and len(rows)>0 and len(set(cols))==2:
            numbers=pd.to_numeric(frame.iloc[:,1],errors='coerce')
            if numbers.notna().all():
                plot=frame.copy(); plot[cols[1]]=numbers; st.bar_chart(plot,x=cols[0],y=cols[1])
        st.download_button('CSV indir',frame.to_csv(index=False).encode('utf-8-sig'),'sonuc.csv')

def runner():
    st.link_button('GitHub Actions — Run workflow',ACTIONS)
    st.caption('Tam benchmark CI üzerinden çalıştırılır. Aşağıdaki tek soru deneyi mevcut PostgreSQL verisi üzerinde Gold SQL ile model SQL sonucunu karşılaştırır; iki-seed oracle kabulü yerine geçmez.')
    cc=cases()+variants(cases()); ids={c['id']:c for c in cc}
    selected=st.selectbox('Gold soru',list(ids),format_func=lambda i:i+' — '+ids[i]['question'])
    case=ids[selected]; st.code(case['sql'],language='sql')
    mode=st.radio('Mimari',['base','rag','memo'],format_func=lambda m:MODES[m])
    if st.button('Tek soru gerçek deneyi'):
        c=live_catalog(); _,ref=execute(case['sql'],c['tables'])
        ctx=retrieve(case['question'],c,None if mode=='base' else hybrid(),mode)
        sql,ctx=generate(case['question'],ctx,mode); st.code(sql,language='sql')
        _,actual=execute(sql,c['tables'])
        st.write('PASS' if equal(case,ref,actual) else 'FAIL')
        st.json({'expected':ref,'actual':actual,'context':ctx},expanded=False)

def errors():
    rows=[]
    for (m,scope),d in reports().items():
        rows += [dict(r,mode=m,scope=scope) for r in d['results'] if r['status']!='PASS']
    if not rows:
        st.info('Yüklenmiş raporlarda hata kaydı yok veya rapor henüz yüklenmedi. Dashboard üzerinden JSON yükleyin.'); return
    counts=Counter(r.get('category','unclassified') for r in rows)
    st.bar_chart(pd.DataFrame(list(counts.items()),columns=['Kategori','Sayı']),x='Kategori',y='Sayı')
    sel=st.selectbox('Kategori',['Tümü']+sorted(counts))
    chosen=[r for r in rows if sel=='Tümü' or r.get('category','unclassified')==sel]
    st.dataframe(pd.DataFrame([{k:r.get(k) for k in ('mode','scope','id','seed','category','error','question')} for r in chosen]),hide_index=True)
    index=st.selectbox('Hata ayrıntısı',range(len(chosen)),format_func=lambda i:f"{chosen[i]['mode']} / {chosen[i]['id']} / {chosen[i].get('seed')}")
    r=chosen[index]
    st.code(r.get('sql') or '-- SQL üretilmedi',language='sql')
    st.code(r.get('reference_sql') or '-- Referans kaydı yok',language='sql')
    st.json(r,expanded=False)
    json_download('Filtrelenmiş hataları indir','errors.json',chosen)

def comparison():
    st.caption('Aynı GitHub Actions run veya aynı yerel deneyden gelen JSON dosyalarını birlikte yükleyin. Farklı çalıştırmaları karıştırmayın. Kaynağın aynı run olması kullanıcı tarafından doğrulanır.')
    uploads=st.file_uploader('Benchmark JSON dosyaları',type='json',accept_multiple_files=True)
    if st.button('Yüklenen raporları kullan'):
        data={}
        for f in uploads:
            d=parse_report(f.getvalue()); key=(d['mode'],d['scope'])
            if key in data: raise ValueError('Aynı mimari/kapsam için birden çok rapor.')
            data[key]=d
        st.session_state['reports']=data
    if st.button('Yerel outputs/benchmark raporlarını oku'):
        st.session_state['reports']=load_local()
    if st.button('Raporları temizle'):
        st.session_state['reports']={}
    data=reports(); table_of_reports(data)
    rows=[]
    for d in data.values():
        s=summary(d)
        if s['mode']!='oracle' and s['accuracy'] is not None:
            rows.append({'Mimari':MODES[s['mode']],'Kapsam':s['scope'],'EX (%)':s['accuracy']*100})
    for scope in ('full','robust','smoke'):
        group=[r for r in rows if r['Kapsam']==scope]
        if group: st.bar_chart(pd.DataFrame(group),x='Mimari',y='EX (%)')
    missing=[MODES[m] for m in ('base','rag','memo') if (m,'full') not in data]
    if missing: st.caption('Tam benchmark raporu eksik: '+', '.join(missing))
    st.link_button('GitHub deney artifact dosyaları',ACTIONS)

PAGES={
 'Dashboard':dashboard,
 'Veri Setleri':datasets,
 'Şema Sözlüğü':schema,
 'Türkçe Sözlük':synonyms,
 'E5 Arama Laboratuvarı':search,
 'Foreign Key Graph':graph,
 'Few-Shot Dataset':few_shot,
 'MeMo Laboratory':memory,
 'Text-to-SQL':query,
 'Benchmark Runner':runner,
 'Error Analysis':errors,
 'Comparison Dashboard':comparison,
}

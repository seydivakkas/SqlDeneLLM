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
from sqldene.runtime import live_catalog, generate, generate_checked, execute, validate
from sqldene.knowledge import schema_dictionary, synonyms as synonym_records, query_links, expand_query
from sqldene.fk_graph import connection_plan
from sqldene.management import memory_status, run_memory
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
    meta=schema_dictionary()['tables'].get(table,{}).get('columns',{})
    rows=[dict(Sütun=col,Açıklama=desc,**meta.get(col,{})) for col,desc in c['tables'][table]['columns'].items()]
    st.dataframe(pd.DataFrame(rows),hide_index=True)
    json_download('Şema sözlüğünü indir','schema_dictionary.json',schema_dictionary())

def synonyms():
    records=synonym_records()
    st.metric('Türkçe kavram eşleştirmesi',len(records))
    q=st.text_input('Kavramı ara').casefold()
    types=sorted({r['kind'] for r in records})
    kind=st.selectbox('Kavram türü',['Tümü']+types)
    rows=[r for r in records if (kind=='Tümü' or r['kind']==kind) and (not q or q in (r['term']+' '+r['target']).casefold())]
    st.dataframe(pd.DataFrame(rows),hide_index=True)
    probe=st.text_input('Soru üzerinde kavram eşleştirmesini göster','Kasım ayında toplam hasılat')
    st.json(query_links(probe))
    st.code(expand_query(probe),language=None)
    json_download('Sözlük kayıtlarını indir','turkish_synonyms.json',records)

def search():
    c=source('search_source')
    demo=st.checkbox('Trigram önizleme (E5 değildir)',value=True)
    q=st.text_input('Aranacak Türkçe soru','Kasım ayında toplam hasılat nedir?')
    if st.button('Arama bileşenlerini karşılaştır') and q.strip():
        h=hybrid(demo)
        docs=[(t+'.'+col,t+' '+col+' '+desc) for t,m in c['tables'].items() for col,desc in m['columns'].items()]
        ranked=h.scores(q,[x[1] for x in docs])
        rows=[{'Alan':docs[x['index']][0],'BM25':x['bm25'],'Trigram' if demo else 'E5 cosine':x['semantic'],'RRF':x['rrf'],'BM25 sırası':x['bm25_rank'],'Anlamsal sıra':x['semantic_rank']} for x in ranked]
        st.session_state['search_result']={'demo':demo,'query':q,'rows':rows,'context':retrieve(q,c,h,'rag'),'expanded':expand_query(q)}
    result=st.session_state.get('search_result')
    if result and result['demo']==demo and result['query']==q:
        st.code(result['expanded'],language=None)
        st.dataframe(pd.DataFrame(result['rows']),hide_index=True)
        st.subheader('Retrieval bağlamı'); st.json(result['context'])
    if not demo:
        if st.button('E5 önbellek durumunu göster'):
            st.json(hybrid().cache_info())
        if st.button('E5 önbelleğini temizle'):
            hybrid().clear_cache(); st.success('Önbellek temizlendi.')
    st.caption('E5 yerel model gerektirir. Sınırlı bellek içi embedding cache kullanılır; kalıcı disk cache değildir.')

def graph():
    c=source('graph_source')
    st.graphviz_chart('digraph FK { rankdir=LR; '+ '; '.join('"'+a+'" -> "'+b+'" [label="'+ac+' → '+bc+'"]' for a,ac,b,bc in c['edges'])+'; }')
    st.dataframe(pd.DataFrame(c['edges'],columns=['FK tablo','FK sütun','PK tablo','PK sütun']),hide_index=True)
    selected=st.multiselect('Başlangıç tabloları',list(c['tables']),default=list(c['tables'])[:2])
    st.write('Graf genişletme:',graph_expand(selected,c['edges']))
    st.subheader('JOIN bağlantı planı'); st.json(connection_plan(selected,c['edges']))
    json_download('FK ilişkilerini indir','foreign_keys.json',c['edges'])

def few_shot():
    c=catalog(); examples=c['examples']
    st.metric('Mevcut örnek sayısı',len(examples))
    categories=sorted({e.get('category','OTHER') for e in examples})
    group=st.selectbox('SQL kategorisi',['Tümü']+categories)
    for e in examples:
        if group!='Tümü' and e.get('category','OTHER')!=group: continue
        with st.expander(e['id']+' — '+e['question']):
            st.caption('Doğrulama: '+('Doğrulanmış' if e.get('verified') else 'Aday / henüz doğrulanmadı'))
            st.code(e['sql'],language='sql')
            if st.button('PostgreSQL üzerinde dene',key='fs_'+e['id']):
                live=live_catalog(); cols,rows=execute(e['sql'],live['tables']); st.dataframe(pd.DataFrame(rows,columns=cols))
    json_download('Few-shot koleksiyonunu indir','few_shot.json',examples)
    st.caption('60 aday örnek mevcuttur. SQL çalıştırma sonucu tek başına semantik doğruluk sertifikası değildir.')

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
    st.subheader('Yerel bellek yönetimi')
    st.json(memory_status())
    device=st.selectbox('Eğitim aygıtı',['cuda','cpu'])
    epochs=st.number_input('Epoch',min_value=1,max_value=8,value=1)
    action=st.selectbox('İşlem',['prepare','train','evaluate'])
    confirmed=st.checkbox('Yerel işlem başlatılacağını ve kaynak tüketimini onaylıyorum')
    if st.button('MeMo işlemini çalıştır',disabled=not confirmed):
        with st.spinner('Yerel işlem yürütülüyor'):
            result=run_memory(action,device,int(epochs))
        st.code(result['stdout']+'\n'+result['stderr'])
        if result['returncode']==0: st.success('Komut tamamlandı. Eğitim doğruluğu ayrıca değerlendirilir.')
        else: st.error('Komut başarısız: '+str(result['returncode']))
    st.link_button('MeMo eğitim ve test çalıştırmaları',ACTIONS)

def query():
    mode=st.radio('Deney',list(MODES),format_func=lambda m:MODES[m],horizontal=True)
    q=st.text_area('Türkçe soru',"Kasım 2026'da müşteri başına ciro ne kadar?")
    repair=st.checkbox('Doğrulama hatasında tek SQL onarım denemesi',value=True)
    if st.button('Sorguyu çalıştır') and q.strip():
        c=catalog() if mode=='demo' else live_catalog()
        ctx=retrieve(q,c,None if mode=='base' else hybrid(mode=='demo'),mode)
        if mode=='demo':
            st.warning('Sentetik trigram önizlemesi; LLM veya PostgreSQL çalıştırılmadı.')
            st.json(ctx); return
        sql,ctx,trace=generate_checked(q,ctx,c['tables'],mode,repair)
        st.subheader('Üretim ve onarım izi'); st.json(trace)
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
    if data:
        details=[]
        for (m,scope),d in data.items():
            rr=[r for r in d['results'] if not r.get('negative_control')]
            latency=[r['seconds'] for r in rr if isinstance(r.get('seconds'),(int,float))]
            recall=[r['schema_recall'] for r in rr if isinstance(r.get('schema_recall'),(int,float))]
            details.append({'Mimari':MODES.get(m,'Oracle'),'Kapsam':scope,'Ortalama süre (s)':sum(latency)/len(latency) if latency else None,'Schema recall (%)':100*sum(recall)/len(recall) if recall else None,'Ölçülen kayıt':len(rr)})
        st.subheader('Ek ölçümler'); st.dataframe(pd.DataFrame(details),hide_index=True)
        json_download('Seçili deney kayıtlarını indir','benchmark_bundle.json',list(data.values()))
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

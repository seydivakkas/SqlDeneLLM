"""Deterministic, auditable QA paraphrases. No external LLM or test SQL is used."""
import json
from .rag import ROOT,catalog

TRAIN=['{}?', 'Kuralı açıkla: {}', '{} konusunda kurum politikası nedir?', 'Veri analizi için {} bilgisi gerekiyor.', 'Raporlama sırasında {} nasıl yorumlanır?', 'Bana {} hakkında kesin iş kuralını söyle.', 'Şirket sözlüğünde {} ne anlama geliyor?', '{} için hangi hesaplama veya tanım uygulanır?', 'Kurumsal standart: {} hakkında bilgi ver.', 'İş kuralı olarak {} nedir?']
DEV=['Analist olarak {} için doğru tanımı arıyorum.', 'Denetim raporunda {} açıklaması nasıl olmalı?']
TEST=['Yeni çalışana {} ilkesini anlat.', 'Bir raporu doğrulamak için {} kuralını hatırlat.', 'Kuruma özgü {} standardını belirt.']
UNKNOWN=['Çalışan maaşı nasıl hesaplanır?', 'KDV oranı nedir?', 'İade süresi kaç gün?', 'Maliyet nasıl bulunur?', 'Stok miktarı nedir?', 'Nakliye ücreti kaç TL?', 'Sadakat puanı nasıl hesaplanır?', 'Prim oranı nedir?', 'Tedarikçi ödeme vadesi nedir?', 'Kredi limiti ne kadar?']

def splits():
    rules=catalog()['rules']
    assert len(rules)==30
    def build(templates):
        return [{'rule_id':r['id'],'messages':[{'role':'user','content':t.format(r['question'].rstrip('?'))},{'role':'assistant','content':r['answer']}]} for r in rules for t in templates]
    train,dev,test=map(build,(TRAIN,DEV,TEST))
    test += [{'rule_id':'UNKNOWN','messages':[{'role':'user','content':q},{'role':'assistant','content':'BİLMİYORUM'}]} for q in UNKNOWN]
    sets=[{r['messages'][0]['content'] for r in s} for s in (train,dev,test)]
    assert list(map(len,sets))==[300,60,100] and not (sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
    return dict(train=train,dev=dev,test=test)

def main():
    path=ROOT/'outputs'; path.mkdir(exist_ok=True)
    for name,rows in splits().items():
        with (path/f'reflection_{name}.jsonl').open('w',encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r,ensure_ascii=False)+'\n')
        print(name,len(rows))
if __name__=='__main__': main()

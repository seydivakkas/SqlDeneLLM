"""MeMo-inspired separate parametric memory (experimental; not upstream reproduction)."""
import argparse
import gc
import random
import hashlib
from datetime import datetime,timezone
from functools import lru_cache
import json
import os
from pathlib import Path
from .rag import ROOT

SYSTEM = 'Yalnızca eğitimde öğrendiğin kurumsal iş kurallarını Türkçe açıkla; bilmiyorsan BİLMİYORUM de.'
BASE = ROOT/'models/qwen3.5-2b-hf'
ADAPTER = ROOT/'models/memo-adapter'


def prompt(tokenizer, question):
    return tokenizer.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':question}],tokenize=False,add_generation_prompt=True,enable_thinking=False)


def load_base(device):
    import torch
    from transformers import AutoTokenizer, Qwen3_5ForCausalLM
    base=Path(os.environ.get('MEMO_BASE',str(BASE)))
    if not base.is_dir(): raise RuntimeError('Yerel HF Qwen3.5-2B checkpoint gerekli: '+str(base))
    tokenizer=AutoTokenizer.from_pretrained(str(base),local_files_only=True,trust_remote_code=False)
    model=Qwen3_5ForCausalLM.from_pretrained(str(base),local_files_only=True,dtype=torch.bfloat16)
    return tokenizer,model.to(device)


def train(epochs,device='cuda'):
    import torch
    from peft import LoraConfig, get_peft_model
    if device=='cuda' and not torch.cuda.is_available(): raise RuntimeError('CUDA gerekli.')
    if device=='cpu': torch.set_num_threads(min(4,os.cpu_count() or 1))
    torch.manual_seed(42)
    qa_path=ROOT/'outputs/reflection_train.jsonl'
    if not qa_path.is_file(): raise RuntimeError('Önce python -m sqldene.reflection çalıştır.')
    qa=[json.loads(line)['messages'] for line in qa_path.read_text(encoding='utf-8').splitlines()]
    tokenizer,model=load_base(device)
    model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,target_modules=['q_proj','v_proj'],lora_dropout=0.05,task_type='CAUSAL_LM'))
    model.config.use_cache=False; model.gradient_checkpointing_enable(); model.enable_input_require_grads(); model.train()
    optimizer=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=1e-4)
    for epoch in range(epochs):
        losses=[]
        random.Random(42+epoch).shuffle(qa)
        for step,messages in enumerate(qa,1):
            q,a=messages[0]['content'],messages[1]['content']
            head=tokenizer(prompt(tokenizer,q),add_special_tokens=False)['input_ids']
            tail=tokenizer(a+'<|im_end|>',add_special_tokens=False)['input_ids']
            if len(head)+len(tail)>512: raise ValueError('512 token sınırı aşıldı.')
            ids=torch.tensor([head+tail],device=device); labels=torch.tensor([[-100]*len(head)+tail],device=device)
            optimizer.zero_grad(set_to_none=True)
            loss=model(input_ids=ids,labels=labels).loss
            if not torch.isfinite(loss): raise RuntimeError('Geçersiz loss.')
            loss.backward(); optimizer.step(); losses.append(loss.item())
            if step % 10 == 0: print(f'epoch={epoch+1} step={step}/{len(qa)} loss={loss.item():.4f}',flush=True)
        print(f'Epoch {epoch+1}: loss={sum(losses)/len(losses):.4f}')
    model.save_pretrained(str(ADAPTER)); tokenizer.save_pretrained(str(ADAPTER))
    weight=ADAPTER/'adapter_model.safetensors'
    manifest={'base':'Qwen/Qwen3.5-2B','epochs':epochs,'device':device,'qa_count':len(qa),'qa_sha256':hashlib.sha256(qa_path.read_bytes()).hexdigest(),'adapter_sha256':hashlib.sha256(weight.read_bytes()).hexdigest() if weight.is_file() else None,'trained_at':datetime.now(timezone.utc).isoformat(),'evaluation':'NOT RUN'}
    (ADAPTER/'training_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    recall_model.cache_clear()
    print('Adapter kaydedildi. Öğrenme başarısı henüz doğrulanmadı.')


@lru_cache(maxsize=1)
def recall_model(version=None):
    import torch
    from peft import PeftModel
    if not (ADAPTER/'adapter_config.json').is_file(): raise RuntimeError('Eğitilmiş MeMo adapter yok. Önce eğitim gerekli.')
    # CPU inference prevents competing with the Ollama SQL model for GPU VRAM.
    tokenizer,base=load_base('cpu')
    model=PeftModel.from_pretrained(base,str(ADAPTER),local_files_only=True).eval()
    return tokenizer,model


def recall(question):
    import torch
    tokenizer,model=recall_model((ADAPTER/'adapter_config.json').stat().st_mtime_ns)
    inputs=tokenizer(prompt(tokenizer,question),return_tensors='pt',add_special_tokens=False)
    with torch.inference_mode():
        result=model.generate(**inputs,max_new_tokens=128,do_sample=False,pad_token_id=tokenizer.eos_token_id)
    answer=tokenizer.decode(result[0,inputs['input_ids'].shape[1]:],skip_special_tokens=True).strip()
    if not answer: raise RuntimeError('MeMo boş cevap üretti.')
    return answer


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--epochs',type=int,default=8); p.add_argument('--device',choices=['cuda','cpu'],default='cuda'); args=p.parse_args()
    if args.epochs<1: p.error('epochs >= 1')
    train(args.epochs,args.device)

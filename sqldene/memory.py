"""MeMo-inspired separate parametric memory (experimental; not upstream reproduction)."""
import argparse
import gc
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
    model=Qwen3_5ForCausalLM.from_pretrained(str(base),local_files_only=True,dtype=torch.bfloat16 if device=='cuda' else torch.float32)
    return tokenizer,model.to(device)


def train(epochs):
    import torch
    from peft import LoraConfig, get_peft_model
    if not torch.cuda.is_available(): raise RuntimeError('Eğitim için CUDA gerekli. GPU belleği kabul testi bekliyor.')
    torch.manual_seed(42)
    qa_path=ROOT/'outputs/reflection_train.jsonl'
    if not qa_path.is_file(): raise RuntimeError('Önce python -m sqldene.reflection çalıştır.')
    qa=[json.loads(line)['messages'] for line in qa_path.read_text(encoding='utf-8').splitlines()]
    tokenizer,model=load_base('cuda')
    model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,target_modules=['q_proj','v_proj'],lora_dropout=0.05,task_type='CAUSAL_LM'))
    model.config.use_cache=False; model.gradient_checkpointing_enable(); model.enable_input_require_grads(); model.train()
    optimizer=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=1e-4)
    for epoch in range(epochs):
        losses=[]
        for messages in qa:
            q,a=messages[0]['content'],messages[1]['content']
            head=tokenizer(prompt(tokenizer,q),add_special_tokens=False)['input_ids']
            tail=tokenizer(a+'<|im_end|>',add_special_tokens=False)['input_ids']
            if len(head)+len(tail)>512: raise ValueError('512 token sınırı aşıldı.')
            ids=torch.tensor([head+tail],device='cuda'); labels=torch.tensor([[-100]*len(head)+tail],device='cuda')
            optimizer.zero_grad(set_to_none=True)
            loss=model(input_ids=ids,labels=labels).loss
            if not torch.isfinite(loss): raise RuntimeError('Geçersiz loss.')
            loss.backward(); optimizer.step(); losses.append(loss.item())
        print(f'Epoch {epoch+1}: loss={sum(losses)/len(losses):.4f}')
    model.save_pretrained(str(ADAPTER)); tokenizer.save_pretrained(str(ADAPTER))
    print('Adapter kaydedildi. Öğrenme başarısı henüz doğrulanmadı.')


def recall(question):
    import torch
    from peft import PeftModel
    if not (ADAPTER/'adapter_config.json').is_file(): raise RuntimeError('Eğitilmiş MeMo adapter yok. Önce eğitim gerekli.')
    # CPU inference prevents competing with the Ollama SQL model for GPU VRAM.
    tokenizer,base=load_base('cpu')
    model=PeftModel.from_pretrained(base,str(ADAPTER),local_files_only=True).eval()
    inputs=tokenizer(prompt(tokenizer,question),return_tensors='pt',add_special_tokens=False)
    with torch.inference_mode():
        result=model.generate(**inputs,max_new_tokens=128,do_sample=False,pad_token_id=tokenizer.eos_token_id)
    answer=tokenizer.decode(result[0,inputs['input_ids'].shape[1]:],skip_special_tokens=True).strip()
    del model,base; gc.collect()
    if not answer: raise RuntimeError('MeMo boş cevap üretti.')
    return answer


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--epochs',type=int,default=8); args=p.parse_args()
    if args.epochs<1: p.error('epochs >= 1')
    train(args.epochs)

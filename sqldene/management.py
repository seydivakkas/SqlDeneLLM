"""Explicit, local-only memory lifecycle; no API key, no automatic training."""
import json
import hashlib
import subprocess
import sys
from pathlib import Path
from .rag import ROOT
from .memory import ADAPTER

def memory_status():
    weight=ADAPTER/'adapter_model.safetensors'
    manifest=ADAPTER/'training_manifest.json'
    result={'adapter_present':weight.is_file() and (ADAPTER/'adapter_config.json').is_file(),
            'manifest':json.loads(manifest.read_text(encoding='utf-8')) if manifest.is_file() else None}
    qa=ROOT/'outputs/memo/qa.json'
    result['qa_present']=qa.is_file()
    if qa.is_file() and weight.is_file():
        d=json.loads(qa.read_text(encoding='utf-8'))
        result['qa_matches_adapter']=d.get('adapter_sha256')==hashlib.sha256(weight.read_bytes()).hexdigest()
    else: result['qa_matches_adapter']=False
    return result

def run_memory(action,device='cuda',epochs=1):
    if action not in ('prepare','train','evaluate'): raise ValueError('Unknown action')
    if device not in ('cuda','cpu') or not 1<=epochs<=8: raise ValueError('Invalid training options')
    commands={'prepare':['-m','sqldene.reflection'],
              'train':['-m','sqldene.memory','--device',device,'--epochs',str(epochs)],
              'evaluate':['-m','benchmark.memo_eval']}
    completed=subprocess.run([sys.executable,*commands[action]],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=10800)
    return {'returncode':completed.returncode,'stdout':completed.stdout,'stderr':completed.stderr}

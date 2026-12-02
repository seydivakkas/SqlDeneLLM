"""Foreign key paths from PostgreSQL metadata, with ambiguity and disconnection evidence."""
from collections import deque

def shortest_paths(source,target,edges,max_paths=16):
    if source==target: return [[]]
    adj={}
    for e in edges:
        a,ac,b,bc=e
        adj.setdefault(a,[]).append((b,e))
        adj.setdefault(b,[]).append((a,e))
    q=deque([(source,[],{source})]); results=[]; best=None
    while q:
        node,path,seen=q.popleft()
        if best is not None and len(path)>=best: continue
        for nxt,e in sorted(adj.get(node,[]),key=lambda x:(x[0],tuple(x[1]))):
            if nxt in seen: continue
            p=path+[list(e)]
            if nxt==target:
                best=len(p); results.append(p)
                if len(results)>=max_paths: return results
            else: q.append((nxt,p,seen|{nxt}))
    return results

def connection_plan(selected,edges):
    selected=list(dict.fromkeys(selected))
    if not selected: return {'tables':[],'edges':[],'ambiguous':[],'disconnected':[]}
    joined={selected[0]}; used=[]; ambiguous=[]; disconnected=[]
    for target in selected[1:]:
        if target in joined: continue
        candidates=[]
        for source in sorted(joined):
            candidates+=shortest_paths(source,target,edges)
        if not candidates:
            disconnected.append(target); joined.add(target); continue
        candidates.sort(key=lambda p:(len(p),str(p)))
        best=[p for p in candidates if len(p)==len(candidates[0])]
        if len(best)>1: ambiguous.append({'target':target,'paths':best})
        for edge in best[0]:
            if edge not in used: used.append(edge)
            joined.update([edge[0],edge[2]])
    return {'tables':sorted(joined),'edges':used,'ambiguous':ambiguous,'disconnected':disconnected}

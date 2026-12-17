"""Run from the demo directory. Python 3.9+. Only --failover stops a node."""
import json, subprocess, sys, time, uuid
from pathlib import Path
from urllib.request import Request, urlopen
from http.client import HTTPException

def compose(*args):
    return subprocess.check_output(['docker','compose',*args],text=True,encoding='utf8')

def api(path, body=None, method=None):
    req=Request('http://127.0.0.1:8080/api/'+path,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type':'application/json'},method=method)
    with urlopen(req, timeout=8) as response:
        return json.load(response)

def new():
    uid=str(uuid.uuid4())
    return dict(id=uid,title='HA test '+uid[:8])

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def contains(task):
    return any(all(row[k]==v for k,v in task.items()) for row in api('tasks'))

def cluster(node):
    return json.loads(compose('exec','-T',node,'patronictl','-c','/etc/patroni.yml','list','-f','json'))

def leader(rows):
    names=[r['Member'] for r in rows if r['Role']=='Leader' and r['State']=='running']
    require(len(names)==1,'Expected one leader')
    return names[0]

def run(fail):
    a,b=new(),new()
    before=api('status')
    require(not before['replica'],'Unexpected standby')
    api('tasks',a)
    require(contains(a),'Insert failed')
    api('tasks/'+a['id'],{'done':True},'PATCH')
    a['done']=True
    require(contains(a),'Update failed')
    if not fail:
        api('tasks/'+a['id'],method='DELETE')
        require(not contains({'id':a['id']}),'Delete failed')
        print('CRUD OK',before)
        return
    rows=cluster('pg1')
    old=leader(rows)
    require({r['Member'] for r in rows}=={'pg1','pg2','pg3'} and
            sum(r['State']=='streaming' for r in rows)==2,'Wait for two streaming replicas')
    other='pg2' if old=='pg1' else 'pg1'
    print('Stopping',old,flush=True)
    t=time.monotonic()
    try:
        compose('kill',old)
        while time.monotonic()-t<150:
            try:
                status=api('status')
                if status['server']!=before['server'] and not status['replica']:
                    api('tasks',b)
                    elapsed=round(time.monotonic()-t,2)
                    break
            except (OSError,HTTPException,ValueError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError('No confirmed write on another node within timeout')
        after=cluster(other)
        saved,added=contains(a),contains(b)
        result=dict(before=rows,after=after,seconds_to_write=elapsed,
                    original_preserved=saved,new_visible=added,original=a,new=b)
        print(json.dumps(result,indent=2))
        Path('result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        require(leader(after)!=old and saved and added,'Check result.json')
    finally:
        compose('start',old)
        print('Restart requested for',old,'- check patronictl list')
if __name__=='__main__':
    run(sys.argv[1:]==['--failover'])

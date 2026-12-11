"""LocalQuota's Chrome native host. No network or browser credentials."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import fcntl
import select, contextlib

ORIGIN='chrome-extension://alhldpacdmfagjkkcofabfaimmpodagc/'
BASE=Path.home()/'Library/Application Support/LocalQuota'
CONFIG='binding.json'

HOST=Path.home()/'Library/Application Support/Google/Chrome/NativeMessagingHosts/local.mac.localquota.json'

def save(path,obj):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(obj,f,allow_nan=False)
    os.replace(f.name,path)

def install():
    runner=Path(__file__).resolve().with_name('native-host')
    if not os.access(runner,os.X_OK): raise ValueError()
    save(HOST,dict(name='local.mac.localquota',description='LocalQuota Gemini usage',path=str(runner),
                   type='stdio',allowed_origins=[ORIGIN]))

def accounts():
    if not (BASE/CONFIG).exists(): return []
    return json.loads((BASE/CONFIG).read_bytes())['accounts']

def cache(key):
    if not re.fullmatch(r'[a-f0-9]{64}',key): raise ValueError()
    return BASE/('usage-'+key+'.json')

def bind(email,slot,label):
    email=email.strip().lower()
    label=label.strip()
    if not re.fullmatch(r'[\w.+-]+@[\w.-]+\.[a-z]+',email) or not 0<=slot<=99: raise ValueError()
    if not label or not label.isprintable() or len(label)>16: raise ValueError()
    key=hashlib.sha256(email.encode()).hexdigest()
    rows=[x for x in accounts() if x['account']!=key]
    if any(x['slot']==slot or x['label']==label for x in rows): raise ValueError()
    rows.append(dict(account=key,slot=slot,label=label,enabled=True))
    install()
    save(BASE/CONFIG,dict(accounts=rows))

def change(op,key):
    rows=accounts()
    item=next(x for x in rows if x['account']==key)
    if op=='--toggle': item['enabled']=not item['enabled']
    elif op=='--remove':
        rows.remove(item)
        cache(key).unlink(missing_ok=True)
    if rows: save(BASE/CONFIG,dict(accounts=rows))
    else:
        (BASE/CONFIG).unlink(missing_ok=True)
        HOST.unlink(missing_ok=True)

def limit(data,weekly,now):
    used=data['used']
    if type(used)!=int or not 0<=used<=100: raise ValueError()
    m=re.fullmatch(r'(?:(\d{1,2})月(\d{1,2})日)?(\d{1,2}):(\d\d)',data['reset'])
    if not m or (weekly and not m[1]): raise ValueError()
    t=dt.time(int(m[3]),int(m[4]))
    if m[1]:
        md=(int(m[1]),int(m[2]))
        day=dt.date(now.year+int(md<(now.month,now.day)),*md)
    else:
        day=now.date()+dt.timedelta(days=int(t<=now.time()))
    reset=dt.datetime.combine(day,t)
    if not 0<(reset-now).total_seconds()<(8*86400 if weekly else 6*3600): raise ValueError()
    return dict(pct=100-used,reset=reset.timestamp())

def handle(msg):
    rows=[x for x in accounts() if x['enabled']]
    if msg.get('op')=='config': return dict(slots=[x['slot'] for x in rows])
    item=next((x for x in rows if x['slot']==msg.get('slot')),None)
    if msg.get('op')!='save' or not item or msg.get('account')!=item['account']: return dict(status='account')
    now=dt.datetime.now()
    pair=dict(short=limit(msg['short'],False,now),week=limit(msg['week'],True,now),at=now.timestamp(),source='web')
    save(cache(item['account']),pair)
    return dict(status='ok')

def send(obj):
    payload=json.dumps(obj).encode()
    sys.stdout.buffer.write(struct.pack('=I',len(payload))+payload)
    sys.stdout.buffer.flush()

def watch():
    # Kernel events only. Stop when Chrome closes the pipe or the binding is removed.
    request=BASE/'refresh.request'
    fd=os.open(BASE,os.O_RDONLY)
    previous=request.stat().st_mtime_ns if request.exists() else 0
    with contextlib.closing(select.kqueue()) as q:
        events=[select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE),
                select.kevent(0,filter=select.KQ_FILTER_READ,flags=select.KQ_EV_ADD)]
        while (BASE/CONFIG).exists():
            changed=q.control(events,2,None)
            events=[]
            if any(ev.filter==select.KQ_FILTER_READ for ev in changed): return
            if not request.exists(): continue
            stamp=request.stat().st_mtime_ns
            if stamp!=previous:
                previous=stamp
                save(BASE/'refresh.ack',{})
                send({'refresh':True})

def main():
    os.umask(0o077)
    arg=sys.argv[1]
    BASE.mkdir(parents=True,exist_ok=True,mode=0o700)
    lock=(BASE/'.lock').open('a')
    if arg!=ORIGIN: fcntl.flock(lock,fcntl.LOCK_EX)
    if arg=='--bind':
        info=json.load(sys.stdin)
        bind(info['email'],info['slot'],info['label'])
        return
    if arg in ('--toggle','--remove'):
        change(arg,json.load(sys.stdin)['account'])
        return
    if arg=='--disconnect':
        for item in accounts(): cache(item['account']).unlink(missing_ok=True)
        for path in [BASE/CONFIG,HOST]: path.unlink(missing_ok=True)
        return
    if arg!=ORIGIN: raise SystemExit(1)
    try:
        size=struct.unpack('=I',sys.stdin.buffer.read(4))[0]
        if not 0<size<=2048: raise ValueError()
        msg=json.loads(sys.stdin.buffer.read(size))
        if msg.get('op')=='watch':
            watch()
            return
        fcntl.flock(lock,fcntl.LOCK_EX)
        response=handle(msg)
    except Exception:
        response={'status':'format'}
    send(response)

if __name__=='__main__': main()

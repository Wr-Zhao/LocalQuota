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
import select, contextlib, time

ORIGIN='chrome-extension://alhldpacdmfagjkkcofabfaimmpodagc/'
BASE=Path.home()/'Library/Application Support/LocalQuota'
CONFIG='binding.json'

BROWSERS={'Chrome':'Google/Chrome', 'Edge':'Microsoft Edge', 'Brave':'BraveSoftware/Brave-Browser',
          'Arc':'Arc/User Data', 'Chromium':'Chromium', 'Chrome Beta':'Google/Chrome Beta',
          'Chrome Canary':'Google/Chrome Canary'}
ISSUES={'login','redirect','no_window','timeout','dom_miss','email_miss','format','account','interrupted','page'}

def browser():
    if not (BASE/CONFIG).exists(): return 'Chrome'
    return json.loads((BASE/CONFIG).read_bytes()).get('browser','Chrome')

def host(name):
    return BASE.parent/BROWSERS[name]/'NativeMessagingHosts/local.mac.localquota.json'

def persist(rows,name):
    save(BASE/CONFIG,dict(accounts=rows,browser=name))

def issue(key):
    return cache(key).with_suffix('.issue')


def save(path,obj):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(obj,f,allow_nan=False)
    os.replace(f.name,path)

def install(name):
    runner=Path(__file__).resolve().with_name('native-host')
    if not os.access(runner,os.X_OK): raise ValueError()
    save(host(name),dict(name='local.mac.localquota',description='LocalQuota Gemini usage',path=str(runner),
                   type='stdio',allowed_origins=[ORIGIN]))

def accounts():
    if not (BASE/CONFIG).exists(): return []
    return json.loads((BASE/CONFIG).read_bytes())['accounts']

def cache(key):
    if not re.fullmatch(r'[a-f0-9]{64}',key): raise ValueError()
    return BASE/('usage-'+key+'.json')

def bind(email,slot,label,name=None):
    previous=browser()
    name=name or previous
    if name not in BROWSERS: raise ValueError('请选择支持的浏览器')
    email=email.strip().lower()
    label=label.strip()
    if not re.fullmatch(r'[\w.+-]+@[\w.-]+\.[a-z]+',email): raise ValueError('请填写完整的 Google 邮箱')
    if not 0<=slot<=99: raise ValueError('账号序号应为 0 到 99')
    if not label or not label.isprintable() or len(label)>16: raise ValueError('昵称需为 1 到 16 个可见字符')
    key=hashlib.sha256(email.encode()).hexdigest()
    rows=[x for x in accounts() if x['account']!=key]
    if any(x['slot']==slot for x in rows): raise ValueError('账号序号已绑定，请检查浏览器中的登录顺序')
    if any(x['label']==label for x in rows): raise ValueError('请换一个未使用的昵称')
    rows.append(dict(account=key,slot=slot,label=label,enabled=True))
    install(name)
    persist(rows,name)
    if previous!=name: host(previous).unlink(missing_ok=True)
    issue(key).unlink(missing_ok=True)

def change(op,key):
    rows=accounts()
    item=next(x for x in rows if x['account']==key)
    if op=='--toggle': item['enabled']=not item['enabled']
    elif op=='--remove':
        rows.remove(item)
        cache(key).unlink(missing_ok=True)
    issue(key).unlink(missing_ok=True)
    if rows: persist(rows,browser())
    else:
        host(browser()).unlink(missing_ok=True)
        (BASE/CONFIG).unlink(missing_ok=True)

def limit(data,weekly,now):
    used=data['used']
    if type(used)!=int or not 0<=used<=100: raise ValueError()
    m=re.fullmatch(r'(?:(\d{1,2})月(\d{1,2})日)?(\d{1,2}):(\d\d)',data['reset'])
    if not m: raise ValueError()
    t=dt.time(int(m[3]),int(m[4]))
    if m[1]:
        md=(int(m[1]),int(m[2]))
        day=dt.date(now.year+int(md<(now.month,now.day) and now.month==12 and md[0]==1),*md)
    else:
        day=now.date()
    reset=dt.datetime.combine(day,t)
    if not m[1] and reset < now-dt.timedelta(seconds=120):
        reset+=dt.timedelta(days=1)
    if not -120<=(reset-now).total_seconds()<(8*86400 if weekly else 12*3600): raise ValueError()
    if reset<now: reset=now
    return dict(pct=100-used,reset=reset.timestamp())

def refresh_request():
    path=BASE/'refresh.request'
    try:
        with path.open() as f:
            if time.time()-os.fstat(f.fileno()).st_mtime>90: return None
            request=json.load(f)
        if not isinstance(request,dict) or not re.fullmatch(r'[a-f0-9-]{36}',request.get('id','')):
            return None
        return request
    except (OSError, ValueError, TypeError):
        return None

def refresh_ack():
    try: return json.loads((BASE/'refresh.ack').read_text()).get('id')
    except (OSError, ValueError, AttributeError): return None

def actual_slot(path):
    m=re.fullmatch(r'/u/(\d{1,2})/usage/?',path)
    return int(m[1]) if m else None

def handle(msg):
    all_rows=accounts()
    rows=[x for x in all_rows if x['enabled']]
    if msg.get('op')=='claim':
        request=refresh_request()
        if (not request or request['id']!=msg.get('id') or request['id']==refresh_ack()
            or ('wakeSlot' in request)!=bool(msg.get('wake'))
            or not any(request.get('account') in (None,r['account']) for r in rows)):
            return dict(status='interrupted')
        save(BASE/'refresh.ack',dict(id=request['id']))
        return dict(status='ok',account=request.get('account'),wakeSlot=request.get('wakeSlot'))
    if msg.get('op')=='config':
        try: interval=int((BASE/'interval').read_text())
        except (OSError,ValueError): interval=10
        result=dict(slots=[x['slot'] for x in rows],interval=interval if interval in (0,3,5,10,15,30) else 10)
        if msg.get('bindings'):
            result['bindings']=[dict(slot=r['slot'],account=r['account']) for r in rows]
        return result
    if msg.get('op')=='relocate':
        proposals={e['account']:(e['from'],actual_slot(e['pathname'])) for e in msg['locations']}
        moving={r['account']:proposals[r['account']][1] for r in rows
                if r['account'] in proposals and proposals[r['account']][0]==r['slot']
                and proposals[r['account']][1] not in (None,r['slot'])}
        # Resolve independent moves and permutations without displacing disabled bindings.
        for key,slot in list(moving.items()):
            if list(moving.values()).count(slot)>1:
                for other in [k for k,v in moving.items() if v==slot]: moving.pop(other)
        while True:
            occupied={r['slot'] for r in all_rows if r['account'] not in moving}
            remaining={k:v for k,v in moving.items() if v not in occupied}
            if remaining==moving: break
            moving=remaining
        if moving:
            for r in all_rows:
                if r['account'] in moving: r['slot']=moving[r['account']]
            persist(all_rows,browser())
        return dict(status='ok')
    if msg.get('op')=='reorder':
        # Require a complete, unambiguous permutation of the enabled bindings.
        # A default account shown for multiple URLs is never sufficient evidence.
        slots=msg['slots']
        if (not rows or len(slots)!=len(rows) or
            {e['account'] for e in slots}!={r['account'] for r in rows} or
            not all(type(e['slot'])==int for e in slots) or
            {e['slot'] for e in slots}!={r['slot'] for r in rows}):
            return dict(status='account')
        mapping={e['account']:e['slot'] for e in slots}
        all_rows=accounts()
        for r in all_rows:
            if r['enabled']: r['slot']=mapping[r['account']]
        persist(all_rows,browser())
        return dict(status='ok')
    key=msg.get('account')
    item=next((x for x in rows if x['account']==key),None) if key and (
        msg.get('op')=='issue' or 'pathname' in msg
    ) else next((x for x in rows if x['slot']==msg.get('slot')),None)
    if msg.get('op')=='issue' and item and msg.get('code') in ISSUES:
        save(issue(item['account']),msg['code'])
        return dict(status='ok')
    if msg.get('op')!='save' or not item or msg.get('account')!=item['account']: return dict(status='account')
    if 'pathname' in msg and not re.fullmatch(r'/(?:u/\d+/)?usage/?',msg['pathname']):
        return dict(status='format')
    now=dt.datetime.now()
    pair=dict(short=limit(msg['short'],False,now),week=limit(msg['week'],True,now),at=now.timestamp(),source='web')
    save(cache(item['account']),pair)
    issue(item['account']).unlink(missing_ok=True)
    return dict(status='ok')

def send(obj):
    payload=json.dumps(obj).encode()
    sys.stdout.buffer.write(struct.pack('=I',len(payload))+payload)
    sys.stdout.buffer.flush()

def watch():
    # Flush a heartbeat even when filesystem events keep the directory busy.
    prefs=BASE/'interval'
    def stamp(path):
        try: return path.stat().st_mtime_ns
        except FileNotFoundError: return 0
    def config_stamp():
        return (stamp(BASE/CONFIG),stamp(prefs))
    def connection_changed():
        if BASE.exists():
            with contextlib.suppress(OSError):
                save(BASE/'.watch.state',time.time_ns())
    with contextlib.ExitStack() as stack:
        stack.callback(connection_changed)
        connection=stack.enter_context((BASE/'watch.lock').open('a'))
        fcntl.flock(connection,fcntl.LOCK_SH)
        fd=os.open(BASE,os.O_RDONLY)
        try:
            stamp0=config_stamp()
            previous=None
            with contextlib.closing(select.kqueue()) as q:
                events=[select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE),
                        select.kevent(0,filter=select.KQ_FILTER_READ,flags=select.KQ_EV_ADD)]
                q.control(events,0,0)
                def deliver():
                    nonlocal previous
                    request=refresh_request()
                    if request and 'wakeSlot' not in request:
                        current=request['id']
                        if current!=previous and current!=refresh_ack():
                            previous=current
                            send({'refresh':current})
                connection_changed()
                send({'ready':True})
                deliver()
                heartbeat=time.monotonic()+20
                while (BASE/CONFIG).exists():
                    changed=q.control([],2,max(0,heartbeat-time.monotonic()))
                    if any(ev.filter==select.KQ_FILTER_READ for ev in changed): return
                    if not (BASE/CONFIG).exists(): return
                    latest=config_stamp()
                    if latest!=stamp0:
                        stamp0=latest
                        send({'configure':True})
                    deliver()
                    if time.monotonic()>=heartbeat:
                        send({'ping':True})
                        heartbeat=time.monotonic()+20
        finally:
            os.close(fd)

def main():
    os.umask(0o077)
    arg=sys.argv[1]
    BASE.mkdir(parents=True,exist_ok=True,mode=0o700)
    lock=(BASE/'.lock').open('a')
    if arg!=ORIGIN: fcntl.flock(lock,fcntl.LOCK_EX)
    if arg=='--bind':
        info=json.load(sys.stdin)
        try: bind(info['email'],info['slot'],info['label'],info.get('browser'))
        except ValueError as e: sys.exit(str(e))
        except OSError: sys.exit('无法保存绑定，请检查本机目录写入权限')
        return
    if arg in ('--toggle','--remove'):
        change(arg,json.load(sys.stdin)['account'])
        return
    if arg=='--disconnect':
        for item in accounts():
            cache(item['account']).unlink(missing_ok=True)
            issue(item['account']).unlink(missing_ok=True)
        for path in [host(browser()),BASE/CONFIG]: path.unlink(missing_ok=True)
        return
    if arg!=ORIGIN: raise SystemExit(1)
    try:
        size=struct.unpack('=I',sys.stdin.buffer.read(4))[0]
        if not 0<size<=16384: raise ValueError()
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

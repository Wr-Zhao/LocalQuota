import base64, datetime as dt, hashlib, json, os, struct, subprocess, tempfile, unittest, uuid
from pathlib import Path
import bridge as b

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        b.BASE=Path(t.name)/'data'
        b.bind('one@example.org',0,'One')
        b.bind('two@example.org',1,'Two')
        self.keys=[r['account'] for r in b.accounts()]
    def msg(self,i):
        now=dt.datetime.now()
        return dict(op='save',slot=i,account=self.keys[i],
            short=dict(used=12+i,reset=(now+dt.timedelta(hours=2)).strftime('%H:%M')),
            week=dict(used=35+i,reset=(now+dt.timedelta(days=2)).strftime('%m月%d日%H:%M')))
    def test_ids(self):
        m=json.loads(Path('extension/manifest.json').read_text())
        key=hashlib.sha256(base64.b64decode(m['key'])).hexdigest()[:32]
        self.assertEqual('chrome-extension://'+key.translate(str.maketrans('0123456789abcdef','abcdefghijklmnop'))+'/',b.ORIGIN)
        self.assertNotIn('@',(b.BASE/b.CONFIG).read_text())
    def test_match(self):
        for i in [0,1]:
            self.assertEqual(b.handle(self.msg(i))['status'],'ok')
            self.assertEqual(json.loads(b.cache(self.keys[i]).read_text())['week']['pct'],65-i)
        m=self.msg(0)
        m['account']=self.keys[1]
        self.assertEqual(b.handle(m)['status'],'account')
        self.assertEqual(json.loads(b.cache(self.keys[1]).read_text())['week']['pct'],64)
        self.assertEqual(b.cache(self.keys[0]).stat().st_mode & 0o777,0o600)
    def test_bad(self):
        with self.assertRaises(ValueError): b.bind('other@example.org',0,'Other')
        m=self.msg(1)
        m['week']['used']=102
        with self.assertRaises(ValueError): b.handle(m)
        self.assertFalse(b.cache(self.keys[1]).exists())
    def test_toggle_remove(self):
        b.change('--toggle',self.keys[1])
        self.assertEqual(b.handle({'op':'config'})['slots'],[0])
        self.assertEqual(b.handle(self.msg(1))['status'],'account')
        b.change('--toggle',self.keys[1])
        b.handle(self.msg(1))
        b.change('--remove',self.keys[1])
        self.assertFalse(b.cache(self.keys[1]).exists())
        self.assertEqual(len(b.accounts()),1)
    def test_clock(self):
        now=dt.datetime(2026,12,31,22,0,0)
        def limit(t,w=False):
            return b.limit(dict(used=12,reset=t),w,now)['reset']-now.timestamp()
        self.assertEqual(limit('21:59'),0)
        self.assertEqual(limit('21:57',True),86400-180)
        self.assertEqual(limit('06:00'),28800)
        self.assertEqual(limit('1月1日06:00',True),28800)
        with self.assertRaises(ValueError): limit('14:00')
        with self.assertRaises(ValueError): limit('13月31日06:00',True)
    def test_reorder(self):
        before=b.accounts()
        slots=[dict(slot=1-i,account=self.keys[i]) for i in (0,1)]
        for bad in [slots[:1],[slots[0],slots[0]],[slots[0],dict(slot=0,account='f'*64)]]:
            self.assertEqual(b.handle(dict(op='reorder',slots=bad))['status'],'account')
            self.assertEqual(b.accounts(),before)
        self.assertEqual(b.handle(dict(op='reorder',slots=slots))['status'],'ok')
        self.assertEqual([x['slot'] for x in b.accounts()],[1,0])
        m=self.msg(0)
        self.assertEqual(b.handle(m)['status'],'account')
        m['slot']=1
        self.assertEqual(b.handle(m)['status'],'ok')
        self.assertTrue(b.cache(self.keys[0]).exists())
        self.assertFalse(b.cache(self.keys[1]).exists())
    def test_issue_and_browser(self):
        b.handle(dict(op='issue',slot=0,code='timeout'))
        self.assertTrue(b.issue(self.keys[0]).exists())
        b.handle(self.msg(0))
        self.assertFalse(b.issue(self.keys[0]).exists())
        b.bind('one@example.org',0,'One','Edge')
        self.assertTrue(b.host('Edge').exists())
        self.assertFalse(b.host('Chrome').exists())
        (b.BASE/'interval').write_text('0')
        self.assertEqual(b.handle(dict(op='config'))['interval'],0)
        with self.assertRaises(ValueError): b.bind('one@example.org',0,'One','../../other')
    def test_hash_first_save_and_safe_relocation(self):
        m=dict(self.msg(0),slot=1,pathname='/u/2/usage')
        self.assertEqual(b.handle(m)['status'],'ok')
        self.assertTrue(b.cache(self.keys[0]).exists())
        self.assertFalse(b.cache(self.keys[1]).exists())
        b.change('--toggle',self.keys[1])
        for path in ['/u/1/usage','/usage','/u/2/usage']:
            b.handle(dict(op='relocate',locations=[{'account':self.keys[0],'from':0,'pathname':path}]))
            self.assertEqual(b.accounts()[0]['slot'],2 if path==m['pathname'] else 0)
        b.change('--toggle',self.keys[0])
        self.assertEqual(b.handle(m)['status'],'account')

    def test_request_claim_is_targeted_and_one_time(self):
        request=b.BASE/'refresh.request'
        key=str(uuid.uuid4())
        b.save(request,dict(id=key,account=self.keys[1],wakeSlot=1))
        self.assertEqual(b.handle(dict(op='claim',id=key))['status'],'interrupted')
        self.assertEqual(b.handle(dict(op='claim',id=str(uuid.uuid4()),wake=True))['status'],'interrupted')
        self.assertEqual(b.handle(dict(op='claim',id=key,wake=True)),
                         dict(status='ok',account=self.keys[1],wakeSlot=1))
        self.assertEqual(b.handle(dict(op='claim',id=key,wake=True))['status'],'interrupted')
        self.assertEqual(b.refresh_ack(),key)

    def test_protocol(self):
        env=dict(os.environ,HOME=str(b.BASE.parent))
        raw=b'{"op":"config"}'
        res=subprocess.check_output(['./native-host',b.ORIGIN],input=struct.pack('=I',len(raw))+raw,env=env)
        self.assertEqual(struct.unpack('=I',res[:4])[0],len(res)-4)
        self.assertEqual(json.loads(res[4:]),{'slots':[],'interval':10})
if __name__=='__main__': unittest.main()

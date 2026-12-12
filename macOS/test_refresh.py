import tempfile,os,subprocess,json,struct,select,uuid
from pathlib import Path
with tempfile.TemporaryDirectory() as home:
 env=dict(os.environ,HOME=home)
 root=Path(home)/'Library/Application Support/LocalQuota'
 root.mkdir(parents=True)
 (root/'binding.json').write_text(json.dumps({'accounts':[{'account':'a'*64,'enabled':True,'slot':1}]}))
 p=subprocess.Popen(['./native-host','chrome-extension://alhldpacdmfagjkkcofabfaimmpodagc/'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env)
 try:
  payload=b'{"op":"watch"}'
  p.stdin.write(struct.pack('=I',len(payload))+payload)
  p.stdin.flush()
  def receive():
   assert select.select([p.stdout],[],[],4)[0]
   size=struct.unpack('=I',p.stdout.read(4))[0]
   return json.loads(p.stdout.read(size))
  assert receive()=={'ready':True}
  (root/'temp').write_text('15')
  (root/'temp').replace(root/'interval')
  assert receive()=={'configure':True}
  for _ in range(2):
   request=str(uuid.uuid4())
   tmp=root/'temp'
   tmp.write_text(json.dumps({'id':request}))
   tmp.replace(root/'refresh.request')
   assert receive()=={'refresh':request}
  assert select.select([p.stdout],[],[],22)[0]
  assert receive()=={'ping':True}
  p.stdin.close()
  assert p.wait(2)==0
  print("Native watch and refresh passed")
 finally:
  if p.poll() is None: p.kill()

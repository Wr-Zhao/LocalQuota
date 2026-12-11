import tempfile,os,subprocess,json,struct,time,select
from pathlib import Path
with tempfile.TemporaryDirectory() as home:
 env=dict(os.environ,HOME=home)
 root=Path(home)/'Library/Application Support/LocalQuota'
 root.mkdir(parents=True)
 (root/'binding.json').write_text('{"accounts":[]}')
 p=subprocess.Popen(['./native-host','chrome-extension://alhldpacdmfagjkkcofabfaimmpodagc/'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env)
 try:
  payload=b'{"op":"watch"}'
  p.stdin.write(struct.pack('=I',len(payload))+payload)
  p.stdin.flush()
  time.sleep(0.7)
  for i in range(2):
   tmp=root/'temp'
   tmp.write_text(str(i))
   tmp.replace(root/'refresh.request')
   assert select.select([p.stdout],[],[],4)[0]
   size=struct.unpack('=I',p.stdout.read(4))[0]
   print(p.stdout.read(size))
  p.stdin.close()
  print(p.wait(2))
 finally:
  if p.poll() is None: p.kill()

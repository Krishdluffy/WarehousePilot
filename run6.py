import services6 as s
import sys, os, subprocess, time
sys.path.insert(0,str(s.app))
os.chdir(s.app)
s.ensure()
if s.up(8010):raise SystemExit("Port 8010 in use. Close the old FreightPilot server first.")
children=[]
try:
 for name,args in [('worker',['worker','--pool=solo','--concurrency=1','--without-mingle','--without-gossip','--loglevel=INFO']),('beat',['beat','--schedule',str(s.state/'schedule'),'--loglevel=INFO'])]:
  with open(s.state/(name+'.log'),'ab') as stream:
   children.append(subprocess.Popen([sys.executable,'-m','celery','-A','monitor:queue']+args,stdout=stream,stderr=subprocess.STDOUT,creationflags=0x08000000))
 import uvicorn,main
 uvicorn.run(main.app,host='127.0.0.1',port=8010)
finally:
 for child in children:
  if child.poll() is None:child.terminate()

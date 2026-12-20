from pathlib import Path
import os,sys,secrets,subprocess,socket,time
base=Path(__file__).resolve().parents[2]/'work'
app=Path(__file__).resolve().parent
state=base/'queue'
state.mkdir(exist_ok=True)
key=state/'local.key'
if not key.exists():key.write_text(secrets.token_hex(24))
pw=key.read_text()
os.environ.update(REDIS_URL=f'redis://:{pw}@127.0.0.1:16379/0', RABBITMQ_URL=f'amqp://pilot:{pw}@127.0.0.1:15673//',
 ERLANG_HOME=str(base/'erl6'),RABBITMQ_BASE=str(state),RABBITMQ_CONFIG_FILE=str(state/'rabbitmq.conf'),
 RABBITMQ_NODENAME='pilot@localhost',ERL_EPMD_ADDRESS='127.0.0.1',ERL_EPMD_PORT='14369',
 RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS='+S 2:2 -kernel inet_dist_use_interface {127,0,0,1}',
 RABBITMQ_DIST_PORT='25673',HOME=str(state),HOMEDRIVE=state.drive,HOMEPATH=str(state)[2:])
def up(port):
 with socket.socket() as s:return s.connect_ex(('127.0.0.1',port))==0
def launch(args,name):
 with open(state/(name+'.log'),'ab') as log:
  return subprocess.Popen(args,cwd=state,stdout=log,stderr=subprocess.STDOUT,creationflags=0x08000000)
def ensure():
 (state/'redis.conf').write_text(f'bind 127.0.0.1\nport 16379\nrequirepass {pw}\nsave ""\n')
 (state/'rabbitmq.conf').write_text(f'listeners.tcp.1 = 127.0.0.1:15673\ndefault_user = pilot\ndefault_pass = {pw}\n')
 if not up(16379):launch([next((base/'redis6').glob('*/redis-server.exe')),'redis.conf'],'redis')
 if not up(15673):launch([next((base/'rabbit6').glob('*/sbin/rabbitmq-server.bat'))],'rabbit')
 for _ in range(35):
  if up(16379) and up(15673):break
  time.sleep(1)
 print('Redis',up(16379),'RabbitMQ',up(15673),flush=True)
 if not up(16379) or not up(15673):sys.exit(1)




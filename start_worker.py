"""Start the local RabbitMQ broker, Celery consumer and outbox dispatcher."""
from pathlib import Path
import os
import secrets
import socket
import subprocess
import sys
import time

base = Path(__file__).resolve().parent.parent.parent / "work"
state = base / "wp-rabbit"


def ready():
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1",15675)) == 0


def ensure():
    if os.getenv("WAREHOUSE_AMQP_URL"):
        return
    state.mkdir(exist_ok=True)
    key = state / "worker.key"
    if not key.exists():
        key.write_text(secrets.token_hex(30))
    if ready():
        return
    (state/"rabbitmq.conf").write_text(
        "listeners.tcp.1 = 127.0.0.1:15675\ndefault_user = warehouse\ndefault_pass = "+key.read_text()+"\n")
    env = dict(os.environ, ERLANG_HOME=str(base/"erl6"),RABBITMQ_BASE=str(state),
               RABBITMQ_CONFIG_FILE=str(state/"rabbitmq.conf"),RABBITMQ_NODENAME="warehouse@localhost",
               ERL_EPMD_ADDRESS="127.0.0.1",ERL_EPMD_PORT="14371",RABBITMQ_DIST_PORT="25675",
               RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS="+S 2:2 -kernel inet_dist_use_interface {127,0,0,1}",
               HOME=str(state),HOMEDRIVE=state.drive,HOMEPATH=str(state)[2:])
    with (state/"broker.log").open("ab") as out:
        subprocess.Popen([next((base/"rabbit6").glob("*/sbin/rabbitmq-server.bat"))],
                         cwd=state,env=env,stdout=out,stderr=subprocess.STDOUT,creationflags=0x08000000)
    for _ in range(45):
        if ready():
            return
        time.sleep(1)
    raise RuntimeError("RabbitMQ did not start. Check broker.log")


if __name__ == "__main__":
    ensure()
    from worker import dispatch
    consumer = subprocess.Popen([sys.executable,"-m","celery","-A","worker:queue","worker",
        "--pool=solo","--concurrency=1","--without-mingle","--without-gossip","--loglevel=WARNING"])
    try:
        dispatch(consumer)
    finally:
        if consumer.poll() is None:
            consumer.terminate()


"""Integration check. Starts two loopback processes with one isolated database and Redis namespace."""
from contextlib import ExitStack
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

import httpx
from websockets.sync.client import connect
import json


def check():
    ports = [8047,8048]
    urls = [f"http://127.0.0.1:{p}" for p in ports]
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        stack.callback(time.sleep, 1)
        env = dict(os.environ, JWT_SECRET=secrets.token_hex(32),APP_ORIGIN=",".join(urls),
                   WAREHOUSE_REDIS_PREFIX=secrets.token_hex(12),TEST_DB=tmp)
        clients=[]
        for port,url in zip(ports,urls):
            proc = subprocess.Popen([sys.executable,"-c",
                "import main,os,uvicorn,pathlib;main.folder=pathlib.Path(os.environ['TEST_DB']);"
                f"uvicorn.run(main.app,host='127.0.0.1',port={port},log_level='warning')"],env=env)
            stack.callback(proc.wait,10)
            stack.callback(proc.terminate)
            c=stack.enter_context(httpx.Client(base_url=url,timeout=15))
            for _ in range(100):
                try:
                    if c.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    time.sleep(.1)
            clients.append(c)
        a,b=clients
        for i,c in enumerate(clients):
            email=f"demo{i}@example.com"
            uid=c.post("/api/v1/auth/register",json=dict(email=email,password="local-test-account")).raise_for_status().json()["id"]
        root="/api/v1/warehouses"
        site=root+"/"+str(a.post(root+"/generate",json={}).raise_for_status().json()["id"])
        a.put(site+"/members",json=dict(account=uid,email=email,role="viewer")).raise_for_status()
        url=site+"/live"

        def join(i):
            return stack.enter_context(connect(urls[i].replace("http","ws")+url,origin=urls[i],
                additional_headers={"Cookie":"warehouse_session="+clients[i].cookies["warehouse_session"]}))

        def receive(ws,version=None):
            for _ in range(20):
                msg=json.loads(ws.recv(timeout=6))
                if version is None or msg["version"]==version:
                    return msg
            raise AssertionError("missed update")

        x,y=join(0),join(1)
        first=receive(x)
        assert first==receive(y)
        print(first["backend"],flush=True)
        assert b.post(url,json=dict(action="load",version="")).status_code==403
        def send(action,v):
            return a.post(url,json=dict(action=action,version=v,speed=5)).raise_for_status().json()["version"]
        v=send("load","")
        assert receive(x,v)==receive(y,v)
        new=send("start",v)
        assert a.post(url,json=dict(action="pause",version=v)).status_code==409
        time.sleep(1.5)
        new=send("pause",new)
        paused=receive(y,new)
        assert paused==receive(x,new) and paused["tick"]>0
        y.close()
        y=join(1)
        assert receive(y)==paused
        new=send("reset",new)
        assert receive(y,new)["tick"]==0
        a.delete(site+f"/members/{uid}").raise_for_status()
        from websockets.exceptions import ConnectionClosed
        try:
            y.recv(timeout=7)
            raise AssertionError("Revoked user stayed connected")
        except ConnectionClosed as exc:
            assert exc.rcvd.code==1008
        print("Two-process controls, permissions, sync, reconnect and revocation passed")


if __name__=="__main__":
    check()


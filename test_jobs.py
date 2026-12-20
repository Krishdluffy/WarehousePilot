from collections import deque
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class JobTest(TestCase):
    def test_queue(self):
        with patch('auth.attempts', deque()), tempfile.TemporaryDirectory() as tmp, patch.object(main,'folder',Path(tmp)), TestClient(main.app) as c:
            with patch.dict('os.environ',WAREHOUSE_AMQP_URL='memory://'):
                import worker
            root='/api/v1/warehouses'
            auth='/api/v1/auth/register'
            def signup(name):
                return c.post(auth,json=dict(email=name+'@example.com',password='testing-password')).json()
            signup('manager')
            site=root+'/'+str(c.post(root+'/generate',json={}).json()['id'])
            url=site+'/jobs'
            def submit(kind):
                response=c.post(url,json={'kind':kind})
                self.assertEqual(response.status_code,202,response.text)
                return response.json()['id']
            with patch.object(worker,'engine',return_value=main.app.state.engine):
                jid=submit('batch')
                self.assertEqual(c.post(url,json=dict(kind='inventory')).status_code,409)
                worker.execute.run(jid)
                worker.execute.run(jid)
                self.assertEqual(len(c.get(site+'/orders').json()),40)
                self.assertEqual(c.get(url+'/'+jid).json()['attempts'],1)
                jid=submit('inventory')
                c.post(url+'/'+jid+'/cancel').raise_for_status()
                worker.execute.run(jid)
                self.assertEqual(c.get(url+'/'+jid).json()['status'],'cancelled')
                for kind in ('inventory','benchmark','simulation','allocation','breakdown'):
                    jid=submit(kind)
                    worker.execute.run(jid)
                    self.assertEqual(c.get(url+'/'+jid).json()['status'],'completed')
                owner=dict(c.cookies)
                peer=signup('peer')
                self.assertEqual(c.get(url).status_code,404)
                other=dict(c.cookies)
                c.cookies=owner
                c.put(site+'/members',json=dict(account=peer['id'],email=peer['email'],role='viewer')).raise_for_status()
                c.cookies=other
                self.assertEqual(c.get(url).status_code,200)
                self.assertEqual(c.post(url,json=dict(kind='batch')).status_code,403)


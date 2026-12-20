import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class RoleTest(TestCase):
    def test_permissions(self):
        root = '/api/v1/warehouses'
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, 'folder', Path(tmp)), TestClient(main.app) as c:
            def signup(name):
                c.cookies.clear()
                body = dict(email=name+'@example.com', password='test-password')
                r = c.post('/api/v1/auth/register', json=body)
                return dict(c.cookies), dict(account=r.json()['id'], email=body['email'])

            owner, _ = signup('owner')
            site = root+'/'+str(c.post(root,json=dict(name='West')).json()['id'])
            other = root+'/'+str(c.post(root,json=dict(name='East')).json()['id'])
            peer, target = signup('peer')
            team = site+'/members'
            self.assertEqual(c.get(team).status_code,404)
            c.cookies = owner
            self.assertEqual(c.put(team,json=dict(**target,role='administrator')).status_code,422)
            floor = site+'/floor'
            layout = dict(width=8,height=6,version=0,cells=[dict(x=0,y=0,label='A1',kind='Shelf')])
            self.assertEqual(c.put(floor,json=dict(layout,cells=layout['cells']*2)).status_code,422)
            self.assertEqual(c.put(floor,json=layout).json()['version'],1)
            self.assertEqual(c.put(floor,json=layout).status_code,409)
            layout['version']=1
            for role in ('viewer','operator','manager'):
                c.cookies = owner
                self.assertEqual(c.put(team,json=dict(**target,role=role)).status_code,200)
                c.cookies = peer
                self.assertEqual(c.get(floor).json(),layout)
                self.assertEqual(c.put(floor,json=layout).status_code,200 if role=='manager' else 403)
                self.assertEqual(c.get(root).json()[0]['role'],role)
                self.assertEqual(c.get(other+'/inventory').status_code,404)
                self.assertEqual(c.get(site+'/inventory').status_code,200)
                self.assertEqual(c.get(team).status_code,403)
                self.assertEqual(c.put(team,json=dict(**target,role='manager')).status_code,403)
                self.assertEqual(c.post(site+'/robots',json=dict(code='R')).status_code,201 if role=='manager' else 403)
                self.assertEqual(c.post(site+'/orders',json=dict(product_id=1,quantity=1)).status_code,403 if role=='viewer' else 409)
            c.cookies = owner
            self.assertEqual(c.delete(team+'/'+str(target['account'])).status_code,200)
            c.cookies = peer
            self.assertEqual(c.get(site+'/orders').status_code,404)
            self.assertEqual(c.get(root).json(),[])

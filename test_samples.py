import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class SampleTest(TestCase):
    def test_scenarios(self):
        root = '/api/v1/warehouses'
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, 'folder', Path(tmp)), TestClient(main.app) as c:
            self.assertEqual(c.post(root+'/generate',json={}).status_code,401)
            c.post('/api/v1/auth/register',json=dict(email='gen@example.com',password='test-password')).raise_for_status()
            self.assertEqual(c.post(root+'/generate',json=dict(seed=-1)).status_code,422)
            runs = []
            for mode in ('Normal','Surge','Breakdown','Normal'):
                r=c.post(root+'/generate',json=dict(seed=42,scenario=mode))
                self.assertEqual(r.status_code,201)
                site=root+'/'+str(r.json()['id'])
                products=c.get(site+'/inventory').json()
                orders=c.get(site+'/orders').json()
                robots=c.get(site+'/robots').json()
                cells=c.get(site+'/floor').json()['cells']
                self.assertEqual(len(cells),40)
                self.assertEqual(len(products),30)
                self.assertEqual(len(robots),5)
                self.assertEqual(len(orders),90 if mode=='Surge' else 30)
                self.assertEqual(robots[0]['status']=='maintenance',mode=='Breakdown')
                for p in products:
                    self.assertEqual(p['reserved'],sum(o['quantity'] for o in orders if o['product_id']==p['id']))
                sku={p['id']:p['sku'] for p in products}
                runs.append([(sku[o['product_id']],o['quantity'],o['sample']) for o in orders])
                self.assertTrue(orders[0]['sample']['customer'])
            self.assertEqual(runs[0],runs[-1])
            self.assertEqual(len(c.get(root).json()),4)
            self.assertEqual(c.post(site+'/orders/'+str(orders[0]['id'])+'/cancel').status_code,200)

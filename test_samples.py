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
                result=c.post(site+'/simulate',json={}).json()
                if mode=='Surge':
                    benchmark=c.post(site+'/simulate',json=dict(algorithm='dijkstra',compare=True)).json()
                    self.assertEqual(benchmark['end'],'All orders packed')
                    nav=benchmark['navigation']
                    print(nav)
                    self.assertLess(nav['visits']['astar'],nav['visits']['dijkstra'])
                for policy in ('priority','hungarian','ortools'):
                    trial=c.post(site+'/simulate',json={'allocation':policy}).json()
                    print(mode,policy,trial['frames'][-1][0],len(trial['frames'])-1,trial['navigation']['waits'])
                    self.assertEqual(trial['end'],'All orders packed')
                    for _,_,bots in trial['frames']:
                        tasks=[b[4] for b in bots if b[4] is not None]
                        self.assertEqual(len(set(tasks)),len(tasks))
                for a,b in zip(result['frames'],result['frames'][1:]):
                    steps=set()
                    for prev,nxt in zip(a[2],b[2]):
                        x,y=tuple(prev[:2]),tuple(nxt[:2])
                        self.assertNotIn((y,x),steps)
                        self.assertLessEqual(abs(x[0]-y[0])+abs(x[1]-y[1]),1)
                        steps.add((x,y))
                self.assertEqual(result['end'],'All orders packed')
                self.assertEqual(result['frames'][-1][0],90 if mode=='Surge' else 30)
                self.assertTrue(any(r[3]=='charging' for frame in result['frames'] for r in frame[2]))
                if mode=='Surge':
                    failure=dict(tick=6,robot='R01',failed=True)
                    replay=c.post(site+'/simulate',json=dict(snapshot=result['snapshot'],incidents=[failure])).json()
                    self.assertEqual(replay['frames'][:6],result['frames'][:6])
                    self.assertEqual(replay['frames'][6][2][0][3],'maintenance')
                    self.assertEqual(replay['frames'][-1][0],90)
                    self.assertEqual(c.post(site+'/simulate',json={'snapshot':'stale'}).status_code,409)
                    self.assertEqual(c.post(site+'/simulate',json={}).json(),result)
                for frame in result['frames']:
                    self.assertEqual(len({tuple(r[:2]) for r in frame[2]}),5)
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

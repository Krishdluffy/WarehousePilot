from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main


class RecoveryTest(TestCase):
    def test_disruptions(self):
        with TemporaryDirectory() as tmp, patch.object(main,'folder',Path(tmp)), patch('auth.attempts',deque()), TestClient(main.app) as c:
            c.post('/api/v1/auth/register',json=dict(email='scenario@example.com',password='testing-password')).raise_for_status()
            root='/api/v1/warehouses'
            site=root+'/'+str(c.post(root+'/generate',json={}).json()['id'])
            url=site+'/simulate'
            baseline=c.post(url,json={}).json()
            def records():
                return [c.get(site+'/'+path).json() for path in ['robots','orders','inventory','floor']]
            before=records()
            for kind in ('robot','stock','aisle','packing','charging','surge'):
                with self.subTest(kind=kind):
                    event=dict(kind=kind,tick=10,duration=60)
                    body=dict(disruption=event,snapshot=baseline['snapshot'])
                    result=c.post(url,json=body).raise_for_status().json()
                    info=result['recovery']
                    scores=info['scores']
                    print(kind,info['winner'],[(s['packed'],s['seconds']) for s in scores.values()])
                    self.assertEqual(result['frames'][:10],baseline['frames'][:10])
                    self.assertEqual(scores['baseline']['seconds'],len(baseline['frames'])-1)
                    winner=min(['priority','hungarian','ortools'],key=lambda k:(
                        -scores[k]['packed'],scores[k]['seconds'],scores[k]['waits']))
                    self.assertEqual(winner,info['winner'])
                    self.assertEqual(result['frames'][-1][0],40 if kind=='surge' else 30)
                    for t,(_,_,bots) in enumerate(result['frames']):
                        self.assertEqual(len(set(tuple(b[:2]) for b in bots)),len(bots))
                        if 10<=t<70:
                            if kind=='robot':
                                self.assertEqual(bots[0][3],'maintenance')
                            if kind=='aisle':
                                self.assertNotIn(info['event']['position'],[b[:2] for b in bots])
                            if kind=='stock':
                                self.assertFalse(any(b[3]=='picking' and result['jobs'][b[4]]['shelf']==info['event']['target'] for b in bots))
                    if kind!='surge':
                        self.assertTrue(any(t==70 and 'restored' in msg for t,msg in result['events']))
            self.assertEqual(records(),before)
            self.assertEqual(c.post(url,json=dict(disruption=dict(kind='robot',target='missing',tick=1))).status_code,422)
            self.assertEqual(c.post(url,json=dict(disruption=dict(kind='aisle',tick=1499))).status_code,422)


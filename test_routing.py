import unittest
from fastapi import HTTPException
from routing import EDGES, PORTS, Plan, solve


class RoutingTest(unittest.TestCase):
    def test_against_floyd_warshall(self):
        for priority, weight in [('cost',2),('time',3)]:
            for closed in [[],['Suez','Dubai']]:
                ports = sorted(set(PORTS)-set(closed))
                distances={(a,b):0 if a==b else float("inf") for a in ports for b in ports}
                for e in EDGES:
                    if e[:2] in distances:
                        distances[e[:2]]=e[weight]
                for k in ports:
                    for i in ports:
                        for j in ports:
                            distances[i,j]=min(distances[i,j], distances[i,k]+distances[k,j])
                for (a,b),cost in distances.items():
                    if a==b:
                        continue
                    result=solve(Plan(origin=a,destination=b,priority=priority,avoid=closed), EDGES)
                    self.assertEqual(result[0]['usd' if priority=='cost' else 'days'],cost)
                    self.assertEqual(len(result),len({r['stops'] for r in result}))
                    for row in result:
                        self.assertFalse(set(row['stops']).intersection(closed))
                        self.assertEqual(len(row['stops']),len(set(row['stops'])))

    def test_closure_and_invalid_input(self):
        p=Plan(origin="Mumbai",destination="Rotterdam")
        self.assertEqual([r['usd'] for r in solve(p,EDGES)],[2100,2190])
        self.assertEqual(solve(p,[]),[])
        for name in ['Mumbai','Rotterdam','missing']:
            with self.assertRaises(HTTPException):
                solve(Plan(origin="Mumbai",destination="Rotterdam",avoid=[name]),EDGES)

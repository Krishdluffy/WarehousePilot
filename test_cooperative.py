from unittest import TestCase
from cooperative import Planner, Reservations, WINDOW
from navigation import neighbors


class Coordination(TestCase):
    def test_reverse_edge_and_cell(self):
        table = Reservations()
        a,b,c = (0,0),(1,0),(2,0)
        table.reserve([a,b,c])
        self.assertFalse(table.allows(b,a,1))
        self.assertFalse(table.allows(c,b,1))
        self.assertTrue(table.allows(c,b,3))
        self.assertFalse(table.allows(b,c,WINDOW))

    def crossing(self, free, starts, goals, limit):
        planner = Planner({p:[q for q in neighbors(p) if q in free] for p in free})
        bots = [dict(pos=p,state="picking") for p in starts]
        for t in range(limit):
            requests = {i:{g} for i,g in enumerate(goals) if bots[i]["pos"]!=g}
            steps = planner.step(bots, requests, t)
            old = [b["pos"] for b in bots]
            new = [steps.get(i,p) for i,p in enumerate(old)]
            self.assertEqual(len(new),len(set(new)))
            for i,(p,q) in enumerate(zip(old,new)):
                self.assertIn(q,free)
                if p!=q:
                    self.assertIn(q,neighbors(p))
                    self.assertNotIn((q,p),zip(old,new))
                bots[i]["pos"]=q
            if new==goals:
                return True
        return False

    def test_intersection(self):
        free={(i,2) for i in range(5)} | {(2,i) for i in range(5)}
        self.assertTrue(self.crossing(free,[(0,2),(2,0)],[(4,2),(2,4)],12))

    def test_head_on(self):
        aisle={(i,0) for i in range(5)}
        self.assertFalse(self.crossing(aisle,[(0,0),(4,0)],[(4,0),(0,0)],25))
        self.assertTrue(self.crossing(aisle|{(2,1)},[(0,0),(4,0)],[(4,0),(0,0)],25))


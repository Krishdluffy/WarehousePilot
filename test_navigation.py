from unittest import TestCase
from navigation import neighbors, shortest


class Routes(TestCase):
    def test_dynamic_obstacle(self):
        free = {(x,y) for x in range(5) for y in range(3)}
        graph = {p:[q for q in neighbors(p) if q in free] for p in free}
        for method in ('astar','dijkstra'):
            for blocked, length in [(set(),4), ({(2,1)},6)]:
                path,_ = shortest(graph,(0,1),{(4,1)},blocked,method)
                self.assertEqual(len(path)-1,length)
                self.assertFalse(blocked.intersection(path))
                self.assertTrue(all(b in graph[a] for a,b in zip(path,path[1:])))
            self.assertFalse(shortest(graph,(0,1),{(4,1)},{(2,y) for y in range(3)},method)[0])
            self.assertEqual(shortest(graph,(0,1),{(4,1),(1,1)},set(),method)[0][-1],(1,1))

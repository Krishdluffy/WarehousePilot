from itertools import permutations
from random import Random
from unittest import TestCase

from allocation import hungarian, min_cost, BLOCKED


class SolverTests(TestCase):
    def test_optimum(self):
        rng = Random(42)
        for n, m in [(1,4),(2,2),(3,5),(4,4)]:
            for _ in range(10):
                matrix = [[rng.randrange(100) for _ in range(m)] for _ in range(n)]
                optimum = min(sum(matrix[i][j] for i,j in enumerate(choice))
                              for choice in permutations(range(m),n))
                for pairs in (hungarian(matrix),min_cost(matrix,list(range(m)))):
                    self.assertEqual(len(set(i for i,j in pairs)),n)
                    self.assertEqual(len(set(j for i,j in pairs)),n)
                    self.assertEqual(sum(matrix[i][j] for i,j in pairs),optimum)

    def test_congestion(self):
        pairs = min_cost([[1,2,4],[1,2,4]],["A","A","B"])
        self.assertEqual({j for _,j in pairs},{0,2})

    def test_unreachable(self):
        self.assertEqual(min_cost([[BLOCKED],[2]],["A"]),[(1,0)])


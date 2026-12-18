import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from timeline import Timeline,Entry

class TestIndex(unittest.TestCase):
    def test_boundaries_and_gap(self):
        m=Timeline.from_record({'0':'tree','3':'ball','4':'tree'},5)
        self.assertIsNone(m.resolve(0,'previous'))
        self.assertIsNone(m.resolve(3,'previous'))
        self.assertEqual(m.resolve(3,'prior_event'),Entry(0,'tree'))
        self.assertEqual(m.resolve(3,'current'),Entry(3,'ball'))
        self.assertEqual(m.resolve(3,'next'),Entry(4,'tree'))
        self.assertEqual(m.resolve(4,'previous'),Entry(3,'ball'))
        self.assertIsNone(m.resolve(4,'next'))
        self.assertIsNone(m.resolve(5,'previous'))
        self.assertIsNone(m.resolve(True,'previous'))
    def test_invalid(self):
        for k in [1,True,'01','-1','4','0.0']:
            with self.assertRaises(ValueError):
                Timeline.from_record({k:'tree'},4)
    def test_clock(self):
        from verify_movie import clock_bounds
        clock_bounds([1]*25,[n*1000/24+1 for n in range(24)]+[1031],[10,1040],[5,10])
        with self.assertRaises(ValueError):
            clock_bounds([1]*25,[n*1000/24+1 for n in range(24)]+[1031],[10,1020],[5,10])
if __name__=='__main__':
    unittest.main()

import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.routes import integer

class IntegerValidationTests(unittest.TestCase):
    def test_price_boundaries(self):
        self.assertEqual(integer('0'),0)
        self.assertEqual(integer('100000000'),100000000)

    def test_fraction_and_negative_price_are_rejected(self):
        for value in ('-1','12.50','nan',True,None):
            with self.subTest(value=value),self.assertRaises(ValueError):
                integer(value)

    def test_identifier_and_version_limits(self):
        self.assertEqual(integer('1',1),1)
        for value in ('0','100000001'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                integer(value,1)

if __name__=='__main__':unittest.main(verbosity=2)

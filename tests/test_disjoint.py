"""pipeline/core/disjoint.py, the union-find the crosswalks of municipality codes share."""

import unittest

from pipeline.core.disjoint import DisjointSet


class DisjointSetTest(unittest.TestCase):
    def test_unions_join_groups_through_shared_members(self):
        ds = DisjointSet(["28079", "28001"])
        ds.union("48915", "48027")  # unseen codes join as they come
        ds.union("48027", "48036")
        self.assertEqual(ds.find("48915"), ds.find("48036"))
        self.assertNotEqual(ds.find("28079"), ds.find("48036"))
        ds.union("28001", "28079")
        self.assertEqual(ds.find("28001"), ds.find("28079"))

    def test_items_in_the_order_first_seen(self):
        ds = DisjointSet(["b", "a"])
        ds.union("c", "a")
        ds.find("d")
        self.assertEqual(list(ds), ["b", "a", "c", "d"])


if __name__ == "__main__":
    unittest.main()

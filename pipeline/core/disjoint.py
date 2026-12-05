"""Union-find over codes: the groups of municipality codes that a crosswalk of changes joins into one unit
(spain_elecciones, spain_trabajo, spain_empresas). Which code ends up as a group's root says nothing: callers only
group by it."""

from __future__ import annotations


class DisjointSet:
    def __init__(self, items=()):
        self.parent: dict[str, str] = {}
        for x in items:
            self.find(x)

    def find(self, x: str) -> str:
        """x's group (adds x as a group of its own the first time it is seen)."""
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def __iter__(self):
        """Every item seen, in the order it was first seen."""
        return iter(list(self.parent))

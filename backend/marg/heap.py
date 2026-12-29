"""Indexed binary min-heap with decrease-key, written from scratch.

heap  : list of [priority, item] pairs stored as an implicit binary tree,
        children of slot i live at 2i+1 and 2i+2.
where : item -> slot, which is what makes decrease-key possible in O(log n).
"""


class IndexedMinHeap:
    __slots__ = ("_heap", "_where")

    def __init__(self):
        self._heap = []
        self._where = {}

    def __len__(self):
        return len(self._heap)

    def __contains__(self, item):
        return item in self._where

    def peek_priority(self):
        return self._heap[0][0]

    def push_or_decrease(self, item, priority):
        """Insert the item, or lower its priority. A higher priority is ignored."""
        slot = self._where.get(item)
        if slot is None:
            self._heap.append((priority, item))
            self._sift_up(len(self._heap) - 1)
        elif priority < self._heap[slot][0]:
            self._heap[slot] = (priority, item)
            self._sift_up(slot)

    def pop(self):
        """Remove and return (priority, item) with the smallest priority."""
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        del self._where[top[1]]
        if heap:
            heap[0] = last
            self._sift_down(0)
        return top

    def _sift_up(self, i):
        heap, where = self._heap, self._where
        entry = heap[i]
        while i:
            parent = (i - 1) >> 1
            if heap[parent][0] <= entry[0]:
                break
            heap[i] = heap[parent]
            where[heap[i][1]] = i
            i = parent
        heap[i] = entry
        where[entry[1]] = i

    def _sift_down(self, i):
        heap, where = self._heap, self._where
        entry, n = heap[i], len(heap)
        while True:
            child = 2 * i + 1
            if child >= n:
                break
            if child + 1 < n and heap[child + 1][0] < heap[child][0]:
                child += 1
            if heap[child][0] >= entry[0]:
                break
            heap[i] = heap[child]
            where[heap[i][1]] = i
            i = child
        heap[i] = entry
        where[entry[1]] = i

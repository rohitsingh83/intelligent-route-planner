"""Largest strongly connected component (Kosaraju's algorithm, iterative).

One-way streets can trap a driver: a place you can enter but never leave. The
importer keeps only the largest set of junctions that can all reach each other.
"""


def largest_component(adj):
    n = len(adj)
    seen, finished = [False] * n, []
    for root in range(n):  # pass 1: record nodes in order of DFS finish time
        if seen[root]:
            continue
        seen[root] = True
        stack = [(root, iter(adj[root]))]
        while stack:
            u, it = stack[-1]
            for v in it:
                if not seen[v]:
                    seen[v] = True
                    stack.append((v, iter(adj[v])))
                    break
            else:
                finished.append(u)
                stack.pop()
    rev = [[] for _ in range(n)]
    for u in range(n):
        for v in adj[u]:
            rev[v].append(u)
    done, best = [False] * n, set()
    for root in reversed(finished):  # pass 2: DFS on the reversed graph
        if done[root]:
            continue
        done[root] = True
        comp, stack = {root}, [root]
        while stack:
            for v in rev[stack.pop()]:
                if not done[v]:
                    done[v] = True
                    comp.add(v)
                    stack.append(v)
        if len(comp) > len(best):
            best = comp
    return best

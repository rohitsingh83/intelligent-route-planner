# Interview notes

Read this with the app open. Each answer names the file to look at.

## The project in 30 seconds

"Marg is a route planner on the real road network of Delhi: about 34,000 junctions and 49,000 roads. I model the roads as a weighted directed graph and wrote the algorithms from scratch, from the heap up to A* with landmarks. You can compare goals, close roads, plan an electric trip or order deliveries. My favourite part is the race, which shows how much of the city each algorithm has to search."

## A two-minute demo

1. **Route:** Qutub Minar to Akshardham. The shortest route is about 1 km shorter but 10 minutes slower, because it uses small streets.
2. **Close a road** on the blue line. The route changes at once.
3. **Race:** Dijkstra spreads like a ripple. A* with landmarks checks far fewer junctions for the same answer. Greedy is quick and wrong.
4. **Options:** Chanakyapuri to Red Fort with a ₹60 central charge. The quickest route pays it. The cheapest takes about 16 minutes longer and saves ₹27.

## Questions you should expect

**How is the graph stored?**
Adjacency lists. Each edge is a number, and its length, speed and class sit in separate lists at that index. A two-way road is two edges. A matrix would need 34,461² cells, over a billion, nearly all empty. (`graph.py`)

**How does Dijkstra work, and what does it cost?**
Always finalise the unvisited junction with the smallest known cost, then improve its neighbours. With a binary heap it is O((V + E) log V). It needs non-negative costs, because once a junction is finalised we never return to it. (`search.py`)

**Why write your own heap?**
Dijkstra lowers the priority of items already in the queue. My heap remembers each item's slot, so that takes O(log n). Python's `heapq` cannot do it, so the usual workaround is to push a duplicate and skip stale ones. I use that second method in the one-to-all search. (`heap.py`)

**When is A\* guaranteed to be right?**
When the guess never exceeds the true remaining cost. Mine is the straight-line distance divided by the highest speed limit in the network. No road beats that. Greedy search ignores the cost so far, so it has no such guarantee.

**What are landmarks?**
I store times from and to 8 far-apart junctions. The triangle inequality says `d(n, goal) >= d(n, L) - d(goal, L)`, which gives a sharper guess than a straight line. On empty roads the median search drops from about 15,000 junctions to about 1,400.

**Why does A\* help less at rush hour?**
The guess assumes empty roads. When real times are twice as long, the guess is weak and the search spreads wider. Raising it could make it too high and lose the guarantee.

**What is the classic bug in two-way Dijkstra?**
Stopping when the two searches first meet. That point may not be on the best route. You stop only when the two smallest queue values add up to at least the best route found.

**How do turn penalties work?**
The delay depends on the road you came from, so "I am at junction X" is not enough. I search over roads instead: each state is the road you are on. In India we drive on the left, so a right turn crosses traffic and costs 12 seconds against 4 for a left. (`turns.py`)

**Traffic changes while you drive. Is the answer still the best?**
Yes, because leaving later never gets you there earlier. This is the FIFO property, and a test checks it. For the other goals I freeze traffic at the departure time.

**What is a Pareto front?**
The set of routes where you cannot gain time without paying more. The simple approach takes the k fastest routes and filters them, but a cheap route may not be among the k fastest. My search carries time and money together. Because labels arrive in time order, each state needs to remember only its lowest cost so far. (`pareto.py`)

**What is Yen's algorithm, and why add another method?**
It finds the k shortest routes in order by leaving earlier routes at each junction in turn. On a dense map those differ by one side street. The penalty method makes used roads dearer and searches again, which gives routes that look different. (`alternatives.py`)

**How do you order deliveries?**
It is the travelling salesman problem. Held-Karp stores the best way to visit each set of stops and end at each one: O(n² 2ⁿ) instead of n!. That is exact for 10 stops. For 50, I would use a heuristic such as 2-opt. (`tour.py`)

**How do you find the junction near a click?**
A k-d tree splits the points by latitude, then longitude, in turn. A lookup skips every branch that cannot be closer, so it takes O(log n) on average. (`kdtree.py`)

**Why find strongly connected components?**
One-way streets at the edge of the map can trap you. Keeping the largest strongly connected component means every junction can reach every other. (`scc.py`)

**How do you know it is correct?**
About 240 automated tests. Random cities are solved by my code and by NetworkX, brute force, or a slower method, and the answers must match.

**Did you find a problem in the sample code from the brief?**
Yes. Its turn-penalty function changes a state's parent even when the new route is worse, so it can return a wrong path. It also adds the penalty at every junction, even when you go straight. Mine updates the parent only when the cost improves, and measures the turn angle.

**How would you scale this to all of India?**
Contraction hierarchies: add shortcut edges in advance so a query touches only a few hundred nodes. I would write that part in C++ or Rust and take live speeds from a traffic feed.

**What are its limits?**
Traffic is a simulated daily pattern. There are no traffic signals. Fuel and battery figures are estimates. The electric planner allows one charging stop.

## Try these before the interview

- Switch to **Classroom grid** and run Dijkstra by hand on 25 junctions. Check it against the app.
- Change `TURN_SEC` in `costs.py` so a right turn costs 60 seconds, restart, and see which routes change.
- In `search.py`, change `0.999` in `straight_line` to `1.5` and run the tests. See which ones fail, and explain why.

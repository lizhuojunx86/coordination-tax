s = MinStack()
for v in [5, 3, 7, 3, 9]:
    s.push(v)
assert s.get_min() == 3 and s.top() == 9
s.pop(); s.pop()
assert s.get_min() == 3
s.pop()
assert s.get_min() == 3
s.pop()
assert s.get_min() == 5

c = LRUCache(2)
c.put(1, 1); c.put(2, 2)
assert c.get(1) == 1
c.put(3, 3)          # evicts 2
assert c.get(2) == -1
c.put(4, 4)          # evicts 1
assert c.get(1) == -1 and c.get(3) == 3 and c.get(4) == 4

r = RateLimiter(2, 10.0)
assert r.allow(0.0) and r.allow(1.0) and not r.allow(5.0)
assert r.allow(10.5)  # the call at 0.0 has left the window
assert not r.allow(10.6)

a = Matrix([[1, 2], [3, 4]])
b = Matrix([[0, 1], [1, 0]])
assert (a * b) == Matrix([[2, 1], [4, 3]])
assert a.transpose() == Matrix([[1, 3], [2, 4]])
assert Matrix([[1, 2, 3]]) * Matrix([[1], [1], [1]]) == Matrix([[6]])

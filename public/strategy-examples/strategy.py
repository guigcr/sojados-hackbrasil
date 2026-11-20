"""Long only when the 5-session mean exceeds the 20-session mean."""
from collections import deque
import sys

closes = deque(maxlen=20)
for line in sys.stdin:
    closes.append(float(line.split(",")[4]))
    window = list(closes)
    invested = len(window) == 20 and sum(window[-5:]) / 5 > sum(window) / 20
    print(int(invested), flush=True)

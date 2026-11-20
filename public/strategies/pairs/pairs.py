import sys
from math import sqrt

# Input: one adjusted X Y price pair per line, oldest first.
x, y = zip(*(map(float, line.split()) for line in sys.stdin if line.strip()))
train = len(x) // 2
window = 20
assert train >= window and max(x[:train]) > min(x[:train])
mx, my = sum(x[:train]) / train, sum(y[:train]) / train
beta = sum((x[i] - mx) * (y[i] - my) for i in range(train)) / sum(
    (v - mx) ** 2 for v in x[:train]
)
alpha = my - beta * mx
spread = [b - alpha - beta * a for a, b in zip(x, y)]

side = 0
print("row,z,side,pnl")
for t in range(train, len(x)):
    history = spread[t-window:t]
    mean = sum(history) / window
    sd = sqrt(sum((s - mean) ** 2 for s in history) / (window - 1))
    z = (spread[t] - mean) / sd if sd > 1e-12 else 0
    pnl = side * (spread[t] - spread[t-1])
    if side == 0:
        side = 1 if z < -2 else -1 if z > 2 else 0
    elif side * z >= 0:
        side = 0
    print(f"{t},{z:.8f},{side},{pnl:.8f}")

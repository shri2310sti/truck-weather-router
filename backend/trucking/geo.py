"""Small geodesy helpers. Points are (lat, lon) tuples; distances in miles."""
import bisect
import math

EARTH_MI = 3958.8


def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_MI * math.asin(math.sqrt(h))


def cumulative(points, total_mi=None):
    """Cumulative miles along a polyline, optionally rescaled to the router's total."""
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + haversine(a, b))
    if total_mi and cum[-1] > 0:
        k = total_mi / cum[-1]
        cum = [c * k for c in cum]
    return cum


def point_at(points, cum, d):
    if d <= 0:
        return points[0]
    if d >= cum[-1]:
        return points[-1]
    i = bisect.bisect_right(cum, d)
    seg = cum[i] - cum[i - 1]
    t = (d - cum[i - 1]) / seg if seg else 0.0
    return (
        points[i - 1][0] + t * (points[i][0] - points[i - 1][0]),
        points[i - 1][1] + t * (points[i][1] - points[i - 1][1]),
    )


def sample_distances(total, interval):
    """0, interval, 2*interval, ... and always the destination."""
    ds, d = [], 0.0
    while d < total - 1e-6:
        ds.append(d)
        d += interval
    ds.append(total)
    return ds


def segment_miles(ds):
    """Miles of road 'owned' by each checkpoint: half-way to each neighbour."""
    n, total, out = len(ds), ds[-1], []
    for i in range(n):
        lo = 0.0 if i == 0 else (ds[i - 1] + ds[i]) / 2
        hi = total if i == n - 1 else (ds[i] + ds[i + 1]) / 2
        out.append(hi - lo)
    return out

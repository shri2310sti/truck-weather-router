"""Weather risk classification. Pure functions, no I/O.

Level indices: 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel.

Boundary conventions (the brief's ranges overlap at their edges):
  * wind: lower-inclusive      (35 mph is High, 55 mph is No Travel)
  * rain/snow: upper-inclusive (0.25 in/hr is Moderate, >1.00 is No Travel)
"""
LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)

WIND_BOUNDS = (25, 35, 45, 55)
RAIN_BOUNDS = (0.10, 0.25, 0.50, 1.00)
SNOW_BOUNDS = (0.5, 1.0, 2.0, 3.0)


def wind_level(mph):
    return sum(mph >= b for b in WIND_BOUNDS)


def _precip_level(v, bounds):
    if v < bounds[0]:
        return LOW
    for lvl, upper in enumerate(bounds[1:], start=1):
        if v <= upper:
            return lvl
    return NO_TRAVEL


def rain_level(inch_hr):
    return _precip_level(inch_hr, RAIN_BOUNDS)


def snow_level(inch_hr):
    return _precip_level(inch_hr, SNOW_BOUNDS)


def classify(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Return the overall level plus per-factor detail for one checkpoint."""
    w = wind_level(wind_mph)
    load_rule = None
    if wind_mph >= 55:
        w, load_rule = NO_TRAVEL, "Wind >= 55 mph: no travel for any load"
    elif wind_mph >= 45 and load_lb > 30000:
        w, load_rule = NO_TRAVEL, "Wind 45-54 mph with load > 30,000 lb: no travel"
    elif wind_mph >= 35 and load_lb > 40000:
        w, load_rule = max(w, SEVERE), "Wind 35-44 mph with load > 40,000 lb: severe"
    factors = {"wind": w, "rain": rain_level(rain_in_hr), "snow": snow_level(snow_in_hr)}
    level = max(factors.values())
    driver = max(factors, key=lambda k: factors[k]) if level > LOW else None
    return {
        "level": level,
        "label": LEVELS[level],
        "factors": factors,
        "driver": driver,
        "load_rule": load_rule if load_rule and factors["wind"] == level else None,
    }

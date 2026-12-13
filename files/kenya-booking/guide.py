"""The offline trip guide: questions in, a checked bill out.

There is no AI service behind this. It is a short script of questions and a set
of checks against what the site already knows — the trips we sell, the price the
quote engine puts on them for the guest's dates, the train classes and fares,
and the distance from Nairobi to the place they picked. Nothing is guessed: a
figure the site does not hold is left off the bill and named as missing.

The four road rates below are ours to set. They are read from the environment so
the office can change them without touching this file, and every one of them is
printed on the bill so the guest sees what the fuel line is made of.
"""

from __future__ import annotations

import math

import fleet

# The pump price, the vehicle's own consumption and its hire charge all come
# from ``fleet.py``, which holds the office's own figures.

# Nairobi, Wilson Airport: every road trip starts counting from here.
NAIROBI = (-1.3217, 36.8148)

# Words a line needs before we treat the trip price as already paying for the
# road journey. "Pickup & drop-off" and "driver-guide" are not enough on their
# own: every game drive has those, and a Mombasa city break has nothing at all.
ROAD_WORDS = ("4x4", "land cruiser", "landcruiser", "safari vehicle", "road transfer")


def _km(a, b) -> float:
    """Straight-line kilometres between two points."""
    lat1, lon1 = a
    lat2, lon2 = b
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


def road_bill(spot: dict | None, days: int, vehicle_slug: str = "") -> dict | None:
    """Fuel and car hire for a return road journey, in the car the guest chose.

    Fuel is the distance times the car's own consumption at the pump price for
    the fuel it takes. The hire charge is the car's daily rate for every day it
    is out. A driver is added only when the office has set a day rate.
    """
    if not spot or spot.get("latitude") is None or spot.get("longitude") is None:
        return None
    car = fleet.vehicle(vehicle_slug)
    lat, lng = float(spot["latitude"]), float(spot["longitude"])
    one_way = _km(NAIROBI, (lat, lng)) * fleet.ROAD_FACTOR
    journey = one_way * 2
    litres = journey / 100.0 * car["litres_per_100km"]
    price = fleet.fuel_price(car)
    days = max(int(days or 1), 1)
    # Whole shillings on every line, so the bill adds up to the figure we show.
    fuel = float(round(litres * price))
    hire = float(car["hire_per_day"]) * days
    driver_rate = fleet.driver_day()
    driver = float(round(driver_rate)) * days if driver_rate else None
    return {
        "km_one_way": int(round(one_way)),
        "km_journey": int(round(journey)),
        "litres": round(litres, 1),
        "fuel": fuel,
        "driver": driver,
        "driver_rate": driver_rate,
        "hire": hire,
        "days": days,
        "total": fuel + hire + (driver or 0.0),
        "vehicle": car,
        "rates": {
            "fuel_per_litre": price,
            "litres_per_100km": car["litres_per_100km"],
            "hire_per_day": car["hire_per_day"],
            "fuel": car["fuel"],
        },
    }


def trip_has_road(lines) -> bool:
    """True when the trip's own price already pays for a vehicle and a driver."""
    for line in lines or []:
        text = (line.get("label") or "").lower()
        if any(word in text for word in ROAD_WORDS):
            return True
    return False


def deposit_of(total: float, share: float = 0.30) -> float:
    return round(total * share, 2)


def money(value: float) -> str:
    return f"KES {value:,.0f}"

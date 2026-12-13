"""Our cars: what each one burns and what it costs to hire for a day.

The figures are the company's own, given by the office: the fuel a vehicle uses
per 100 km and the hire charge per day. Fuel is priced at the pump price for the
fuel the vehicle takes — diesel for the 4x4s and vans, super petrol for the
petrol cars.

A driver's day rate is not written here because the office has not set one yet.
``DRIVER_PER_DAY`` stays empty until it does, and the bill says the driver is
confirmed with the vehicle instead of showing a number nobody agreed to.
"""

from __future__ import annotations

import os

# Pump prices in shillings, from the office (December 2026).
DIESEL = float(os.environ.get("GUIDE_DIESEL_PER_LITRE", "227.76"))
PETROL = float(os.environ.get("GUIDE_PETROL_PER_LITRE", "226.96"))

# A driver's day, in shillings. Empty until the office sets one.
DRIVER_PER_DAY = os.environ.get("GUIDE_DRIVER_PER_DAY", "").strip()

# The road on the map is longer than the straight line between two points.
ROAD_FACTOR = float(os.environ.get("GUIDE_ROAD_FACTOR", "1.3"))

VEHICLES = [
    {
        "slug": "land-cruiser-70",
        "name": "Toyota Land Cruiser 70, extended 4x4",
        "use": "Game drives and long road safaris",
        "litres_per_100km": 12.0,
        "hire_per_day": 25_000,
        "fuel": "diesel",
    },
    {
        "slug": "hiace-tour-van",
        "name": "Toyota HiAce tour van",
        "use": "Budget road safaris and group tours",
        "litres_per_100km": 9.0,
        "hire_per_day": 15_000,
        "fuel": "diesel",
    },
    {
        "slug": "prado",
        "name": "Toyota Land Cruiser Prado",
        "use": "VIP trips, couples and short park visits",
        "litres_per_100km": 8.0,
        "hire_per_day": 13_000,
        "fuel": "diesel",
    },
    {
        "slug": "rav4",
        "name": "Toyota RAV4",
        "use": "Self-drive on paved and graded park roads",
        "litres_per_100km": 9.0,
        "hire_per_day": 7_000,
        "fuel": "petrol",
    },
    {
        "slug": "noah",
        "name": "Toyota Noah / Voxy",
        "use": "Airport and SGR station transfers",
        "litres_per_100km": 10.0,
        "hire_per_day": 7_000,
        "fuel": "petrol",
    },
    {
        "slug": "alphard",
        "name": "Toyota Alphard / Vellfire",
        "use": "Executive airport and city transfers",
        "litres_per_100km": 11.0,
        "hire_per_day": 12_000,
        "fuel": "petrol",
    },
    {
        "slug": "hiace-commuter",
        "name": "Toyota HiAce Commuter, 14 seats",
        "use": "Large group transfers and shuttles",
        "litres_per_100km": 13.0,
        "hire_per_day": 15_000,
        "fuel": "diesel",
    },
    {
        "slug": "coaster",
        "name": "Toyota Coaster / Mitsubishi Rosa, 25–33 seats",
        "use": "Large overland groups and conference shuttles",
        "litres_per_100km": 18.0,
        "hire_per_day": 25_000,
        "fuel": "diesel",
    },
]

BY_SLUG = {vehicle["slug"]: vehicle for vehicle in VEHICLES}


def vehicle(slug: str) -> dict:
    """The vehicle the guest chose, or the safari 4x4 when none was chosen."""
    return BY_SLUG.get(slug or "", VEHICLES[0])


def fuel_price(vehicle_row: dict) -> float:
    return DIESEL if vehicle_row.get("fuel") == "diesel" else PETROL


def driver_day() -> float | None:
    """The driver's day rate, or None while the office has not set one."""
    if not DRIVER_PER_DAY:
        return None
    try:
        value = float(DRIVER_PER_DAY.replace(",", ""))
    except ValueError:
        return None
    return value if value > 0 else None

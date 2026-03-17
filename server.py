import os
import json
from datetime import datetime, timezone

import swisseph as swe
from mcp.server.fastmcp import FastMCP

import panchanga
from panchanga import Date, Place
from chart_data import (
    SIGNS, SIGN_LORDS, NAKSHATRA_NAMES, NAKSHATRA_LORDS,
    PLANET_NAMES, AYANAMSA_NAMES, SWE_TO_NAME,
)
from interpretive import (
    compute_full_positions, compute_dignity, compute_combustion,
    compute_aspects, compute_conjunctions, compute_house_lordships,
    detect_yogas, compute_dasha_periods, navamsa_longitude,
    get_current_positions, compute_transit_aspects, check_sade_sati,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NAMES_PATH = os.path.join(BASE_DIR, "sanskrit_names.json")

mcp = FastMCP("sky_map")


# ──────────────────────────────────────────────────────────────────────────────
# Tool 1: get_birth_chart
# ──────────────────────────────────────────────────────────────────────────────

@mcp.tool()
def get_birth_chart(
    day: int, month: int, year: int,
    hour: int, minute: int, second: int,
    lat: float, lon: float, tz_offset: float,
    ayanamsa: int = 1,
):
    """
    Calculate a comprehensive Vedic birth chart with Lagna, Navamsa, planetary
    dignities, aspects, conjunctions, house lordships, yogas, and Vimshottari dasha.

    Args:
        day, month, year: Birth date
        hour, minute, second: Birth time (24-hour format)
        lat, lon: Coordinates in decimal degrees
        tz_offset: Timezone offset from UTC in hours
        ayanamsa: Ayanamsa system (1=Lahiri, 3=Raman, 27=Krishnamurti)

    Returns:
        Dictionary with rasi chart, navamsa chart, houses, aspects,
        conjunctions, house lordships, yogas, and vimshottari dasha.
    """
    # Julian Day
    time_decimal = hour + minute / 60 + second / 3600 - tz_offset
    jd = swe.julday(year, month, day, time_decimal)
    place = Place(lat, lon, tz_offset)

    # --- Positions ---
    positions, ayanamsa_deg = compute_full_positions(jd, place, ayanamsa)
    lagna_sign = positions['Lagna']['sign']

    # --- Combustion ---
    combustion = compute_combustion(positions)

    # --- Build rasi_chart output ---
    rasi_chart = {}
    for body in ['Lagna'] + PLANET_NAMES:
        if body not in positions:
            continue
        p = positions[body]
        entry = {
            'sign': SIGNS[p['sign']],
            'sign_num': p['sign'] + 1,
            'degree': p['degree_in_sign'],
            'nakshatra': NAKSHATRA_NAMES[p['nakshatra']],
            'nakshatra_num': p['nakshatra'] + 1,
            'pada': p['pada'],
            'nakshatra_lord': NAKSHATRA_LORDS[p['nakshatra']],
            'formatted': f"{SIGNS[p['sign']]} {p['degree_in_sign']:.2f}\u00b0",
        }
        if body != 'Lagna':
            entry['retrograde'] = p['retrograde']
            entry['speed_deg_per_day'] = p['speed']
            entry['dignity'] = compute_dignity(body, p['sign'], p['degree_in_sign'])
            entry['combustion'] = combustion.get(body)
        rasi_chart[body] = entry

    # --- Navamsa chart ---
    navamsa_chart = {}
    for body in ['Lagna'] + PLANET_NAMES:
        if body not in positions:
            continue
        nav_lng = navamsa_longitude(positions[body]['longitude'])
        nav_sign = int(nav_lng / 30)
        nav_deg = round(nav_lng % 30, 4)
        nak_idx = int(nav_lng / (360 / 27))
        if nak_idx > 26:
            nak_idx = 26
        pada = int((nav_lng % (360 / 27)) / (360 / 108)) + 1
        if pada > 4:
            pada = 4
        navamsa_chart[body] = {
            'sign': SIGNS[nav_sign],
            'sign_num': nav_sign + 1,
            'degree': nav_deg,
            'nakshatra': NAKSHATRA_NAMES[nak_idx],
            'nakshatra_num': nak_idx + 1,
            'pada': pada,
            'nakshatra_lord': NAKSHATRA_LORDS[nak_idx],
            'formatted': f"{SIGNS[nav_sign]} {nav_deg:.2f}\u00b0",
        }

    # --- Houses & lordships ---
    houses, lordships = compute_house_lordships(lagna_sign, positions)

    # --- Aspects ---
    aspects_list, mutual_aspects = compute_aspects(positions)

    # --- Conjunctions ---
    conjunctions = compute_conjunctions(positions, lagna_sign)

    # --- Yogas ---
    yogas = detect_yogas(positions, houses, lordships)

    # --- Vimshottari Dasha ---
    # Convert birth time to JD(UT1) for dasha calculation
    y2, m2, d2, h2, mn2, s2 = swe.utc_time_zone(year, month, day, hour, minute, second, tz_offset)
    jd_et, jd_ut1 = swe.utc_to_jd(y2, m2, d2, h2, mn2, 0, cal=swe.GREG_CAL)
    dasha = compute_dasha_periods(jd_ut1, tz_offset)

    return {
        'birth_info': {
            'date': f"{year:04d}-{month:02d}-{day:02d}",
            'time': f"{hour:02d}:{minute:02d}:{second:02d}",
            'location': {'lat': lat, 'lon': lon, 'tz_offset': tz_offset},
            'ayanamsa': {
                'system': AYANAMSA_NAMES.get(ayanamsa, f'code_{ayanamsa}'),
                'value': round(ayanamsa_deg, 4),
            },
        },
        'rasi_chart': rasi_chart,
        'navamsa_chart': navamsa_chart,
        'houses': houses,
        'aspects': {
            'vedic_drishti': aspects_list,
            'mutual_aspects': mutual_aspects,
        },
        'conjunctions': conjunctions,
        'house_lordships': lordships,
        'yogas': yogas,
        'vimshottari_dasha': dasha,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Tool 2: get_transits
# ──────────────────────────────────────────────────────────────────────────────

@mcp.tool()
def get_transits(
    birth_day: int, birth_month: int, birth_year: int,
    birth_hour: int, birth_minute: int, birth_second: int,
    lat: float, lon: float, tz_offset: float,
    ayanamsa: int = 1,
):
    """
    Get current planetary transits overlaid on a natal chart. Shows where
    each transit planet falls in the natal houses, transit-to-natal aspects,
    Sade Sati status, and current dasha context.

    Args:
        birth_day, birth_month, birth_year: Birth date
        birth_hour, birth_minute, birth_second: Birth time (24-hour format)
        lat, lon: Birth coordinates in decimal degrees
        tz_offset: Timezone offset from UTC in hours
        ayanamsa: Ayanamsa system (1=Lahiri, 3=Raman, 27=Krishnamurti)

    Returns:
        Dictionary with transit positions, transit-to-natal aspects,
        special transits (Sade Sati, Rahu-Ketu axis, Jupiter transit),
        and current dasha context.
    """
    # Natal chart positions
    time_decimal = birth_hour + birth_minute / 60 + birth_second / 3600 - tz_offset
    jd_birth = swe.julday(birth_year, birth_month, birth_day, time_decimal)
    place = Place(lat, lon, tz_offset)
    natal_positions, _ = compute_full_positions(jd_birth, place, ayanamsa)
    natal_lagna_sign = natal_positions['Lagna']['sign']

    # Current transit positions
    transit_positions, jd_now, timestamp = get_current_positions(ayanamsa)

    # Map transit planets to natal houses
    transit_output = {}
    for planet in PLANET_NAMES:
        if planet not in transit_positions:
            continue
        t = transit_positions[planet]
        natal_house = (t['sign'] - natal_lagna_sign) % 12 + 1
        transit_output[planet] = {
            'sign': SIGNS[t['sign']],
            'sign_num': t['sign'] + 1,
            'degree': t['degree_in_sign'],
            'nakshatra': NAKSHATRA_NAMES[t['nakshatra']],
            'pada': t['pada'],
            'retrograde': t['retrograde'],
            'natal_house': natal_house,
            'detail': f"Transit {planet} in {SIGNS[t['sign']]} ({_ordinal(natal_house)} house from natal Lagna)",
        }

    # Transit-to-natal aspects
    transit_natal_aspects = compute_transit_aspects(transit_positions, natal_positions)

    # Special transits
    sade_sati = check_sade_sati(
        transit_positions['Saturn']['sign'],
        natal_positions['Moon']['sign'],
    )

    rahu_ketu_axis = {
        'transit_rahu_sign': SIGNS[transit_positions['Rahu']['sign']],
        'transit_ketu_sign': SIGNS[transit_positions['Ketu']['sign']],
        'natal_house_rahu': (transit_positions['Rahu']['sign'] - natal_lagna_sign) % 12 + 1,
        'natal_house_ketu': (transit_positions['Ketu']['sign'] - natal_lagna_sign) % 12 + 1,
    }

    jup_natal_house = (transit_positions['Jupiter']['sign'] - natal_lagna_sign) % 12 + 1
    jupiter_transit = {
        'natal_house': jup_natal_house,
        'sign': SIGNS[transit_positions['Jupiter']['sign']],
        'retrograde': transit_positions['Jupiter']['retrograde'],
        'detail': f"Jupiter transiting {SIGNS[transit_positions['Jupiter']['sign']]} ({_ordinal(jup_natal_house)} house from natal Lagna)",
    }

    # Current dasha context
    y2, m2, d2, h2, mn2, s2 = swe.utc_time_zone(
        birth_year, birth_month, birth_day,
        birth_hour, birth_minute, birth_second, tz_offset
    )
    jd_et, jd_ut1 = swe.utc_to_jd(y2, m2, d2, h2, mn2, 0, cal=swe.GREG_CAL)
    dasha = compute_dasha_periods(jd_ut1, tz_offset, current_jd=jd_now)

    # Add transit status of dasha lords
    dasha_context = {}
    if dasha.get('current_period'):
        cp = dasha['current_period']
        dasha_context['summary'] = cp.get('summary', '')
        for level in ('mahadasha', 'bhukti', 'antardasha'):
            if level in cp:
                lord_name = cp[level]['lord']
                if lord_name in transit_positions:
                    t = transit_positions[lord_name]
                    nh = (t['sign'] - natal_lagna_sign) % 12 + 1
                    retro = " (retrograde)" if t['retrograde'] else ""
                    dasha_context[f'{level}_lord_transit'] = (
                        f"{lord_name} transiting {SIGNS[t['sign']]} "
                        f"in {_ordinal(nh)} house{retro}"
                    )

    return {
        'query_time': timestamp,
        'transit_positions': transit_output,
        'transit_to_natal_aspects': transit_natal_aspects,
        'special_transits': {
            'sade_sati': sade_sati,
            'rahu_ketu_axis': rahu_ketu_axis,
            'jupiter_transit': jupiter_transit,
        },
        'current_dasha_context': dasha_context,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Tool 3: get_daily_panchanga (enhanced)
# ──────────────────────────────────────────────────────────────────────────────

@mcp.tool()
def get_daily_panchanga(
    day: int, month: int, year: int,
    lat: float, lon: float, tz_offset: float,
):
    """
    Calculate Hindu calendar details (Tithi, Nakshatra, Yoga, Karana, Vara)
    for a specific date and location.

    Args:
        day, month, year: Date
        lat, lon: Coordinates in decimal degrees
        tz_offset: Timezone offset from UTC in hours

    Returns:
        Dictionary with tithi, nakshatra (with pada and lord), yoga,
        karana, vara, sunrise, and sunset.
    """
    with open(NAMES_PATH, "r") as f:
        names_db = json.load(f)

    jd = panchanga.gregorian_to_jd(Date(year, month, day))
    place = Place(lat, lon, tz_offset)

    ti = panchanga.tithi(jd, place)
    nak = panchanga.nakshatra(jd, place)
    yog = panchanga.yoga(jd, place)
    kar = panchanga.karana(jd, place)
    var = panchanga.vaara(jd)

    vara_names = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

    # Nakshatra details
    nak_idx = nak[0] - 1  # convert 1-based to 0-based
    nak_name = NAKSHATRA_NAMES[nak_idx] if 0 <= nak_idx < 27 else names_db["nakshatras"].get(str(nak[0]))

    sunrise_dms = panchanga.sunrise(jd, place)[1]
    sunset_dms = panchanga.sunset(jd, place)[1]

    return {
        'tithi': {
            'name': names_db["tithis"].get(str(ti[0])),
            'num': ti[0],
            'ends_at': _dms_to_time_str(ti[1]),
        },
        'nakshatra': {
            'name': nak_name,
            'num': nak[0],
            'lord': NAKSHATRA_LORDS[nak_idx] if 0 <= nak_idx < 27 else None,
            'ends_at': _dms_to_time_str(nak[1]),
        },
        'yoga': {
            'name': names_db["yogas"].get(str(yog[0])),
            'num': yog[0],
            'ends_at': _dms_to_time_str(yog[1]),
        },
        'karana': {
            'name': names_db.get("karanas", {}).get(str(kar[0])),
            'num': kar[0],
            'ends_at': _dms_to_time_str(kar[1]),
        },
        'vara': {
            'name': vara_names[var] if 0 <= var <= 6 else str(var),
            'weekday_num': var,
        },
        'sunrise': _dms_to_time_str(sunrise_dms),
        'sunset': _dms_to_time_str(sunset_dms),
    }


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _dms_to_time_str(dms):
    """Convert [hours, minutes, seconds] list to HH:MM:SS string."""
    if isinstance(dms, (list, tuple)) and len(dms) >= 3:
        return f"{int(dms[0]):02d}:{int(dms[1]):02d}:{int(dms[2]):02d}"
    return str(dms)


def _ordinal(n):
    s = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    if 11 <= n % 100 <= 13:
        s = 'th'
    return f"{n}{s}"


if __name__ == "__main__":
    mcp.run()

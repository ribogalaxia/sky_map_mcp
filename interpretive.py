from datetime import datetime, timezone
import swisseph as swe
from panchanga import Place, nakshatra_pada, ascendant as calc_ascendant
from chart_data import (
    SIGNS, SIGN_LORDS, EXALTATION, DEBILITATION, MOOLATRIKONA, OWN_SIGNS,
    NATURAL_RELATIONSHIPS, COMBUSTION_ORBS, SPECIAL_ASPECTS,
    NAKSHATRA_NAMES, NAKSHATRA_LORDS, SWE_TO_NAME, NAME_TO_SWE,
    PLANET_NAMES, AYANAMSA_NAMES,
)
import vimsottari


# ---------------------------------------------------------------------------
# 1. Enhanced position calculator
# ---------------------------------------------------------------------------

def compute_full_positions(jd, place, ayanamsa=1):
    """Compute sidereal positions for Lagna + 9 planets with speed and nakshatra.

    Returns dict keyed by planet name (+ 'Lagna'). Each value is a dict with:
        longitude, sign (0-indexed), degree_in_sign, nakshatra (0-indexed),
        pada (1-4), speed, retrograde.
    """
    swe.set_sid_mode(ayanamsa)
    ayanamsa_deg = swe.get_ayanamsa_ut(jd)

    # Lagna
    lat, lon, tz = place
    jd_utc = jd - tz / 24.0
    nirayana_lagna = swe.houses_ex(jd_utc, lat, lon, flags=swe.FLG_SIDEREAL)[1][0]
    nak_num, pada = nakshatra_pada(nirayana_lagna)
    sign = int(nirayana_lagna / 30)
    positions = {
        'Lagna': {
            'longitude': nirayana_lagna,
            'sign': sign,
            'degree_in_sign': round(nirayana_lagna % 30, 4),
            'nakshatra': nak_num - 1,   # convert 1-based to 0-based
            'pada': pada,
            'speed': None,
            'retrograde': False,
        }
    }

    # Planets
    planet_ids = [
        ('Sun', swe.SUN), ('Moon', swe.MOON), ('Mars', swe.MARS),
        ('Mercury', swe.MERCURY), ('Jupiter', swe.JUPITER), ('Venus', swe.VENUS),
        ('Saturn', swe.SATURN), ('Rahu', swe.MEAN_NODE),
    ]

    for name, pid in planet_ids:
        result = swe.calc_ut(jd_utc, pid, flags=swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED)
        lng = result[0][0] % 360
        spd = result[0][3]
        sign = int(lng / 30)
        nak_num, pada = nakshatra_pada(lng)
        positions[name] = {
            'longitude': lng,
            'sign': sign,
            'degree_in_sign': round(lng % 30, 4),
            'nakshatra': nak_num - 1,
            'pada': pada,
            'speed': round(spd, 4),
            'retrograde': spd < 0,
        }

    # Ketu = Rahu + 180
    rahu_lng = positions['Rahu']['longitude']
    ketu_lng = (rahu_lng + 180) % 360
    sign = int(ketu_lng / 30)
    nak_num, pada = nakshatra_pada(ketu_lng)
    positions['Ketu'] = {
        'longitude': ketu_lng,
        'sign': sign,
        'degree_in_sign': round(ketu_lng % 30, 4),
        'nakshatra': nak_num - 1,
        'pada': pada,
        'speed': round(-positions['Rahu']['speed'], 4) if positions['Rahu']['speed'] else None,
        'retrograde': True,  # always retrograde
    }
    # Rahu is also always retrograde in mean node model
    positions['Rahu']['retrograde'] = True

    return positions, ayanamsa_deg


# ---------------------------------------------------------------------------
# 2. Dignity calculator
# ---------------------------------------------------------------------------

def compute_dignity(planet, sign_0idx, degree_in_sign):
    """Return dignity status and explanation for a planet in a given sign/degree.

    Priority: exalted > moolatrikona > own_sign > friendly > neutral > enemy > debilitated
    Rahu/Ketu have limited dignity rules.
    """
    if planet == 'Lagna':
        return None

    sign_name = SIGNS[sign_0idx]
    sign_lord = SIGN_LORDS[sign_0idx]

    # Debilitation check
    if planet in DEBILITATION and DEBILITATION[planet] == sign_0idx:
        return {
            'status': 'debilitated',
            'detail': f"{planet} is debilitated in {sign_name}",
        }

    # Exaltation check
    if planet in EXALTATION and EXALTATION[planet][0] == sign_0idx:
        return {
            'status': 'exalted',
            'detail': f"{planet} is exalted in {sign_name}",
        }

    # Moolatrikona check
    if planet in MOOLATRIKONA:
        mt_sign, mt_start, mt_end = MOOLATRIKONA[planet]
        if sign_0idx == mt_sign and mt_start <= degree_in_sign < mt_end:
            return {
                'status': 'moolatrikona',
                'detail': f"{planet} is in moolatrikona in {sign_name} ({mt_start}-{mt_end} deg)",
            }

    # Own sign check
    if planet in OWN_SIGNS and sign_0idx in OWN_SIGNS[planet]:
        return {
            'status': 'own_sign',
            'detail': f"{planet} is in its own sign {sign_name}",
        }

    # Friendship check (Rahu/Ketu use Saturn's friendships)
    lookup_planet = planet
    if planet in ('Rahu', 'Ketu') and planet not in NATURAL_RELATIONSHIPS:
        lookup_planet = 'Saturn'

    if lookup_planet in NATURAL_RELATIONSHIPS and sign_lord in NATURAL_RELATIONSHIPS.get(lookup_planet, {}):
        rel = NATURAL_RELATIONSHIPS[lookup_planet][sign_lord]
        return {
            'status': rel,
            'detail': f"{planet} in {sign_name} (ruled by {sign_lord}, {rel} of {planet})",
        }

    return {'status': 'neutral', 'detail': f"{planet} in {sign_name}"}


# ---------------------------------------------------------------------------
# 3. Combustion calculator
# ---------------------------------------------------------------------------

def compute_combustion(positions):
    """Check combustion for each planet relative to the Sun.

    Returns dict: planet_name -> {separation_deg, detail} or None if not combust.
    """
    if 'Sun' not in positions:
        return {}

    sun_lng = positions['Sun']['longitude']
    result = {}

    for planet in ('Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn'):
        if planet not in positions:
            continue
        p_lng = positions[planet]['longitude']
        sep = abs(p_lng - sun_lng)
        if sep > 180:
            sep = 360 - sep

        orb = COMBUSTION_ORBS.get(planet, 0)
        # Mercury retrograde: tighter 12-degree orb
        if planet == 'Mercury' and positions[planet].get('retrograde'):
            orb = 12

        if sep < orb:
            result[planet] = {
                'separation_deg': round(sep, 2),
                'detail': f"{planet} is combust ({sep:.1f} deg from Sun, orb {orb} deg)",
            }

    return result


# ---------------------------------------------------------------------------
# 4. Vedic aspects (Drishti)
# ---------------------------------------------------------------------------

def compute_aspects(positions):
    """Compute all Vedic whole-sign aspects between planets.

    Returns (aspects_list, mutual_aspects_list).
    """
    aspects = []
    # Track pairs for mutual aspect detection
    aspect_pairs = {}  # (p1, p2) -> [aspect_type1]

    grahas = [p for p in positions if p != 'Lagna']

    for planet in grahas:
        p_sign = positions[planet]['sign']
        # All planets have 7th house aspect
        aspected_houses = [7]
        if planet in SPECIAL_ASPECTS:
            aspected_houses.extend(SPECIAL_ASPECTS[planet])

        for house_offset in aspected_houses:
            target_sign = (p_sign + house_offset - 1) % 12
            # Find which planets occupy that sign
            for other in grahas:
                if other == planet:
                    continue
                if positions[other]['sign'] == target_sign:
                    aspect_type = '7th_house' if house_offset == 7 else f'special_{house_offset}th'
                    asp = {
                        'aspecting_planet': planet,
                        'aspected_planet': other,
                        'aspect_type': aspect_type,
                        'from_sign': SIGNS[p_sign],
                        'to_sign': SIGNS[target_sign],
                    }
                    aspects.append(asp)

                    # Track for mutual detection
                    pair = tuple(sorted([planet, other]))
                    if pair not in aspect_pairs:
                        aspect_pairs[pair] = []
                    aspect_pairs[pair].append((planet, aspect_type))

    # Also check aspects to Lagna (planets aspecting the Lagna sign)
    if 'Lagna' in positions:
        lagna_sign = positions['Lagna']['sign']
        for planet in grahas:
            p_sign = positions[planet]['sign']
            aspected_houses = [7]
            if planet in SPECIAL_ASPECTS:
                aspected_houses.extend(SPECIAL_ASPECTS[planet])
            for house_offset in aspected_houses:
                target_sign = (p_sign + house_offset - 1) % 12
                if target_sign == lagna_sign:
                    aspect_type = '7th_house' if house_offset == 7 else f'special_{house_offset}th'
                    aspects.append({
                        'aspecting_planet': planet,
                        'aspected_planet': 'Lagna',
                        'aspect_type': aspect_type,
                        'from_sign': SIGNS[p_sign],
                        'to_sign': SIGNS[lagna_sign],
                    })

    # Mutual aspects: pairs where both planets aspect each other
    mutual = []
    for pair, asp_list in aspect_pairs.items():
        planets_aspecting = set(a[0] for a in asp_list)
        if len(planets_aspecting) == 2:
            mutual.append({
                'planet1': pair[0],
                'planet2': pair[1],
                'detail': f"{pair[0]} and {pair[1]} mutually aspect each other",
            })

    return aspects, mutual


# ---------------------------------------------------------------------------
# 5. Conjunction calculator
# ---------------------------------------------------------------------------

def compute_conjunctions(positions, lagna_sign):
    """Find groups of 2+ planets in the same sign (whole-sign conjunctions)."""
    sign_groups = {}
    for planet in PLANET_NAMES:
        if planet not in positions:
            continue
        s = positions[planet]['sign']
        sign_groups.setdefault(s, []).append(planet)

    conjunctions = []
    for sign, planets in sign_groups.items():
        if len(planets) >= 2:
            house = (sign - lagna_sign) % 12 + 1
            conjunctions.append({
                'planets': planets,
                'sign': SIGNS[sign],
                'house': house,
            })

    return conjunctions


# ---------------------------------------------------------------------------
# 6. House lordship calculator
# ---------------------------------------------------------------------------

def compute_house_lordships(lagna_sign, positions):
    """Compute house lords and where each planet is placed."""
    houses = {}
    for h in range(1, 13):
        sign = (lagna_sign + h - 1) % 12
        occupants = []
        if positions.get('Lagna', {}).get('sign') == sign:
            occupants.append('Lagna')
        for planet in PLANET_NAMES:
            if planet in positions and positions[planet]['sign'] == sign:
                occupants.append(planet)
        houses[h] = {
            'sign': SIGNS[sign],
            'sign_num': sign + 1,
            'lord': SIGN_LORDS[sign],
            'planets': occupants,
        }

    # Build lordship map: planet -> {rules_houses, placed_in_house, placed_in_sign}
    lordships = {}
    for planet in PLANET_NAMES:
        if planet not in positions:
            continue
        rules = [h for h, info in houses.items() if info['lord'] == planet]
        placed_sign = positions[planet]['sign']
        placed_house = (placed_sign - lagna_sign) % 12 + 1
        lordships[planet] = {
            'rules_houses': rules,
            'placed_in_house': placed_house,
            'placed_in_sign': SIGNS[placed_sign],
        }

    return houses, lordships


# ---------------------------------------------------------------------------
# 7. Yoga detector
# ---------------------------------------------------------------------------

def _house_from_lagna(planet_sign, lagna_sign):
    return (planet_sign - lagna_sign) % 12 + 1

def _house_from_ref(planet_sign, ref_sign):
    return (planet_sign - ref_sign) % 12 + 1

def _is_kendra(house):
    return house in (1, 4, 7, 10)

def _is_trikona(house):
    return house in (1, 5, 9)

def _is_dusthana(house):
    return house in (6, 8, 12)


def detect_yogas(positions, houses, lordships):
    """Check for major Vedic yogas. Returns list of detected yogas."""
    yogas = []
    lagna_sign = positions['Lagna']['sign']

    # --- Gaja Kesari Yoga ---
    if 'Jupiter' in positions and 'Moon' in positions:
        jup_house_from_moon = _house_from_ref(positions['Jupiter']['sign'], positions['Moon']['sign'])
        if _is_kendra(jup_house_from_moon):
            yogas.append({
                'name': 'Gaja Kesari Yoga',
                'involved_planets': ['Jupiter', 'Moon'],
                'condition': f"Jupiter in {_ordinal(jup_house_from_moon)} house from Moon (kendra)",
                'detail': "Indicates wisdom, fame, and lasting prosperity.",
            })

    # --- Budhaditya Yoga ---
    if 'Sun' in positions and 'Mercury' in positions:
        if positions['Sun']['sign'] == positions['Mercury']['sign']:
            yogas.append({
                'name': 'Budhaditya Yoga',
                'involved_planets': ['Sun', 'Mercury'],
                'condition': "Sun and Mercury conjunct in the same sign",
                'detail': "Indicates intelligence and communication skills.",
            })

    # --- Pancha Mahapurusha Yogas ---
    mahapurusha = [
        ('Mars', 'Ruchaka'),
        ('Mercury', 'Bhadra'),
        ('Jupiter', 'Hamsa'),
        ('Venus', 'Malavya'),
        ('Saturn', 'Shasha'),
    ]
    for planet, yoga_name in mahapurusha:
        if planet not in positions:
            continue
        p_sign = positions[planet]['sign']
        p_house = _house_from_lagna(p_sign, lagna_sign)
        dignity = compute_dignity(planet, p_sign, positions[planet]['degree_in_sign'])
        in_strength = dignity and dignity['status'] in ('exalted', 'own_sign', 'moolatrikona')
        if in_strength and _is_kendra(p_house):
            yogas.append({
                'name': f'{yoga_name} Yoga (Pancha Mahapurusha)',
                'involved_planets': [planet],
                'condition': f"{planet} in {dignity['status']} in {_ordinal(p_house)} house (kendra)",
                'detail': _mahapurusha_meaning(yoga_name),
            })

    # --- Raj Yoga (kendra-trikona lord connection) ---
    kendra_houses = [1, 4, 7, 10]
    trikona_houses = [1, 5, 9]
    kendra_lords = set()
    trikona_lords = set()
    for h in kendra_houses:
        if h in houses:
            kendra_lords.add(houses[h]['lord'])
    for h in trikona_houses:
        if h in houses:
            trikona_lords.add(houses[h]['lord'])

    for kl in kendra_lords:
        for tl in trikona_lords:
            if kl == tl:
                continue
            if kl not in positions or tl not in positions:
                continue
            # Check conjunction
            if positions[kl]['sign'] == positions[tl]['sign']:
                kl_houses = [h for h in kendra_houses if houses.get(h, {}).get('lord') == kl]
                tl_houses = [h for h in trikona_houses if houses.get(h, {}).get('lord') == tl]
                yogas.append({
                    'name': 'Raj Yoga',
                    'involved_planets': sorted([kl, tl]),
                    'condition': f"Kendra lord ({kl}, lord of {kl_houses}) conjunct trikona lord ({tl}, lord of {tl_houses})",
                    'detail': "Combination of angular and trinal lords indicates power and authority.",
                })

    # --- Dharma Karmadhipati Yoga (9th + 10th lord connection) ---
    lord_9 = houses.get(9, {}).get('lord')
    lord_10 = houses.get(10, {}).get('lord')
    if lord_9 and lord_10 and lord_9 != lord_10:
        if lord_9 in positions and lord_10 in positions:
            if positions[lord_9]['sign'] == positions[lord_10]['sign']:
                yogas.append({
                    'name': 'Dharma Karmadhipati Yoga',
                    'involved_planets': sorted([lord_9, lord_10]),
                    'condition': f"9th lord ({lord_9}) conjunct 10th lord ({lord_10})",
                    'detail': "Strong yoga for career success and righteous conduct.",
                })

    # --- Viparita Raj Yoga ---
    dusthana_houses = [6, 8, 12]
    for h in dusthana_houses:
        lord = houses.get(h, {}).get('lord')
        if lord and lord in positions:
            lord_house = _house_from_lagna(positions[lord]['sign'], lagna_sign)
            if _is_dusthana(lord_house) and lord_house != h:
                yogas.append({
                    'name': 'Viparita Raj Yoga',
                    'involved_planets': [lord],
                    'condition': f"{_ordinal(h)} lord ({lord}) placed in {_ordinal(lord_house)} house (dusthana in dusthana)",
                    'detail': "Adversity turning into advantage; gains from difficult situations.",
                })

    # --- Chandra Mangala Yoga ---
    if 'Moon' in positions and 'Mars' in positions:
        if positions['Moon']['sign'] == positions['Mars']['sign']:
            yogas.append({
                'name': 'Chandra Mangala Yoga',
                'involved_planets': ['Moon', 'Mars'],
                'condition': "Moon and Mars conjunct in the same sign",
                'detail': "Indicates financial prosperity and strong willpower.",
            })

    # --- Amala Yoga ---
    for ref_name, ref_key in [('Lagna', 'Lagna'), ('Moon', 'Moon')]:
        if ref_key not in positions:
            continue
        ref_sign = positions[ref_key]['sign']
        tenth_sign = (ref_sign + 9) % 12
        benefics_in_10th = [p for p in ('Jupiter', 'Venus', 'Mercury')
                           if p in positions and positions[p]['sign'] == tenth_sign]
        for b in benefics_in_10th:
            yogas.append({
                'name': 'Amala Yoga',
                'involved_planets': [b],
                'condition': f"Benefic {b} in 10th house from {ref_name}",
                'detail': "Indicates virtuous conduct and a spotless reputation.",
            })

    # --- Kemadruma Yoga (inauspicious) ---
    if 'Moon' in positions:
        moon_sign = positions['Moon']['sign']
        sign_before = (moon_sign - 1) % 12
        sign_after = (moon_sign + 1) % 12
        planets_adjacent = [p for p in ('Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn')
                           if p in positions and positions[p]['sign'] in (sign_before, sign_after)]
        if not planets_adjacent:
            yogas.append({
                'name': 'Kemadruma Yoga',
                'involved_planets': ['Moon'],
                'condition': "No planet (excluding Sun, Rahu, Ketu) in 2nd or 12th from Moon",
                'detail': "May indicate periods of financial or emotional difficulty. Check for cancellation factors.",
            })

    # --- Neecha Bhanga Raj Yoga ---
    for planet in PLANET_NAMES:
        if planet in ('Rahu', 'Ketu') or planet not in positions:
            continue
        p_sign = positions[planet]['sign']
        if planet not in DEBILITATION or DEBILITATION[planet] != p_sign:
            continue
        # Planet is debilitated — check cancellation
        deb_sign_lord = SIGN_LORDS[p_sign]
        if deb_sign_lord in positions:
            lord_house = _house_from_lagna(positions[deb_sign_lord]['sign'], lagna_sign)
            if _is_kendra(lord_house):
                yogas.append({
                    'name': 'Neecha Bhanga Raj Yoga',
                    'involved_planets': [planet, deb_sign_lord],
                    'condition': f"Debilitated {planet}'s sign lord ({deb_sign_lord}) in kendra ({_ordinal(lord_house)} house)",
                    'detail': "Debilitation cancelled; adversity transforms into power.",
                })

    # Deduplicate yogas by (name, sorted planets)
    seen = set()
    unique = []
    for y in yogas:
        key = (y['name'], tuple(sorted(y['involved_planets'])))
        if key not in seen:
            seen.add(key)
            unique.append(y)

    return unique


def _ordinal(n):
    s = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    if 11 <= n % 100 <= 13:
        s = 'th'
    return f"{n}{s}"


def _mahapurusha_meaning(name):
    meanings = {
        'Ruchaka': "Indicates valor, courage, and leadership ability.",
        'Bhadra': "Indicates sharp intellect, eloquence, and business acumen.",
        'Hamsa': "Indicates wisdom, spirituality, and a generous nature.",
        'Malavya': "Indicates luxury, artistic talent, and marital happiness.",
        'Shasha': "Indicates authority, discipline, and political power.",
    }
    return meanings.get(name, "")


# ---------------------------------------------------------------------------
# 8. Vimshottari Dasha integration
# ---------------------------------------------------------------------------

def compute_dasha_periods(jd_birth_ut1, tz_offset, current_jd=None):
    """Compute dasha timeline and identify current period.

    Uses vimsottari.py functions. Converts JD dates to YYYY-MM-DD strings.
    """
    if current_jd is None:
        now = datetime.now(timezone.utc)
        current_jd = swe.julday(now.year, now.month, now.day,
                                now.hour + now.minute / 60.0 + now.second / 3600.0)

    dashas = vimsottari.vimsottari_mahadasa(jd_birth_ut1)

    # Build mahadasha sequence with start/end dates
    mahadasha_seq = []
    lords_in_order = list(dashas.keys())
    for i, lord in enumerate(lords_in_order):
        start_jd = dashas[lord]
        end_jd = dashas[lords_in_order[i + 1]] if i + 1 < len(lords_in_order) else (
            start_jd + vimsottari.mahadasa[lord] * vimsottari.vimsottari_year
        )
        mahadasha_seq.append({
            'lord': SWE_TO_NAME.get(lord, str(lord)),
            'start': _jd_to_date_str(start_jd, tz_offset),
            'end': _jd_to_date_str(end_jd, tz_offset),
        })

    # Find current mahadasha
    current_maha_lord = vimsottari.where_occurs(current_jd, dashas)
    if current_maha_lord is None:
        return {'mahadasha_sequence': mahadasha_seq, 'current_period': None}

    # Current bhukti
    bhuktis = vimsottari.vimsottari_bhukti(current_maha_lord, dashas[current_maha_lord])
    current_bhukti_lord = vimsottari.where_occurs(current_jd, bhuktis)

    current_period = {
        'mahadasha': {
            'lord': SWE_TO_NAME.get(current_maha_lord, str(current_maha_lord)),
        },
    }

    if current_bhukti_lord is not None:
        # Current antardasha
        antara = vimsottari.vimsottari_antara(current_maha_lord, current_bhukti_lord, bhuktis[current_bhukti_lord])
        current_antara_lord = vimsottari.where_occurs(current_jd, antara)

        current_period['bhukti'] = {
            'lord': SWE_TO_NAME.get(current_bhukti_lord, str(current_bhukti_lord)),
        }
        if current_antara_lord is not None:
            current_period['antardasha'] = {
                'lord': SWE_TO_NAME.get(current_antara_lord, str(current_antara_lord)),
            }

    # Summary
    parts = [f"{current_period['mahadasha']['lord']} Mahadasha"]
    if 'bhukti' in current_period:
        parts.append(f"{current_period['bhukti']['lord']} Bhukti")
    if 'antardasha' in current_period:
        parts.append(f"{current_period['antardasha']['lord']} Antardasha")
    current_period['summary'] = ' / '.join(parts)

    # Birth nakshatra (from Moon position used by vimsottari)
    nak_idx, _ = vimsottari.nakshatra_position(jd_birth_ut1)
    birth_nak = {
        'name': NAKSHATRA_NAMES[nak_idx],
        'lord': SWE_TO_NAME.get(vimsottari.adhipati(nak_idx), ''),
    }

    return {
        'birth_nakshatra': birth_nak,
        'mahadasha_sequence': mahadasha_seq,
        'current_period': current_period,
    }


def _jd_to_date_str(jd, tz_offset=0):
    y, m, d, h = swe.revjul(jd + tz_offset / 24.0)
    return f"{y:04d}-{m:02d}-{d:02d}"


# ---------------------------------------------------------------------------
# 9. Transit functions
# ---------------------------------------------------------------------------

def get_current_positions(ayanamsa=1):
    """Compute current planetary positions (at this instant)."""
    now = datetime.now(timezone.utc)
    jd_now = swe.julday(now.year, now.month, now.day,
                        now.hour + now.minute / 60.0 + now.second / 3600.0)

    swe.set_sid_mode(ayanamsa)

    transit = {}
    planet_ids = [
        ('Sun', swe.SUN), ('Moon', swe.MOON), ('Mars', swe.MARS),
        ('Mercury', swe.MERCURY), ('Jupiter', swe.JUPITER), ('Venus', swe.VENUS),
        ('Saturn', swe.SATURN), ('Rahu', swe.MEAN_NODE),
    ]
    for name, pid in planet_ids:
        result = swe.calc_ut(jd_now, pid, flags=swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED)
        lng = result[0][0] % 360
        spd = result[0][3]
        sign = int(lng / 30)
        nak_num, pada = nakshatra_pada(lng)
        transit[name] = {
            'longitude': lng,
            'sign': sign,
            'degree_in_sign': round(lng % 30, 4),
            'nakshatra': nak_num - 1,
            'pada': pada,
            'speed': round(spd, 4),
            'retrograde': spd < 0,
        }

    rahu_lng = transit['Rahu']['longitude']
    ketu_lng = (rahu_lng + 180) % 360
    sign = int(ketu_lng / 30)
    nak_num, pada = nakshatra_pada(ketu_lng)
    transit['Ketu'] = {
        'longitude': ketu_lng,
        'sign': sign,
        'degree_in_sign': round(ketu_lng % 30, 4),
        'nakshatra': nak_num - 1,
        'pada': pada,
        'speed': round(-transit['Rahu']['speed'], 4) if transit['Rahu']['speed'] else None,
        'retrograde': True,
    }
    transit['Rahu']['retrograde'] = True

    return transit, jd_now, now.isoformat()


def compute_transit_aspects(transit_positions, natal_positions):
    """Compute Vedic aspects from transit planets to natal planets."""
    aspects = []
    transit_grahas = [p for p in transit_positions if p != 'Lagna']
    natal_targets = list(natal_positions.keys())

    for t_planet in transit_grahas:
        t_sign = transit_positions[t_planet]['sign']
        aspected_houses = [7]
        if t_planet in SPECIAL_ASPECTS:
            aspected_houses.extend(SPECIAL_ASPECTS[t_planet])

        for house_offset in aspected_houses:
            target_sign = (t_sign + house_offset - 1) % 12
            for n_target in natal_targets:
                if natal_positions[n_target]['sign'] == target_sign:
                    aspect_type = '7th_house' if house_offset == 7 else f'special_{house_offset}th'
                    aspects.append({
                        'transit_planet': t_planet,
                        'natal_target': n_target,
                        'aspect_type': aspect_type,
                        'transit_sign': SIGNS[t_sign],
                        'natal_sign': SIGNS[target_sign],
                    })

        # Also check conjunction (transit planet in same sign as natal planet)
        for n_target in natal_targets:
            if n_target == t_planet and transit_positions[t_planet]['sign'] == natal_positions[n_target]['sign']:
                # Transit over natal position (conjunction/transit)
                aspects.append({
                    'transit_planet': t_planet,
                    'natal_target': n_target,
                    'aspect_type': 'conjunction',
                    'transit_sign': SIGNS[t_sign],
                    'natal_sign': SIGNS[natal_positions[n_target]['sign']],
                })
            elif n_target != t_planet and natal_positions[n_target]['sign'] == t_sign:
                # Transit planet conjunct a different natal planet
                aspects.append({
                    'transit_planet': t_planet,
                    'natal_target': n_target,
                    'aspect_type': 'conjunction',
                    'transit_sign': SIGNS[t_sign],
                    'natal_sign': SIGNS[natal_positions[n_target]['sign']],
                })

    # Deduplicate
    seen = set()
    unique = []
    for a in aspects:
        key = (a['transit_planet'], a['natal_target'], a['aspect_type'])
        if key not in seen:
            seen.add(key)
            unique.append(a)

    return unique


def check_sade_sati(transit_saturn_sign, natal_moon_sign):
    """Check Sade Sati phase based on Saturn's transit relative to natal Moon."""
    diff = (transit_saturn_sign - natal_moon_sign) % 12
    if diff == 11:  # 12th from Moon
        return {'active': True, 'phase': 'rising', 'detail': "Saturn transiting 12th from natal Moon (Sade Sati rising phase)"}
    elif diff == 0:  # Same sign as Moon
        return {'active': True, 'phase': 'peak', 'detail': "Saturn transiting over natal Moon sign (Sade Sati peak phase)"}
    elif diff == 1:  # 2nd from Moon
        return {'active': True, 'phase': 'setting', 'detail': "Saturn transiting 2nd from natal Moon (Sade Sati setting phase)"}
    else:
        return {'active': False, 'phase': 'not_active', 'detail': "Sade Sati is not active"}


# ---------------------------------------------------------------------------
# Navamsa longitude helper (from original server.py)
# ---------------------------------------------------------------------------

def navamsa_longitude(longitude):
    """Convert sidereal longitude to Navamsa chart position."""
    sign = int(longitude / 30)
    degree_in_sign = longitude % 30
    navamsa_pada = int(degree_in_sign / (30 / 9))

    if sign % 4 == 0:
        navamsa_sign = (sign + navamsa_pada) % 12
    elif sign % 4 == 1:
        navamsa_sign = (sign + 9 + navamsa_pada) % 12
    elif sign % 4 == 2:
        navamsa_sign = (sign + 6 + navamsa_pada) % 12
    else:
        navamsa_sign = (sign + 3 + navamsa_pada) % 12

    return navamsa_sign * 30 + (degree_in_sign % (30 / 9)) * 9

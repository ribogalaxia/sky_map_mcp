import swisseph as swe

SIGNS = [
    'Aries', 'Taurus', 'Gemini', 'Cancer', 'Leo', 'Virgo',
    'Libra', 'Scorpio', 'Sagittarius', 'Capricorn', 'Aquarius', 'Pisces'
]

# 0-indexed sign -> ruling planet name
SIGN_LORDS = {
    0: 'Mars', 1: 'Venus', 2: 'Mercury', 3: 'Moon',
    4: 'Sun', 5: 'Mercury', 6: 'Venus', 7: 'Mars',
    8: 'Jupiter', 9: 'Saturn', 10: 'Saturn', 11: 'Jupiter'
}

# Exaltation: planet -> (sign_0indexed, exact_degree_in_sign)
EXALTATION = {
    'Sun':     (0, 10),    # Aries 10
    'Moon':    (1, 3),     # Taurus 3
    'Mars':    (9, 28),    # Capricorn 28
    'Mercury': (5, 15),    # Virgo 15
    'Jupiter': (3, 5),     # Cancer 5
    'Venus':   (11, 27),   # Pisces 27
    'Saturn':  (6, 20),    # Libra 20
    'Rahu':    (1, 20),    # Taurus 20
    'Ketu':    (7, 20),    # Scorpio 20
}

# Debilitation: planet -> sign_0indexed (180 deg opposite exaltation sign)
DEBILITATION = {
    'Sun': 6, 'Moon': 7, 'Mars': 3, 'Mercury': 11,
    'Jupiter': 9, 'Venus': 5, 'Saturn': 0,
    'Rahu': 7, 'Ketu': 1,
}

# Moolatrikona: planet -> (sign_0indexed, start_degree, end_degree)
MOOLATRIKONA = {
    'Sun':     (4, 0, 20),     # Leo 0-20
    'Moon':    (1, 3, 30),     # Taurus 3-30
    'Mars':    (0, 0, 12),     # Aries 0-12
    'Mercury': (5, 15, 20),    # Virgo 15-20
    'Jupiter': (8, 0, 10),     # Sagittarius 0-10
    'Venus':   (6, 0, 15),     # Libra 0-15
    'Saturn':  (10, 0, 20),    # Aquarius 0-20
}

# Own signs: planet -> list of 0-indexed signs
OWN_SIGNS = {
    'Sun':     [4],        # Leo
    'Moon':    [3],        # Cancer
    'Mars':    [0, 7],     # Aries, Scorpio
    'Mercury': [2, 5],     # Gemini, Virgo
    'Jupiter': [8, 11],    # Sagittarius, Pisces
    'Venus':   [1, 6],     # Taurus, Libra
    'Saturn':  [9, 10],    # Capricorn, Aquarius
    'Rahu':    [10],       # Aquarius
    'Ketu':    [7],        # Scorpio
}

# Natural (Naisargika) planetary relationships
NATURAL_RELATIONSHIPS = {
    'Sun': {
        'Moon': 'friend', 'Mars': 'friend', 'Jupiter': 'friend',
        'Venus': 'enemy', 'Saturn': 'enemy', 'Mercury': 'neutral',
        'Rahu': 'enemy', 'Ketu': 'enemy',
    },
    'Moon': {
        'Sun': 'friend', 'Mercury': 'friend',
        'Mars': 'neutral', 'Jupiter': 'neutral', 'Venus': 'neutral', 'Saturn': 'neutral',
        'Rahu': 'enemy', 'Ketu': 'enemy',
    },
    'Mars': {
        'Sun': 'friend', 'Moon': 'friend', 'Jupiter': 'friend',
        'Mercury': 'enemy',
        'Venus': 'neutral', 'Saturn': 'neutral',
        'Rahu': 'enemy', 'Ketu': 'enemy',
    },
    'Mercury': {
        'Sun': 'friend', 'Venus': 'friend',
        'Moon': 'enemy',
        'Mars': 'neutral', 'Jupiter': 'neutral', 'Saturn': 'neutral',
        'Rahu': 'neutral', 'Ketu': 'neutral',
    },
    'Jupiter': {
        'Sun': 'friend', 'Moon': 'friend', 'Mars': 'friend',
        'Mercury': 'enemy', 'Venus': 'enemy',
        'Saturn': 'neutral',
        'Rahu': 'enemy', 'Ketu': 'enemy',
    },
    'Venus': {
        'Mercury': 'friend', 'Saturn': 'friend',
        'Sun': 'enemy', 'Moon': 'enemy',
        'Mars': 'neutral', 'Jupiter': 'neutral',
        'Rahu': 'neutral', 'Ketu': 'neutral',
    },
    'Saturn': {
        'Mercury': 'friend', 'Venus': 'friend',
        'Sun': 'enemy', 'Moon': 'enemy', 'Mars': 'enemy',
        'Jupiter': 'neutral',
        'Rahu': 'friend', 'Ketu': 'friend',
    },
    'Rahu': {
        'Mercury': 'friend', 'Venus': 'friend', 'Saturn': 'friend',
        'Sun': 'enemy', 'Moon': 'enemy', 'Mars': 'enemy',
        'Jupiter': 'neutral',
        'Ketu': 'neutral',
    },
    'Ketu': {
        'Mercury': 'friend', 'Venus': 'friend', 'Saturn': 'friend',
        'Sun': 'enemy', 'Moon': 'enemy', 'Mars': 'enemy',
        'Jupiter': 'neutral',
        'Rahu': 'neutral',
    },
}

# Combustion orbs in degrees from the Sun
# Mercury retrograde uses a tighter 12-degree orb (handled in code)
COMBUSTION_ORBS = {
    'Moon': 12, 'Mars': 17, 'Mercury': 14, 'Jupiter': 11,
    'Venus': 10, 'Saturn': 15,
}

# Vedic special aspects: planet -> list of additional houses aspected (beyond 7th)
SPECIAL_ASPECTS = {
    'Mars':    [4, 8],
    'Jupiter': [5, 9],
    'Saturn':  [3, 10],
    'Rahu':    [5, 9],
    'Ketu':    [5, 9],
}

NAKSHATRA_NAMES = [
    'Ashwini', 'Bharani', 'Krittika', 'Rohini', 'Mrigashira', 'Ardra',
    'Punarvasu', 'Pushya', 'Ashlesha', 'Magha', 'Purva Phalguni', 'Uttara Phalguni',
    'Hasta', 'Chitra', 'Swati', 'Vishakha', 'Anuradha', 'Jyeshtha',
    'Moola', 'Purva Ashadha', 'Uttara Ashadha', 'Shravana', 'Dhanishtha',
    'Shatabhisha', 'Purva Bhadrapada', 'Uttara Bhadrapada', 'Revati',
]

# Repeating 9-planet cycle: Ketu, Venus, Sun, Moon, Mars, Rahu, Jupiter, Saturn, Mercury
NAKSHATRA_LORDS = [
    'Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury',
    'Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury',
    'Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury',
]

# Swiss Ephemeris constant -> English name
SWE_TO_NAME = {
    swe.SUN: 'Sun', swe.MOON: 'Moon', swe.MARS: 'Mars',
    swe.MERCURY: 'Mercury', swe.JUPITER: 'Jupiter', swe.VENUS: 'Venus',
    swe.SATURN: 'Saturn', swe.MEAN_NODE: 'Rahu', swe.PLUTO: 'Ketu',
}

# English name -> Swiss Ephemeris constant
NAME_TO_SWE = {v: k for k, v in SWE_TO_NAME.items()}

PLANET_NAMES = ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu']

AYANAMSA_NAMES = {
    swe.SIDM_LAHIRI: 'Lahiri',
    swe.SIDM_RAMAN: 'Raman',
    swe.SIDM_KRISHNAMURTI: 'Krishnamurti',
    swe.SIDM_TRUE_CITRA: 'True Chitrapaksha',
}

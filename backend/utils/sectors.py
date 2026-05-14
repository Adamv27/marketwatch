"""Sector classification and historical seasonality bias.

Sourced from the Stock Trader's Almanac (Hirsch) sector seasonality tables.
Used as context only, never folded into the composite filing score.
"""
import re


CONSUMER_DISCRETIONARY = 'consumer_discretionary'
CONSUMER_STAPLES = 'consumer_staples'
TECHNOLOGY = 'technology'
SEMICONDUCTORS = 'semiconductors'
ENERGY = 'energy'
FINANCIALS = 'financials'
HEALTHCARE = 'healthcare'
INDUSTRIALS = 'industrials'
MATERIALS = 'materials'
GOLD_MINERS = 'gold_miners'
TRANSPORTATION = 'transportation'
UTILITIES = 'utilities'
REAL_ESTATE = 'real_estate'
TELECOM = 'telecom'
UNKNOWN = 'unknown'


SECTOR_LABELS = {
    CONSUMER_DISCRETIONARY: 'Consumer Discretionary',
    CONSUMER_STAPLES: 'Consumer Staples',
    TECHNOLOGY: 'Technology',
    SEMICONDUCTORS: 'Semiconductors',
    ENERGY: 'Energy',
    FINANCIALS: 'Financials',
    HEALTHCARE: 'Healthcare',
    INDUSTRIALS: 'Industrials',
    MATERIALS: 'Materials',
    GOLD_MINERS: 'Gold & Precious Metals',
    TRANSPORTATION: 'Transportation',
    UTILITIES: 'Utilities',
    REAL_ESTATE: 'Real Estate',
    TELECOM: 'Telecom / Communications',
    UNKNOWN: 'Unknown',
}


# Monthly bias on a -2..+2 scale (Jan=index 0). Sourced from the Almanac's
# sector seasonality tables, simplified to integer buckets.
#   +2 strong tailwind, +1 mild tailwind, 0 neutral,
#   -1 mild headwind, -2 strong headwind.
SECTOR_SEASONALITY = {
    CONSUMER_DISCRETIONARY: {
        'months': [1, 0, 0, 1, -1, -1, -1, -1, 0, 1, 2, 2],
        'note': 'Retail and discretionary spending peak Nov–Jan around the holidays; summer is historically the weakest stretch.',
    },
    CONSUMER_STAPLES: {
        'months': [0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0],
        'note': 'Defensive — staples tend to outperform during the weaker summer market months rather than on a calendar tailwind.',
    },
    TECHNOLOGY: {
        'months': [1, 1, 1, 1, 0, -1, -1, 0, -1, 1, 2, 2],
        'note': 'Tech rides the "Best Six Months" (Nov–Apr) plus holiday demand and the Q4 earnings cycle; summer doldrums hit Jun–Sep.',
    },
    SEMICONDUCTORS: {
        'months': [1, 1, 0, 1, 0, -1, -2, -1, -1, 2, 2, 1],
        'note': 'Semis show one of the sharpest seasonal patterns: strong Oct–Dec build cycle, weak Jul–Sep (the classic "summer chip slump").',
    },
    ENERGY: {
        'months': [0, 1, 1, 2, 1, 0, -1, -1, -2, -1, 0, 0],
        'note': 'Crude and refiners run up Feb–May as the market front-runs summer driving demand; Jul–Oct historically weakest.',
    },
    FINANCIALS: {
        'months': [1, 1, 1, 1, 0, -1, 0, -1, -1, 1, 1, 1],
        'note': 'Banks and financials align closely with the broad "Best Six Months" (Oct–Apr) and lag through the summer.',
    },
    HEALTHCARE: {
        'months': [2, 1, 1, 0, 0, 0, 0, 1, 1, 1, 1, 1],
        'note': 'Biotech/pharma run from late summer into early year, peaking around the January JPM Healthcare conference.',
    },
    INDUSTRIALS: {
        'months': [1, 1, 1, 1, 0, -1, -1, -1, -1, 1, 1, 1],
        'note': 'Industrials and construction front-run the spring building season from Oct onward; weakest in mid-summer.',
    },
    MATERIALS: {
        'months': [1, 1, 1, 1, 1, 0, -1, -1, -1, 0, 0, 1],
        'note': 'Chemicals and base materials are historically strongest Dec–May, weakest in late summer.',
    },
    GOLD_MINERS: {
        'months': [0, 1, 0, 0, 0, 0, 1, 2, 1, 0, 0, 0],
        'note': 'Gold and miners run on a different cycle — strongest Jul–Oct on festival demand and safe-haven flows.',
    },
    TRANSPORTATION: {
        'months': [1, 1, 1, 1, 0, -1, -2, -1, -1, 1, 1, 1],
        'note': 'Transports broadly track the "Best Six Months"; airlines weaken sharply after summer travel.',
    },
    UTILITIES: {
        'months': [0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0],
        'note': 'Defensive — utilities lead during the weaker summer months and broad-market corrections, not on a calendar bias.',
    },
    REAL_ESTATE: {
        'months': [0, 0, 1, 1, 1, 0, 0, 0, -1, 1, 1, 1],
        'note': 'REITs see two seasonal windows: spring (Mar–May) and the year-end rate-driven rally (Oct–Dec).',
    },
    TELECOM: {
        'months': [1, 0, 0, 1, 0, 0, 0, -1, -1, 0, 1, 1],
        'note': 'Telecom roughly tracks the broad market — mild bias toward the Best Six Months, mild weakness in Aug–Sep.',
    },
    UNKNOWN: {
        'months': [0] * 12,
        'note': 'No sector classification available for this filing.',
    },
}


# SIC code ranges mapped to sectors. Specific overrides (single-code or narrow
# bands) are checked first; broader ranges are the fallback.
_SIC_OVERRIDES = {
    1040: GOLD_MINERS,
    2834: HEALTHCARE,  # Pharmaceutical preparations
    2835: HEALTHCARE,  # In-vitro diagnostics
    2836: HEALTHCARE,  # Biological products
    3571: TECHNOLOGY,  # Electronic computers
    3572: TECHNOLOGY,  # Computer storage
    3576: TECHNOLOGY,  # Computer comms equipment
    3577: TECHNOLOGY,  # Computer peripherals
    3674: SEMICONDUCTORS,
    3711: CONSUMER_DISCRETIONARY,  # Motor vehicles
    3841: HEALTHCARE,  # Surgical & medical instruments
    3845: HEALTHCARE,  # Electromedical apparatus
    6770: FINANCIALS,
    6798: REAL_ESTATE,  # REITs
}

_SIC_RANGES = [
    (100, 999, MATERIALS),         # Agriculture (rough)
    (1000, 1099, MATERIALS),       # Metal mining (gold handled above)
    (1300, 1389, ENERGY),          # Oil & gas extraction
    (1400, 1499, MATERIALS),       # Non-metallic mining
    (1500, 1799, INDUSTRIALS),     # Construction
    (2000, 2099, CONSUMER_STAPLES),
    (2100, 2199, CONSUMER_STAPLES),
    (2200, 2399, CONSUMER_DISCRETIONARY),  # Textiles & apparel
    (2400, 2499, MATERIALS),       # Lumber
    (2500, 2599, CONSUMER_DISCRETIONARY),  # Furniture
    (2600, 2699, MATERIALS),       # Paper
    (2700, 2799, TELECOM),         # Publishing
    (2800, 2899, MATERIALS),       # Chemicals (pharma handled above)
    (2900, 2999, ENERGY),          # Petroleum refining
    (3000, 3099, MATERIALS),       # Rubber
    (3100, 3199, CONSUMER_DISCRETIONARY),  # Leather
    (3200, 3299, MATERIALS),       # Stone/clay/glass
    (3300, 3399, MATERIALS),       # Primary metals
    (3400, 3499, INDUSTRIALS),     # Fabricated metal
    (3500, 3599, INDUSTRIALS),     # Industrial machinery (computers handled above)
    (3600, 3699, TECHNOLOGY),      # Electronics (semis handled above)
    (3700, 3799, INDUSTRIALS),     # Transportation equipment
    (3800, 3899, TECHNOLOGY),      # Instruments (medical handled above)
    (3900, 3999, CONSUMER_DISCRETIONARY),
    (4000, 4099, TRANSPORTATION),  # Railroad
    (4100, 4199, TRANSPORTATION),  # Motor transit
    (4200, 4299, TRANSPORTATION),  # Trucking & warehousing
    (4400, 4499, TRANSPORTATION),  # Water transport
    (4500, 4599, TRANSPORTATION),  # Air transport
    (4700, 4799, TRANSPORTATION),
    (4800, 4899, TELECOM),
    (4900, 4999, UTILITIES),
    (5000, 5199, CONSUMER_DISCRETIONARY),  # Wholesale
    (5200, 5399, CONSUMER_DISCRETIONARY),  # General retail
    (5400, 5499, CONSUMER_STAPLES),        # Food retail
    (5500, 5999, CONSUMER_DISCRETIONARY),  # Other retail
    (6000, 6199, FINANCIALS),      # Depository institutions
    (6200, 6299, FINANCIALS),      # Securities
    (6300, 6499, FINANCIALS),      # Insurance
    (6500, 6599, REAL_ESTATE),
    (6700, 6799, FINANCIALS),      # Holding & other (REITs handled above)
    (7000, 7099, CONSUMER_DISCRETIONARY),  # Hotels
    (7200, 7299, CONSUMER_DISCRETIONARY),
    (7300, 7399, TECHNOLOGY),      # Business services (incl. software/IT)
    (7400, 7799, CONSUMER_DISCRETIONARY),
    (7800, 7999, CONSUMER_DISCRETIONARY),  # Entertainment
    (8000, 8099, HEALTHCARE),      # Health services
    (8200, 8299, CONSUMER_DISCRETIONARY),  # Education
    (8700, 8799, INDUSTRIALS),     # Engineering & professional services
]


_SIC_CODE_RE = re.compile(r'\[(\d{3,4})\]')


def extract_sic_code(sic_text: str) -> int | None:
    """Pull the 4-digit SIC code from strings like 'ELECTRIC SERVICES [4911]'."""
    if not sic_text:
        return None
    match = _SIC_CODE_RE.search(sic_text)
    if match:
        return int(match.group(1))
    # Fall back: the field might already be a bare numeric string
    stripped = sic_text.strip()
    if stripped.isdigit():
        return int(stripped)
    return None


def sic_to_sector(sic_text: str) -> str:
    code = extract_sic_code(sic_text)
    if code is None:
        return UNKNOWN
    if code in _SIC_OVERRIDES:
        return _SIC_OVERRIDES[code]
    for low, high, sector in _SIC_RANGES:
        if low <= code <= high:
            return sector
    return UNKNOWN


def seasonality_for(sector: str, month: int) -> dict:
    entry = SECTOR_SEASONALITY.get(sector, SECTOR_SEASONALITY[UNKNOWN])
    bias_value = entry['months'][month - 1]
    return {
        'value': bias_value,
        'note': entry['note'],
    }

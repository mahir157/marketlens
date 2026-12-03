"""The tracked universe: 100 large-cap US stocks across all 11 GICS sectors, plus SPY.

Membership is a fixed, hand-picked list (not a point-in-time index), so results
carry survivorship bias. See the README for why that is acceptable here.
"""

from __future__ import annotations

from .config import BENCHMARK

SECTORS = [
    "Information Technology", "Communication Services", "Consumer Discretionary",
    "Financials", "Health Care", "Industrials", "Consumer Staples", "Energy",
    "Utilities", "Real Estate", "Materials",
]

_BY_SECTOR: dict[str, list[tuple[str, str]]] = {
    "Information Technology": [
        ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("NVDA", "NVIDIA"), ("AVGO", "Broadcom"),
        ("ORCL", "Oracle"), ("CRM", "Salesforce"), ("ADBE", "Adobe"),
        ("AMD", "Advanced Micro Devices"), ("CSCO", "Cisco Systems"), ("QCOM", "Qualcomm"),
        ("NOW", "ServiceNow"), ("TXN", "Texas Instruments"), ("IBM", "IBM"), ("INTU", "Intuit"),
    ],
    "Communication Services": [
        ("GOOGL", "Alphabet"), ("META", "Meta Platforms"), ("NFLX", "Netflix"),
        ("DIS", "Walt Disney"), ("CMCSA", "Comcast"), ("T", "AT&T"), ("VZ", "Verizon"),
        ("TMUS", "T-Mobile US"),
    ],
    "Consumer Discretionary": [
        ("AMZN", "Amazon"), ("TSLA", "Tesla"), ("HD", "Home Depot"), ("MCD", "McDonald's"),
        ("NKE", "Nike"), ("LOW", "Lowe's"), ("SBUX", "Starbucks"), ("BKNG", "Booking Holdings"),
        ("TJX", "TJX Companies"), ("GM", "General Motors"), ("F", "Ford Motor"),
    ],
    "Financials": [
        ("JPM", "JPMorgan Chase"), ("BAC", "Bank of America"), ("WFC", "Wells Fargo"),
        ("GS", "Goldman Sachs"), ("MS", "Morgan Stanley"), ("C", "Citigroup"),
        ("BLK", "BlackRock"), ("AXP", "American Express"), ("V", "Visa"), ("MA", "Mastercard"),
        ("COF", "Capital One"), ("SCHW", "Charles Schwab"), ("PGR", "Progressive"),
    ],
    "Health Care": [
        ("UNH", "UnitedHealth Group"), ("LLY", "Eli Lilly"), ("JNJ", "Johnson & Johnson"),
        ("ABBV", "AbbVie"), ("MRK", "Merck"), ("PFE", "Pfizer"), ("TMO", "Thermo Fisher Scientific"),
        ("ABT", "Abbott Laboratories"), ("AMGN", "Amgen"), ("ISRG", "Intuitive Surgical"),
        ("DHR", "Danaher"), ("BMY", "Bristol-Myers Squibb"),
    ],
    "Industrials": [
        ("CAT", "Caterpillar"), ("GE", "GE Aerospace"), ("RTX", "RTX"), ("HON", "Honeywell"),
        ("UNP", "Union Pacific"), ("BA", "Boeing"), ("LMT", "Lockheed Martin"),
        ("DE", "Deere & Company"), ("UPS", "United Parcel Service"), ("ETN", "Eaton"),
    ],
    "Consumer Staples": [
        ("PG", "Procter & Gamble"), ("KO", "Coca-Cola"), ("PEP", "PepsiCo"), ("COST", "Costco"),
        ("WMT", "Walmart"), ("PM", "Philip Morris International"), ("MDLZ", "Mondelez International"),
        ("CL", "Colgate-Palmolive"), ("MO", "Altria"),
    ],
    "Energy": [
        ("XOM", "Exxon Mobil"), ("CVX", "Chevron"), ("COP", "ConocoPhillips"), ("SLB", "SLB"),
        ("EOG", "EOG Resources"), ("PSX", "Phillips 66"), ("MPC", "Marathon Petroleum"),
    ],
    "Utilities": [
        ("NEE", "NextEra Energy"), ("SO", "Southern Company"), ("DUK", "Duke Energy"),
        ("AEP", "American Electric Power"), ("D", "Dominion Energy"), ("EXC", "Exelon"),
    ],
    "Real Estate": [
        ("PLD", "Prologis"), ("AMT", "American Tower"), ("EQIX", "Equinix"),
        ("O", "Realty Income"), ("SPG", "Simon Property Group"),
    ],
    "Materials": [
        ("LIN", "Linde"), ("SHW", "Sherwin-Williams"), ("APD", "Air Products"),
        ("FCX", "Freeport-McMoRan"), ("NEM", "Newmont"),
    ],
}

BENCHMARK_SECTOR = "Benchmark"

# (ticker, name, sector, is_benchmark)
UNIVERSE: list[tuple[str, str, str, bool]] = (
    [(t, n, s, False) for s, rows in _BY_SECTOR.items() for t, n in rows]
    + [(BENCHMARK, "SPDR S&P 500 ETF Trust", BENCHMARK_SECTOR, True)]
)


def stock_tickers(universe=UNIVERSE) -> list[str]:
    return [t for t, _, _, is_bench in universe if not is_bench]


def all_tickers(universe=UNIVERSE) -> list[str]:
    return [t for t, _, _, _ in universe]


def small_universe(per_sector: int = 2) -> list[tuple[str, str, str, bool]]:
    """A few names per sector plus the benchmark. Used by tests and quick local runs."""
    seen: dict[str, int] = {}
    out = []
    for row in UNIVERSE:
        if row[3]:
            continue
        if seen.get(row[2], 0) < per_sector:
            out.append(row)
            seen[row[2]] = seen.get(row[2], 0) + 1
    return out + [r for r in UNIVERSE if r[3]]

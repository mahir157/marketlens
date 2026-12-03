"""Plain-English explanations for every metric the dashboard shows."""

GLOSSARY: dict[str, str] = {
    "return": "How much the price changed over the period, including dividends. +10% means $100 became $110.",
    "volatility": "How bumpy the ride is. It's the typical size of the yearly up-and-down swings: "
                  "20% is calm for a stock, 40%+ is a rollercoaster.",
    "beta": "How much a stock moves compared with the overall market (SPY). 1.0 moves with the market, "
            "1.5 tends to swing 50% more, 0.5 swings half as much.",
    "alpha": "Return beyond what the stock's market exposure alone would explain, per year. "
             "Positive means it beat what its risk level predicted.",
    "correlation": "How closely the stock follows the market, from -1 to 1. Near 1 means it moves in lockstep.",
    "sharpe": "Return earned per unit of risk (after a 4% 'risk-free' rate). Above 1 is good, "
              "below 0.5 means the ride wasn't well paid.",
    "sortino": "Like Sharpe, but only counts the bad (downside) swings as risk.",
    "max_drawdown": "The worst peak-to-bottom fall in the period. -30% means that at its worst moment, "
                    "an investor was down 30% from the previous high.",
    "var": "Value at Risk (95%): on a bad day (the worst 1 in 20), expect to lose at least this much.",
    "cvar": "Expected Shortfall: the average loss on those worst 1-in-20 days. Always worse than VaR.",
    "cagr": "Compound annual growth rate: the steady yearly return that would give the same end result.",
    "rsi": "Relative Strength Index, 0-100, a measure of recent momentum. Above 70 is often called "
           "'overbought' (rose fast), below 30 'oversold' (fell fast). It's a hint, not a prediction.",
    "macd": "Compares a fast and a slow moving average of price. When the MACD line crosses above its "
            "signal line, short-term momentum is turning up; below, turning down.",
    "bollinger": "A band around the 20-day average that's 2 standard deviations wide. Price near the top band "
                 "is stretched high compared with recent behaviour; near the bottom, stretched low.",
    "sma": "Simple moving average: the average closing price over the last N days. It smooths out noise. "
           "Price above the 200-day average is the common definition of a long-term uptrend.",
    "pct_from_high": "How far today's price sits below its highest close of the last year (0% = at the high).",
    "dollar_volume": "Average dollars traded per day (price x shares) over 20 days. Higher means easier to buy or sell.",
    "breadth": "How many stocks are participating in a move. If the index rises but only a few stocks do, "
               "the rally is narrow; when most stocks are up, it's broad.",
    "above_sma": "Share of stocks trading above their 50-day (short-term trend) or 200-day (long-term trend) average.",
    "new_highs": "Stocks closing at a 52-week high vs a 52-week low. More highs than lows signals a healthy market.",
    "drawdown": "How far below its previous peak the price is on each day. It shows how deep and how long the dips were.",
    "monthly": "Each cell is the stock's return for that calendar month. Blue = up, red = down.",
    "sector": "Average return of the stocks in each sector (every stock counts equally).",
    "treemap": "Each tile is a stock, sized by how much money trades in it each day and coloured by its return.",
}


def tip(key: str) -> str:
    return GLOSSARY[key]

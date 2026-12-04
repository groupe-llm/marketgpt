"""Usage : uv run python -m marketgpt_eval"""

from datetime import date

from marketgpt_llm import decide

from .backtest import format_report, run_backtest, trading_dates

if __name__ == "__main__":
    horizon = 5
    dates = trading_dates(date(2025, 6, 2), date(2025, 11, 28), every=horizon)
    print(format_report(run_backtest(decide, dates, horizon_days=horizon)))

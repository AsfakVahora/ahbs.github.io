import datetime as dt


def financial_year_range(today: dt.date, start_month: int = 4):
    """(start, end) of the financial year that contains `today`. India: 1 April - 31 March."""
    y = today.year if today.month >= start_month else today.year - 1
    start = dt.date(y, start_month, 1)
    end = dt.date(y + 1, start_month, 1) - dt.timedelta(days=1)
    return start, end

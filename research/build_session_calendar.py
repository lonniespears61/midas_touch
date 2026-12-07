"""Regenerate the XNYS session exceptions using the installed research environment."""
import json
from datetime import date, timedelta
from pathlib import Path
import exchange_calendars as xc

def main():
    start, end = date(2000, 1, 1), date(2028, 12, 31)
    schedule = xc.get_calendar("XNYS", start=start.isoformat(), end=end.isoformat()).schedule
    hours = {k.date():(v["open"].tz_convert("America/New_York").strftime("%H:%M"),
                       v["close"].tz_convert("America/New_York").strftime("%H:%M"))
             for k,v in schedule.iterrows()}
    closed, special = [], {}
    day = start
    while day <= end:
        if day not in hours and day.weekday() < 5:
            closed.append(str(day))
        elif day in hours and (hours[day] != ("09:30","16:00") or day.weekday() >= 5):
            special[str(day)] = hours[day]
        day += timedelta(days=1)
    packet = dict(calendar="XNYS", generator=xc.__version__, start=str(start), end=str(end),
                  closed=closed, special=special)
    path = Path(__file__).resolve().parents[1]/"midas_core/xnys_sessions.json"
    path.write_text(json.dumps(packet, indent=2)+"\n",encoding="utf-8")

if __name__ == "__main__":
    main()

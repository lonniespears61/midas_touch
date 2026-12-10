"""NYSE schedule adapter. Requires exchange_calendars; no network or broker calls."""
from datetime import date

class ExchangeCalendar:
    def __init__(self):
        import exchange_calendars
        self.calendar = exchange_calendars.get_calendar("XNYS")

    def is_session(self, session):
        try:
            if date.fromisoformat(session).isoformat() != session:
                return False
            return bool(self.calendar.is_session(session))
        except (ValueError, TypeError):
            return False

    def session_close(self, session):
        if not self.is_session(session):
            raise ValueError("Unknown exchange session")
        return self.calendar.session_close(session).to_pydatetime()

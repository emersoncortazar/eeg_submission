"""Every tunable number, in one place."""
import os

FILL_LIMIT = 0.90            # a chip counts as full at 90% of its memory
SERVING_OVERHEAD = 1.2       # extra memory the serving software needs
BUFFER_PERCENT = 2.0         # kept back from free to sell
HOLD_HOURS = 48
CONFLICT_WINDOW_DAYS = 90
SECONDS_BETWEEN_REQUESTS = 30   # one request per active user every 30 seconds
PEAK_HEADROOM = 1.3
EFF_MEM = 0.6                # assumption, corrected by the T4 test
EFF_COMPUTE = 0.4            # assumption, corrected by the T4 test
HOURS_PER_MONTH = 720
RANGE_Z = 1.28               # the middle 80%

DATABASE_PATH = os.environ.get("DATABASE_PATH", "vitals.db")
DESK_PASSCODE = os.environ.get("DESK_PASSCODE", "")
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

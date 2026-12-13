"""Every tunable number, in one place."""
import os
from pathlib import Path

# Read .env from the repo root, if there is one. Values already set in the environment win.
_env = Path(__file__).resolve().parent.parent / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8").splitlines():
        _key, _sep, _value = _line.partition("=")
        if _sep and _key.strip() and not _key.lstrip().startswith("#"):
            os.environ.setdefault(_key.strip(), _value.strip())

FILL_LIMIT = 0.90            # a chip counts as full at 90% of its memory
SERVING_OVERHEAD = 1.2       # extra memory the serving software needs
MACHINE_USABLE_MEMORY = 0.70  # assumption: share of a machine's memory a model can use
# How often one person in a conversation sends a request: the gap before their next message plus the reply itself.
# Both are medians measured on ChatGPT conversations in the ShareChat study (https://arxiv.org/abs/2512.17843, section 4.3):
# 93.4 seconds between a reply and the next message, 6.9 seconds for a reply.
THINK_SECONDS = 93
REPLY_SECONDS = 7
SECONDS_BETWEEN_REQUESTS = THINK_SECONDS + REPLY_SECONDS
# Room to spare: GPUs are sized to run at this share of what they can carry, so a burst does not tip them over.
# 0.85 is the load the Vidur paper calls "reflective of real production scenarios" (https://arxiv.org/abs/2405.05465, section 7.2).
CAPACITY_USED = 0.85
EFF_MEM = 0.6                # assumption, corrected by measurements
EFF_COMPUTE = 0.4            # assumption, corrected by measurements
HOURS_PER_MONTH = 720
RANGE_Z = 1.28               # the middle 80%

PERIOD_MINUTES = int(os.environ.get("PERIOD_MINUTES", "10"))     # 10080 (a week) for a cloud
HOLD_MINUTES = int(os.environ.get("HOLD_MINUTES", "5"))          # 2880 (48 hours) for a cloud
BUFFER_PERCENT = float(os.environ.get("BUFFER_PERCENT", "0"))    # 2 for a cloud. Never applied to agent machines
BUFFER_EXTRA = int(os.environ.get("BUFFER_EXTRA", "0"))          # GPUs kept back on top of the percentage
HEARTBEAT_TIMEOUT_S = 20     # a machine with no heartbeat for this long is down
ANSWER_MAX_S = 120           # how long a machine is kept for one sent question before it is given up on
BUSY_PCT = 90               # a processor this full gets no new question
SEND_MAX_TRIES = 3           # how many machines a sent job is tried on before it is given up
SEND_MAX_COPIES = 20         # the most jobs one send may create
TARGET_RELAXED_MS = 100.0    # limits for "how fast must it be", in milliseconds for each token
TARGET_NORMAL_MS = 40.0
TARGET_FAST_MS = 20.0
TRAIN_MAX_S = 300             # the longest the built-in training task may run
TRAIN_GRACE_S = 15            # time allowed for a machine to pick a task up and report back
EXPIRY_SWEEP_S = int(os.environ.get("EXPIRY_SWEEP_S", "60"))   # how often expired holds are released; 0 turns the timer off
USUAL_SHAPE = int(os.environ.get("USUAL_SHAPE", "8"))   # GPUs a usual big request needs on one machine; free GPUs left over are "fragmented"
# Share of each chip that partners together may hold, in percent; sellers get the rest. Empty: no split (one shared pool).
PARTNER_POOL_PERCENT = float(os.environ["PARTNER_POOL_PERCENT"]) if os.environ.get("PARTNER_POOL_PERCENT") else None
DUPLICATE_WINDOW_S = 30   # the same deal from the same person again within this many seconds is a double click
TRY_TIMEOUT_S = int(os.environ.get("TRY_TIMEOUT_S", "90"))      # how long "Try it" waits for the machine's answer
CONFLICT_WINDOW_DAYS = 90
CHANCE_REQUESTED = 0.5
CHANCE_APPROVED = 0.7

DATABASE_PATH = os.environ.get("DATABASE_PATH", "vitals.db")
DESK_PASSCODE = os.environ.get("DESK_PASSCODE", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")     # an Anthropic key. Claude reads what is typed into the recommendation chat; empty turns that off
LLM_MODEL = os.environ.get("LLM_MODEL", "") or "claude-opus-5-5"
STRING_API_KEY = os.environ.get("STRING_API_KEY", "")   # reads public pages for the GPU specs; works without one, a few times a day
PRICES_EVERY_S = 60          # the sources are read at most this often
OPEN_VIEW = os.environ.get("OPEN_VIEW", "") == "1"   # anyone may look at the Board, Plan and jobs; acting still needs the passcode
OPEN_RENT = os.environ.get("OPEN_RENT", "") == "1"   # anyone may rent a computer for a few minutes without the passcode
RENT_MINUTES = int(os.environ.get("RENT_MINUTES", "10"))
RENT_IDLE_S = 180            # a rented computer with nothing running for this long goes back
RENT_TRAIN_MAX_S = 60
JOIN_CODE = os.environ.get("JOIN_CODE", "")      # a machine must present this to join; empty means anyone may
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

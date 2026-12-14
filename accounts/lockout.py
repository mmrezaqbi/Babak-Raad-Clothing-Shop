"""The arithmetic of the login limits (no Django here, so it can be tested on its own)."""
from datetime import timedelta

FREE_ATTEMPTS = 5                               # wrong passwords before the first wait
FIRST_DELAY = timedelta(minutes=1)              # doubles with every further failure ...
MAX_DELAY = timedelta(hours=1)                  # ... up to this

# Hard caps: one address trying many accounts, and many addresses trying one account.
IP_LIMIT, IP_WINDOW = 50, timedelta(minutes=15)
ACCOUNT_LIMIT, ACCOUNT_WINDOW = 50, timedelta(hours=1)

ZERO = timedelta(0)


def delay_after(failures):
    if failures < FREE_ATTEMPTS:
        return ZERO
    return min(FIRST_DELAY * 2 ** min(failures - FREE_ATTEMPTS, 10), MAX_DELAY)


def pair_wait(failures, last_failure, now):
    """Wait for one (account, address) pair: `failures` since its last successful login."""
    if last_failure is None:
        return ZERO
    return max(ZERO, last_failure + delay_after(failures) - now)


def window_wait(newest_first, limit, window, now):
    """Wait when `limit` failures fall inside `window`; `newest_first` are failure times, newest first."""
    if len(newest_first) < limit:
        return ZERO
    return max(ZERO, newest_first[limit - 1] + window - now)

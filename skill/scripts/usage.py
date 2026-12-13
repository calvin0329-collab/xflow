"""Legacy Markdown ledger and offline first-pass statistics."""
import os
import re
from collections import defaultdict
from datetime import date, datetime

HEADER = ("# Usage Log\n\n"
          "| Time | Task | Role | Requested | Actual model | Actual effort | Tokens | Secs | Status | Result file |\n"
          "|---|---|---|---|---|---|---|---|---|---|\n")


def record(path, *values):
    cells = [re.sub(r"[\r\n|]", " ", str(v)) for v in values]
    row = "| " + " | ".join([datetime.now().strftime("%Y-%m-%d %H:%M"), *cells]) + " |\n"
    # Hold the lock until close, including the initial header and final flush.
    with path.open("a+b", buffering=0) as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        if f.seek(0, os.SEEK_END):
            f.seek(-1, os.SEEK_END)
            prefix = "" if f.read() == b"\n" else "\n"
        else:
            prefix = HEADER
        f.write((prefix + row).encode("utf-8"))


def firstpass(usage, since):
    if since and date.fromisoformat(since).isoformat() != since:
        raise ValueError("Use YYYY-MM-DD for --since")
    seats = defaultdict(list)
    owners = {}
    fixed = set()
    for line in usage.read_text("utf-8-sig").splitlines():
        if not re.match(r"^\|\s*\d{4}-\d\d-\d\d", line):
            continue
        c = [s.strip() for s in line.strip("|").split("|")]
        if len(c) < 9 or (since and c[0][:10] < since):
            continue
        task, seat, status = c[1].lower(), c[2].lower(), c[8].lower()
        tokens = int(re.sub(r"\D", "", c[6]) or 0)
        seats[seat].append((status, tokens))
        base = re.split(r"-(?:fix\d+|rereview|review|challenge)(?=$|[-_])", task, 1)[0]
        if re.search(r"-fix\d+(?:$|[-_])", task):
            fixed.add(base)
        if (task == base and not seat.endswith(("reviewer", "astra"))
                and "usage_limit" not in status and "auth" not in status):
            owners.setdefault(base, seat)
    print("Seat\tCalls\tTasks\tFirstPass\tAvgTokens\tQuotaHits\tFailures")
    for seat, calls in sorted(seats.items()):
        tasks = {key for key, owner in owners.items() if owner == seat}
        passed = len(tasks - fixed)
        rate = f"{passed}/{len(tasks)} ({passed/len(tasks):.0%})" if tasks else "-"
        ok = [t for status, t in calls if status.startswith("ok")]
        quota = sum("usage_limit" in status for status, _ in calls)
        avg = round(sum(ok) / len(ok)) if ok else 0
        print(seat, len(calls), len(tasks), rate, avg, quota, len(calls)-len(ok)-quota, sep="\t")

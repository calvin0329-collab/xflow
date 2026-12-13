"""Stand-in for a single vendor process. All communication stays in the fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


vendor, *args = sys.argv[1:]
mode = os.environ["FAKE_MODE"]
capture = Path(os.environ["FAKE_CAPTURE"])
data = {"cwd": str(Path.cwd()), "args": args}
if vendor != "agy":
    data["prompt"] = sys.stdin.read()
elif "--add-dir" in args:
    extra = Path(args[args.index("--add-dir") + 1])
    data["shared"] = [p.name for p in extra.iterdir()]
    if (extra / "prompt.md").exists():
        data["prompt"] = (extra / "prompt.md").read_text(encoding="utf-8")
capture.write_text(json.dumps(data), encoding="utf-8")

if mode == "late":
    child = (
        "from pathlib import Path; import time, sys; "
        "Path(sys.argv[1]).touch(); time.sleep(1.5); Path('late.txt').touch()"
    )
    subprocess.Popen([sys.executable, "-c", child, capture.with_suffix(".ready")])
    for _ in range(100):
        if capture.with_suffix(".ready").exists():
            break
        time.sleep(0.02)
elif mode == "quoted":
    print("example from prompt:\nERROR: usage limit reached", file=sys.stderr)
elif mode == "hang":
    child = (
        "from pathlib import Path; import sys, time; "
        "p = Path(sys.argv[1]); p.with_suffix('.ready').touch(); "
        "time.sleep(2.5); p.with_suffix('.escaped').touch()"
    )
    subprocess.Popen([sys.executable, "-c", child, capture])
    time.sleep(30)
elif mode == "write":
    Path("existing.txt").write_text("modified", encoding="utf-8")
elif mode == "stage":
    subprocess.run(["git", "add", "--", "existing.txt"], check=True)
elif mode == "wrong_effort":
    print(json.dumps({"status": "SUCCESS", "response": "done", "effort": "low"}))
    sys.exit(0)
elif mode == "error":
    print("invalid request", file=sys.stderr)
    sys.exit(23)
elif mode == "quota":
    print("ERROR: usage limit reached", file=sys.stderr)
    sys.exit(1)
elif mode == "login":
    print(json.dumps({"is_error": True, "result": "not logged in"}))
    sys.exit(1)

if vendor == "codex":
    model = "other" if mode == "model" else args[args.index("-m") + 1]
    effort = next(a.split("=")[1] for a in args if a.startswith("model_reasoning_effort="))
    if mode == "effort":
        effort = "low"
    print(f"model: {model}\nreasoning effort: {effort}\ntokens used\n1,234", file=sys.stderr)
    Path(args[args.index("-o") + 1]).write_text("done ✓", encoding="utf-8")
elif vendor == "claude":
    print(json.dumps({
        "result": "done", "is_error": False,
        "modelUsage": {args[args.index("--model") + 1]: {}},
        "usage": {"input_tokens": 1, "cache_read_input_tokens": 2,
                  "cache_creation_input_tokens": 3, "output_tokens": 4},
    }))
else:
    print(json.dumps({"status": "SUCCESS", "response": "done", "usage": {"total_tokens": 42},
                      "denied_actions": [{"action": "read"}] if mode == "deny" else []}))

"""Read-only checkpoint advice. No writes, task execution or permissions."""
import argparse
import json

CORE = ("sharpen", "equip", "guard", "schedule")
STAGES = CORE + ("clone", "org", "chief")
CHANNELS = ("feishu", "wecom")


def advise(request, passed=(), teams=0, confirmed=False, paused=False, return_to=None):
    """Use only verified, applicable evidence for this role and project."""
    if request not in ("new", "resume", "boss", "delegate") + STAGES + CHANNELS:
        raise ValueError("unknown request")
    done = set(passed)
    if done.difference(STAGES) or teams < 0 or return_to not in (None,) + STAGES:
        raise ValueError("invalid checkpoint")
    def result(action, skill=None):
        return {"action": action, "skill": skill}
    if paused:
        return result("paused")
    if request == "delegate":
        return result("inspect", "collaborate")
    if request == "new":
        return result("open", "sharpen")
    if request in CHANNELS:
        return result("open", request)
    if request == "resume" and return_to:
        request = return_to
    if request in ("boss", "chief", "org"):
        if request == "boss" and (teams < 2 or "org" not in done):
            return result("status", "boss")
        if teams < 2 or (request != "org" and "org" not in done):
            return result("blocked", "org")
        return result("open", "org" if request == "org" else "chief")
    if request == "resume":
        target = next((k for k in CORE if k not in done), None)
        if not target:
            return result("complete")
        if any(k in done for k in CORE[CORE.index(target)+1:]):
            return result("blocked", target)
        return result("open" if confirmed or target == CORE[0] else "confirm", target)
    # Expansion requires evidence for the original role, not a recurring schedule.
    required = CORE[:3] if request == "clone" else CORE[:CORE.index(request)]
    for k in required:
        if k not in done:
            return result("blocked", k)
    return result("open", request)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", choices=("new", "resume", "boss", "delegate") + STAGES + CHANNELS)
    parser.add_argument("--passed", nargs="*", choices=STAGES, default=[])
    parser.add_argument("--teams", type=int, default=0, help="verified eligible departments")
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--paused", action="store_true")
    parser.add_argument("--return-to", choices=STAGES)
    print(json.dumps(advise(**vars(parser.parse_args()))))

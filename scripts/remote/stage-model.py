"""Stage model changes for existing agents into a copy of openclaw.json and validate it.

stage-model.py [--test] [--thinking AGENT=LEVEL]... AGENT=PRIMARY[,FALLBACK...]...

  main=a/x        new primary, fallbacks kept
  main=,b/y,c/z   primary kept, new fallbacks
  main=a/x,b/y    both

--test sends one short, billed prompt to each newly used model through the running gateway.
Models the installed OpenClaw doesn't know yet can be added from an attachment
(--attach models.json=FILE), {"<provider>": [{"id": "...", "name": "...", ...}]}, whose entries go
into models.providers.<provider>.models. The live config is never touched.
Exits 1 if the staged config is invalid, 3 if it is valid but a model test failed.
"""

import argparse
import copy
import json
import os
import re
import subprocess
import sys

from staging import fail, load_live, redact_text, require_mem, stage

MODEL_REF = re.compile(r"[a-z0-9][a-z0-9_-]*/[A-Za-z0-9][\w./:-]*(@[\w.:-]+)?")
LEVELS = ("off", "minimal", "low", "medium", "high", "xhigh", "adaptive", "max")
TEST_TIMEOUT = 100


def split_assignment(arg: str) -> tuple[str, str]:
    agent, sep, value = arg.partition("=")
    if not sep or not agent or not value:
        fail(f"{arg!r} must look like AGENT=VALUE")
    return agent, value


def model_of(entry: dict) -> dict:
    model = entry.get("model") or {}
    return {"primary": model} if isinstance(model, str) else dict(model)


def set_model(entries: dict, arg: str) -> list[str]:
    """Apply one AGENT=PRIMARY[,FALLBACK...] argument; return the refs it names."""
    agent, value = split_assignment(arg)
    if agent not in entries:
        fail(f"unknown agent {agent!r}")
    primary, *fallbacks = value.split(",")
    refs = [r for r in (primary, *fallbacks) if r]
    for ref in refs:
        if not MODEL_REF.fullmatch(ref):
            fail(f"{ref!r} is not a provider/model reference")
    if "" in fallbacks or not refs:
        fail(f"{arg!r} has an empty model name")
    model = model_of(entries[agent])
    if primary:
        model["primary"] = primary
    if fallbacks:
        model["fallbacks"] = fallbacks
    if "primary" not in model:
        fail(f"{agent} has no primary model of its own; name one")
    entries[agent]["model"] = model
    return refs


def set_thinking(entries: dict, arg: str) -> None:
    agent, level = split_assignment(arg)
    if agent not in entries:
        fail(f"unknown agent {agent!r}")
    if level not in LEVELS:
        fail(f"thinking level must be one of {', '.join(LEVELS)}")
    entries[agent]["thinkingDefault"] = level


def add_models(config: dict, extra: dict) -> list[str]:
    providers = config.setdefault("models", {}).setdefault("providers", {})
    added = []
    for provider, models in extra.items():
        if provider not in providers:
            fail(f"provider {provider!r} is not configured")
        listed = providers[provider].setdefault("models", [])
        for model in models:
            if not isinstance(model, dict) or not model.get("id"):
                fail(f"every models.json entry for {provider!r} needs an id")
            if any(m.get("id") == model["id"] for m in listed):
                fail(f"{provider}/{model['id']} is already listed")
            listed.append(model)
            added.append(f"{provider}/{model['id']}")
    return added


def describe(entry: dict) -> str:
    model = model_of(entry)
    text = f"{model.get('primary', '(default)')} -> {', '.join(model.get('fallbacks', [])) or '-'}"
    level = entry.get("thinkingDefault")
    return f"{text} | thinking {level}" if level else text


def test_model(ref: str) -> bool:
    # A gateway infer call sends an @profile suffix to the provider as part of the model name.
    name = ref.split("@")[0]
    cmd = ["openclaw", "infer", "model", "run", "--gateway", "--model", name]
    cmd += ["--prompt", "Reply with the single word OK.", "--json"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=TEST_TIMEOUT)
    except subprocess.TimeoutExpired:
        print(f"  {name}: FAILED (no answer in {TEST_TIMEOUT} s)")
        return False
    try:
        result = json.loads(r.stdout[r.stdout.index("{") :])
    except ValueError:
        result = {}
    if r.returncode == 0 and result.get("ok"):
        print(f"  {name}: ok")
        return True
    error = result.get("error")
    message = error.get("message") if isinstance(error, dict) else error
    detail = redact_text(str(message or r.stderr.strip() or "no error text"))
    print(f"  {name}: FAILED ({' '.join(detail.split())[:300]})")
    return False


def main() -> None:
    parser = argparse.ArgumentParser(prog="stage-model.py")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--thinking", action="append", default=[])
    parser.add_argument("changes", nargs="*")
    args = parser.parse_args()

    live, base_sha = load_live()
    staged = copy.deepcopy(live)
    entries = staged.get("agents", {}).get("entries", {})

    refs = [ref for change in args.changes for ref in set_model(entries, change)]
    for change in args.thinking:
        set_thinking(entries, change)
    extra_path = os.path.join(os.environ["OC_TMP"], "models.json")
    added = []
    if os.path.isfile(extra_path):
        with open(extra_path) as f:
            added = add_models(staged, json.load(f))
    if staged == live:
        fail("nothing to change")

    print("== changes")
    for agent, entry in entries.items():
        before, after = describe(live["agents"]["entries"][agent]), describe(entry)
        if before != after:
            print(f"  {agent}:\n    was {before}\n    now {after}")
    for ref in added:
        print(f"  models.providers: add {ref}")

    require_mem()
    if not stage(staged, base_sha, "models"):
        sys.exit(1)
    if args.test:
        print("== model tests (one short billed call each)")
        names = dict.fromkeys(ref.split("@")[0] for ref in refs + added)
        if not all([test_model(name) for name in names]):
            sys.exit(3)


if __name__ == "__main__":
    main()

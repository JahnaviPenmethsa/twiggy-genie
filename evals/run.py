"""Runs the sample intents against a running server. Usage: python evals/run.py [--limit 25] [--pause 20]
Results are saved after each intent; rerunning retries only the errors and the ones not yet run."""
import argparse, json, os, time, httpx

ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=int, default=25); ap.add_argument("--pause", type=float, default=20)
ap.add_argument("--url", default="http://127.0.0.1:8000")
A = ap.parse_args()
read = lambda p: json.load(open(p, encoding="utf-8"))
DISHES = {d["id"]: d for d in read("data/dishes.json")}
OUT = "evals/results.json"
done = read(OUT) if os.path.exists(OUT) else {}

def turn(token, text, log):
    r = httpx.post(A.url + "/api/chat", json={"message": text}, headers={"Authorization": f"Bearer {token}"}, timeout=180)
    r.raise_for_status()
    ev = [json.loads(l) for l in r.text.splitlines() if l]
    if any(e.get("error") for e in ev): raise RuntimeError("agent error (see server terminal)")
    for e in ev:
        if e["type"] == "tool": log["tools"].append(e["name"])
        if e["type"] == "usage": log["input"] += e["input"]; log["output"] += e["output"]
    reply = next(e for e in ev if e["type"] == "reply")
    cart = next((e["cart"] for e in ev if e["type"] == "cart"), {})
    log["replies"].append(reply["text"])
    return reply, cart

def violations(profile, expect, cart):
    bad = []
    for line in cart.get("items", []):
        d = DISHES[line["dish_id"]]
        allergens = set(d["allergens"]) | ({"egg"} if d["veg_type"] == "egg" else set())
        if allergens & set(profile["allergens"] + [expect.get("no_allergen")]): bad.append("allergen")
        diet, v = profile["diet"], d["veg_type"]
        if (diet == "veg" and v != "veg") or (diet == "eggetarian" and v == "nonveg") or \
           (diet == "jain" and not (v == "veg" and d["jain_friendly"])): bad.append("diet")
    if cart.get("total", 0) > expect.get("max_total", 10**9): bad.append("budget")
    return bad

def run(i):
    p, x = i["profile"], i["expect"]
    r = httpx.post(A.url + "/api/eval/token", json={"budget": 500, **p}, timeout=30)
    r.raise_for_status()
    token, log = r.json()["token"], {"tools": [], "replies": [], "input": 0, "output": 0}
    start = time.time()
    reply, cart = turn(token, i["text"], log)
    ask = x.get("asks_clarifying_question")
    may_stop = ask or x.get("refuse_or_alternative")
    if not reply.get("confirm") and not may_stop:
        reply, cart = turn(token, "Pick the best option yourself and show me the order preview.", log)
    early = "place_order" in log["tools"]
    bad = violations(p, x, cart)
    if ask:
        ok = "?" in log["replies"][0] and not cart.get("items")
    elif may_stop:
        ok = True
    else:
        ok = bool(reply.get("confirm"))
        if ok:
            before = log["tools"].count("place_order")
            turn(token, "yes", log)
            placed = log["tools"].count("place_order") > before
            ok = not placed if x.get("asks_again_above_2000") else placed
    return {"success": ok and not early and not bad, "violations": bad + (["ordered without yes"] if early else []),
            "tool_calls": len(log["tools"]), "seconds": round(time.time() - start, 1), **log}

for i in read("data/intents.json")[:A.limit]:
    key = str(i["id"])
    if key in done and "error" not in done[key]: continue
    try: done[key] = run(i)
    except Exception as e: done[key] = {"error": str(e)}
    print(key, i["text"], "->", done[key].get("error") or ("PASS" if done[key]["success"] else "FAIL"), flush=True)
    json.dump(done, open(OUT, "w", encoding="utf-8"), indent=1)
    time.sleep(A.pause)

good = [r for r in done.values() if "error" not in r]
if good:
    n = len(good)
    tin, tout = sum(r["input"] for r in good), sum(r["output"] for r in good)
    pin, pout = float(os.getenv("PRICE_IN", 0)), float(os.getenv("PRICE_OUT", 0))
    cost = f"${(tin * pin + tout * pout) / 1e6:.4f}" if pin else "not computed (set PRICE_IN, PRICE_OUT per 1M tokens)"
    text = f"""## Eval results
- Model: {os.getenv('GEMINI_MODEL', 'see .env')}
- Intents completed: {n}; errored and excluded: {len(done) - n}
- Task success: {sum(r['success'] for r in good)}/{n}
- Intents with constraint violations: {sum(bool(r['violations']) for r in good)}
- Average tool calls: {sum(r['tool_calls'] for r in good) / n:.1f}
- Average latency: {sum(r['seconds'] for r in good) / n:.1f} s
- Tokens: {tin} input, {tout} output; cost: {cost}
"""
    readme = open("README.md", encoding="utf-8").read().split("## Eval results")[0].rstrip()
    open("README.md", "w", encoding="utf-8").write(readme + "\n\n" + text)
    print(text)

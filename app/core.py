"""Commerce rules. Every guardrail lives here, so any client gets the same checks."""
import json, math, os, secrets, sqlite3, time, hashlib
from datetime import datetime, timedelta, timezone

load = lambda n: json.load(open(f"data/{n}.json"))
RESTAURANTS = {r["id"]: r for r in load("restaurants")}
DISHES = {d["id"]: d for d in load("dishes")}
DIETS = {"veg", "jain", "eggetarian", "nonveg"}
HIGH_VALUE, TTL = 2000, 600
IST = timezone(timedelta(hours=5, minutes=30))

def db(sql, *args):
    con = sqlite3.connect(os.getenv("DB_PATH", "twiggy.db"))
    with con:
        cur = con.execute(sql, args)
        out = cur.fetchall(), cur.rowcount
    con.close()
    return out

db("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, pw TEXT, token TEXT, profile TEXT)")
db("CREATE TABLE IF NOT EXISTS carts(uid INTEGER PRIMARY KEY, items TEXT)")
db("CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, uid INTEGER, cart TEXT, expires REAL, used INTEGER DEFAULT 0)")
db("CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, uid INTEGER, items TEXT, total INTEGER, eta INTEGER, created REAL, cancelled INTEGER DEFAULT 0)")

sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
pw_hash = lambda p, salt: salt + ":" + hashlib.scrypt(p.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()

def issue_token(uid):
    t = secrets.token_urlsafe(32)
    db("UPDATE users SET token=? WHERE id=?", sha(t), uid)
    return t

def create_user(email, password, profile):
    if profile.get("diet") not in DIETS: raise ValueError(f"diet must be one of {sorted(DIETS)}")
    city = [r for r in RESTAURANTS.values() if r["city"].lower() == str(profile.get("city")).lower()]
    if not city: raise ValueError("unknown city")
    p = {"allergens": [], "budget": 500, "address": "", **profile, "city": city[0]["city"],
         "lat": profile.get("lat") or sum(r["lat"] for r in city) / len(city),
         "lng": profile.get("lng") or sum(r["lng"] for r in city) / len(city)}
    p["allergens"] = [a.lower().replace(" ", "_") for a in p["allergens"]]
    db("INSERT INTO users(email,pw,profile) VALUES(?,?,?)", email, pw_hash(password, secrets.token_hex(8)), json.dumps(p))
    return issue_token(db("SELECT id FROM users WHERE email=?", email)[0][0][0])

def login(email, password):
    rows = db("SELECT id,pw FROM users WHERE email=?", email)[0]
    if not rows or not secrets.compare_digest(pw_hash(password, rows[0][1].split(":")[0]), rows[0][1]):
        raise ValueError("bad credentials")
    return issue_token(rows[0][0])

def auth(token):
    rows = db("SELECT id,profile FROM users WHERE token=?", sha(token))[0]
    if not rows: raise ValueError("invalid token")
    return {"id": rows[0][0], **json.loads(rows[0][1])}

def violation(u, d, extra=()):
    bad = set(d["allergens"]) | ({"egg"} if d["veg_type"] == "egg" else set())
    hit = bad & (set(u["allergens"]) | set(extra))
    if hit: return f"contains allergen: {', '.join(sorted(hit))}"
    ok = {"veg": d["veg_type"] == "veg", "jain": d["veg_type"] == "veg" and d["jain_friendly"],
          "eggetarian": d["veg_type"] != "nonveg", "nonveg": True}[u["diet"]]
    return None if ok else f"breaks {u['diet']} diet"

def is_open(r):
    if not r["is_open"]: return False
    if os.getenv("IGNORE_HOURS"): return True
    a, b = r["open_hours"].split("-")
    now = datetime.now(IST).strftime("%H:%M")
    return a <= now < b if a < b else now >= a or now < b

def eta(u, r, prep):
    x = math.radians(r["lng"] - u["lng"]) * math.cos(math.radians(u["lat"]))
    return round(prep + 6371 * math.hypot(x, math.radians(r["lat"] - u["lat"])) * 3)

def view(u, d):
    r = RESTAURANTS[d["restaurant_id"]]
    return {"dish_id": d["id"], "name": d["name"], "restaurant_id": r["id"], "restaurant": r["name"],
            "price": d["price"], "veg_type": d["veg_type"], "spice_level": d["spice_level"],
            "allergens": d["allergens"], "rating": d["rating"], "eta_minutes": eta(u, r, d["prep_minutes"])}

def search(u, query="", cuisine="", veg_only=False, max_price=None, min_rating=0, max_eta=None,
           min_spice=1, max_spice=5, exclude_allergens=(), restaurant_id="", limit=10):
    out = []
    for d in DISHES.values():
        r = RESTAURANTS[d["restaurant_id"]]
        if (r["city"] != u["city"] or not is_open(r) or violation(u, d, exclude_allergens)
            or (restaurant_id and r["id"] != restaurant_id)
            or (cuisine and cuisine.lower() != r["cuisine"].lower())
            or query.lower() not in f"{d['name']} {r['name']}".lower()
            or (veg_only and d["veg_type"] != "veg")
            or d["price"] > (max_price or u["budget"]) or d["rating"] < min_rating
            or not min_spice <= d["spice_level"] <= max_spice):
            continue
        v = view(u, d)
        if not max_eta or v["eta_minutes"] <= max_eta: out.append(v)
    return sorted(out, key=lambda v: (-v["rating"], v["eta_minutes"]))[:limit]

def items_of(uid):
    rows = db("SELECT items FROM carts WHERE uid=?", uid)[0]
    return json.loads(rows[0][0]) if rows else {}

def cart(u):
    items = items_of(u["id"])
    lines = [{**view(u, DISHES[i]), "qty": q} for i, q in items.items()]
    total = sum(l["price"] * l["qty"] for l in lines)
    return {"items": lines, "total": total, "over_budget": total > u["budget"],
            "eta_minutes": max((l["eta_minutes"] for l in lines), default=0)}

def check(u, dish_id, extra=()):
    d = DISHES.get(dish_id)
    if not d: raise ValueError("unknown dish")
    r = RESTAURANTS[d["restaurant_id"]]
    if r["city"] != u["city"]: raise ValueError("restaurant does not deliver to your city")
    if not is_open(r): raise ValueError("restaurant is closed")
    if why := violation(u, d, extra): raise ValueError(f"blocked: {d['name']} {why}")
    return d

def set_item(u, dish_id, qty, extra=()):
    """qty is the new quantity; 0 removes."""
    items = items_of(u["id"])
    if qty <= 0: items.pop(dish_id, None)
    else:
        d = check(u, dish_id, extra)
        if any(DISHES[i]["restaurant_id"] != d["restaurant_id"] for i in items):
            raise ValueError("cart has another restaurant's items; remove them first")
        items[dish_id] = min(qty, 50)
    db("REPLACE INTO carts VALUES(?,?)", u["id"], json.dumps(items))
    return cart(u)

def preview(u, max_total=None):
    c = cart(u)
    if not c["items"]: raise ValueError("cart is empty")
    for l in c["items"]: check(u, l["dish_id"])
    if max_total and c["total"] > max_total: raise ValueError(f"total {c['total']} exceeds limit {max_total}")
    cid = secrets.token_urlsafe(12)
    db("INSERT INTO confirmations(id,uid,cart,expires) VALUES(?,?,?,?)", cid, u["id"],
       json.dumps(items_of(u["id"]), sort_keys=True), time.time() + TTL)
    return {**c, "confirmation_id": cid, "needs_high_value_confirmation": c["total"] > HIGH_VALUE}

def place(u, confirmation_id, confirm_high_value=False):
    rows = db("SELECT cart FROM confirmations WHERE id=? AND uid=? AND used=0 AND expires>?",
              confirmation_id, u["id"], time.time())[0]
    if not rows: raise ValueError("invalid or expired confirmation id; call preview_order")
    if rows[0][0] != json.dumps(items_of(u["id"]), sort_keys=True):
        raise ValueError("cart changed; call preview_order again")
    c = cart(u)
    for l in c["items"]: check(u, l["dish_id"])
    if c["total"] > HIGH_VALUE and not confirm_high_value:
        raise ValueError(f"total is above {HIGH_VALUE}: ask the user again, then set confirm_high_value")
    if not db("UPDATE confirmations SET used=1 WHERE id=? AND used=0", confirmation_id)[1]:
        raise ValueError("confirmation already used")
    oid = "O" + secrets.token_hex(5)
    db("INSERT INTO orders(id,uid,items,total,eta,created) VALUES(?,?,?,?,?,?)", oid, u["id"],
       json.dumps(c["items"]), c["total"], c["eta_minutes"], time.time())
    db("DELETE FROM carts WHERE uid=?", u["id"])
    return track(u, oid)

def track(u, order_id):
    rows = db("SELECT total,eta,created,cancelled FROM orders WHERE id=? AND uid=?", order_id, u["id"])[0]
    if not rows: raise ValueError("order not found")
    total, mins, created, cancelled = rows[0]
    step = float(os.getenv("STEP_SECONDS", "60"))  # simulator speed
    states = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    status = "CANCELLED" if cancelled else states[min(int((time.time() - created) / step), 4)]
    return {"order_id": order_id, "status": status, "total": total, "eta_minutes": mins}

def cancel(u, order_id):
    if track(u, order_id)["status"] not in ("PLACED", "ACCEPTED"):
        raise ValueError("too late to cancel")
    db("UPDATE orders SET cancelled=1 WHERE id=? AND uid=?", order_id, u["id"])
    return track(u, order_id)

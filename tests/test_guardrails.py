import os, tempfile, pytest
os.environ.update(DB_PATH=tempfile.mktemp(), IGNORE_HOURS="1")
from app import core

def user(diet="nonveg", allergens=()):
    return core.auth(core.create_user(os.urandom(6).hex(), "pw", {"diet": diet, "city": "Bengaluru", "allergens": list(allergens), "budget": 5000}))

def test_allergen_and_diet_blocked():
    u = user("veg", ["peanut"])
    bad = next(d for d in core.DISHES.values() if core.violation(u, d))
    with pytest.raises(ValueError):
        core.set_item(u, bad["id"], 1)
    assert all("peanut" not in d["allergens"] and d["veg_type"] == "veg" for d in core.search(u, limit=999))

def test_confirmation_flow():
    u = user()
    d = core.search(u)[0]
    core.set_item(u, d["dish_id"], 1)
    with pytest.raises(ValueError):
        core.place(u, "made-up")
    old = core.preview(u)["confirmation_id"]
    core.set_item(u, d["dish_id"], 50)
    with pytest.raises(ValueError, match="cart changed"):
        core.place(u, old)
    new = core.preview(u)["confirmation_id"]
    with pytest.raises(ValueError, match="above"):
        core.place(u, new)
    assert core.place(u, new, True)["status"] == "PLACED"
    with pytest.raises(ValueError):
        core.place(u, new, True)

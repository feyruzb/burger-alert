import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["NO_TIME_CONSTRAINT"] = "1"

import pytest
import app as burger


@pytest.fixture()
def client():
    with burger.app.app_context():
        burger.db.drop_all()
        burger.db.create_all()
    with burger.app.test_client() as c:
        yield c


def drive(c, name, seats=None, **extra):
    data = {"name": name, "order": "x", "takeout": "dinein", "mode": "1", "lipoti_d": "0"}
    if seats is not None:
        data["seats"] = str(seats)
    data.update(extra)
    return c.post("/submit", data=data)


def ride(c, name, **extra):
    data = {"name": name, "order": "x", "takeout": "dinein", "mode": "2", "lipoti": "0"}
    data.update(extra)
    return c.post("/submit", data=data)


def seats():
    with burger.app.app_context():
        return burger.get_driver_seats()


def test_seats_stored_and_clamped(client):
    drive(client, "a", 1)
    drive(client, "b", 6)
    drive(client, "c", 99)
    drive(client, "d", 0)
    drive(client, "e", "abc")
    drive(client, "f")
    assert seats() == {"a": 1, "b": 6, "c": 6, "d": 1, "e": 4, "f": 4}


def test_non_driver_seats_ignored(client):
    ride(client, "p", seats="7")
    with burger.app.app_context():
        assert burger.Orders.query.filter_by(name="p").one().seats == burger.DEFAULT_SEATS


def test_distribution_respects_capacity(client):
    drive(client, "small", 1)
    drive(client, "big", 6)
    for i in range(8):
        ride(client, f"p{i}")
    html = client.get("/car_distribution").get_data(as_text=True)
    assert "1/1" in html and "6/6" in html
    assert "DIDN'T GET A CAR" in html  # 8 riders, 7 seats


def test_top_limit_uses_seats(client):
    drive(client, "small", 1)   # 2 dine-in slots
    for i in range(3):
        ride(client, f"p{i}")
    html = client.get("/today_orders").get_data(as_text=True)
    dine, take = html.split("TAKEOUT", 1)
    assert "small" in dine and "p0" in dine
    assert "p1" in take and "p2" in take


def test_edit_seats(client):
    drive(client, "d", 2)
    ride(client, "p")
    h = {"X-Requested-With": "fetch"}
    r = client.post("/orders/edit", data={"name": "d", "order": "y", "seats": "5"}, headers=h)
    assert r.get_json() == {"ok": True} and seats()["d"] == 5
    client.post("/orders/edit", data={"name": "d", "order": "y", "seats": "50"}, headers=h)
    assert seats()["d"] == 6
    client.post("/orders/edit", data={"name": "d", "order": "z"}, headers=h)  # no seats -> unchanged
    assert seats()["d"] == 6
    client.post("/orders/edit", data={"name": "p", "order": "z", "seats": "3"}, headers=h)
    with burger.app.app_context():
        assert burger.Orders.query.filter_by(name="p").one().seats == burger.DEFAULT_SEATS

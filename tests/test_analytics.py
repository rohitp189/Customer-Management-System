from datetime import date, datetime

import pandas as pd
import pytest

from cms import analytics as a
from cms import db

TODAY = date(2026, 6, 15)


def frames(customers, purchases, memberships=None):
    c = pd.DataFrame(customers)
    c["created_at"] = pd.to_datetime(c["created_at"])
    c["dob"] = pd.to_datetime(c.get("dob", pd.Series([None] * len(c))))
    p = pd.DataFrame(purchases, columns=["id", "customer_id", "item", "category", "amount", "discount", "purchased_at"])
    p["purchased_at"] = pd.to_datetime(p["purchased_at"])
    m = pd.DataFrame(memberships or [], columns=["id", "customer_id", "tier", "duration", "started_on", "expires_on",
                                                  "price", "tax", "created_at"])
    for col in ("started_on", "expires_on"):
        m[col] = pd.to_datetime(m[col])
    return c, p, m


def cust(i, created="2026-01-10", **kw):
    return {"id": i, "name": f"C{i}", "email": f"c{i}@x.com", "phone": "1", "gender": "Male", "city": "Pune",
            "country": "India", "created_at": created, "dob": "1990-01-01", **kw}


def test_pct_change_handles_zero_base():
    assert a.pct_change(100, 0) is None
    assert a.pct_change(150, 100) == pytest.approx(50)
    assert a.pct_change(50, 100) == pytest.approx(-50)  # sign is current vs previous


def test_kpis_compare_same_days_last_month():
    c, p, m = frames([cust(1)], [
        (1, 1, "a", "X", 100, 0, "2026-06-10"),   # this month
        (2, 1, "b", "X", 80, 0, "2026-05-10"),    # same days last month
        (3, 1, "c", "X", 500, 0, "2026-05-25"),   # later in last month: not comparable yet
    ])
    k = a.kpis(c, p, m, TODAY)
    assert k["revenue_mtd"] == 100
    assert k["revenue_prev_mtd"] == 80
    assert k["revenue_change_pct"] == pytest.approx(25)
    assert k["repeat_rate"] == 100


def test_kpis_with_no_purchases():
    c, p, m = frames([cust(1)], [])
    k = a.kpis(c, p, m, TODAY)
    assert k["revenue"] == 0 and k["avg_order_value"] == 0 and k["revenue_change_pct"] is None


def test_membership_status():
    c, p, m = frames([cust(1), cust(2), cust(3)], [], [
        (1, 1, "Gold", "1 Year", "2026-01-01", "2026-12-31", 800, 120, None),
        (2, 2, "Basic", "1 Month", "2026-01-01", "2026-01-30", 30, 4.5, None),
    ])
    s = a.membership_status(c, m, TODAY).set_index("customer_id")
    assert s.loc[1, "status"] == "Active" and s.loc[2, "status"] == "Expired" and s.loc[3, "status"] == "None"
    soon = a.expiring_soon(s.reset_index(), c, days=365)
    assert list(soon["customer_id"]) == [1]


def test_rfm_segments_best_and_lapsed_customers():
    customers = [cust(i) for i in range(1, 11)]
    purchases = []
    pid = 0
    for i in range(1, 11):
        # customer 10: recent, frequent, big; customer 1: one small purchase long ago
        for _ in range(i):
            pid += 1
            day = datetime(2026, 6, 10) if i >= 6 else datetime(2025, 7, 1)
            purchases.append((pid, i, "x", "X", 10.0 * i, 0, day))
    c, p, m = frames(customers + [cust(11)], purchases)
    r = a.rfm(c, p, TODAY).set_index("customer_id")
    assert r.loc[10, "segment"] == "Champions"
    assert r.loc[1, "segment"] == "Hibernating"
    assert r.loc[11, "segment"] == "No purchases"
    assert r[["r_score", "f_score", "m_score"]].dropna().isin([1, 2, 3, 4, 5]).all().all()
    summary = a.segment_summary(r.reset_index())
    assert summary["customers"].sum() == 11
    assert summary["revenue_share"].sum() == pytest.approx(100)


def test_cohort_retention_and_unreached_months():
    c, p, m = frames([cust(1, "2026-01-05"), cust(2, "2026-01-20"), cust(3, "2026-03-01")], [
        (1, 1, "a", "X", 10, 0, "2026-01-06"),
        (2, 1, "a", "X", 10, 0, "2026-02-06"),
        (3, 2, "a", "X", 10, 0, "2026-02-01"),
        (4, 3, "a", "X", 10, 0, "2026-03-02"),
    ])
    t = a.cohort_retention(c, p)
    assert t.loc["2026-01", "customers"] == 2
    assert t.loc["2026-01", 0] == 50 and t.loc["2026-01", 1] == 100
    assert t.loc["2026-03", 0] == 100
    assert pd.isna(t.loc["2026-03", 1])  # March cohort hasn't had a month 1 yet


def test_cohort_retention_drops_unfinished_month():
    c, p, m = frames([cust(1, "2026-01-05"), cust(2, "2026-06-02")], [
        (1, 1, "a", "X", 10, 0, "2026-01-06"),
        (2, 1, "a", "X", 10, 0, "2026-06-03"),
        (3, 2, "a", "X", 10, 0, "2026-06-03"),
    ])
    t = a.cohort_retention(c, p, TODAY)
    assert list(t.index) == ["2026-01"]
    assert 5 not in t.columns or pd.isna(t.loc["2026-01", 5])


def test_age_band():
    assert a.age_band(30) == "25-34"
    assert a.age_band(70) == "65+"
    assert a.age_band(float("nan")) == "Unknown"


def test_seeded_dataset_end_to_end(seeded):
    f = db.load_frames(seeded)
    c, p, m = f["customers"], f["purchases"], f["memberships"]
    assert len(c) == 60 and len(p) > 100 and len(m) > 0
    assert (p["amount"] >= 0).all() and (p["discount"] >= 0).all()
    assert (p["purchased_at"].dt.date <= date(2026, 6, 15)).all()
    assert (a.ages(c, date(2026, 6, 15)) >= 18).all()
    k = a.kpis(c, p, m, date(2026, 6, 15))
    assert k["revenue"] == pytest.approx(p["amount"].sum())
    table = a.customer_table(c, p, m, date(2026, 6, 15))
    assert len(table) == 60 and table["total_spent"].sum() == pytest.approx(p["amount"].sum())
    assert a.insights(c, p, m, date(2026, 6, 15))
    assert db.authenticate(seeded, "admin", "Admin@123")[0]["role"] == "admin"

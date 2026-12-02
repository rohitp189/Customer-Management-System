"""Smoke test: every chart builds from the seeded data without errors."""

from datetime import date

from cms import analytics as a
from cms import db
from ui import charts

T = date(2026, 6, 15)


def test_all_charts_build(seeded):
    f = db.load_frames(seeded)
    c, p, m = f["customers"], f["purchases"], f["memberships"]
    rfm = a.rfm(c, p, T)
    seg = a.segment_summary(rfm)
    tiers = a.tier_summary(c, p, m, T)
    demo = a.demographics(c, p, T)
    geo = a.geography(c, p)
    figs = [
        charts.revenue_trend(a.monthly_revenue(p)), charts.signups(a.monthly_signups(c)),
        charts.category_revenue(a.revenue_by_category(p)), charts.category_by_tier(a.category_by_tier(c, p, m, T)),
        charts.tier_donut(tiers), charts.tier_spend(tiers), charts.segment_bars(seg), charts.segment_revenue(seg),
        charts.rfm_scatter(rfm), charts.cohort_heatmap(a.cohort_retention(c, p, T)), charts.demographics(demo),
        charts.spend_by_age(demo), charts.country_treemap(geo), charts.city_bars(geo),
        charts.personal_trend(p[p["customer_id"] == p["customer_id"].iloc[0]]),
        charts.personal_categories(p[p["customer_id"] == p["customer_id"].iloc[0]]),
    ]
    assert all(fig.data for fig in figs)

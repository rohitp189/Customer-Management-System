"""Customer analytics with pandas.

Every function takes plain DataFrames (as returned by ``db.load_frames``) and
a ``today`` date, so the numbers are reproducible and easy to test.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

SEGMENT_ORDER = ["Champions", "Loyal", "New", "Needs attention", "At risk", "Hibernating", "No purchases"]
SEGMENT_ACTIONS = {
    "Champions": "Reward them: early access, referral perks.",
    "Loyal": "Upsell a higher membership tier.",
    "New": "Onboard: second-purchase offer within 30 days.",
    "Needs attention": "Personalised recommendations to lift frequency.",
    "At risk": "Win-back campaign before they lapse.",
    "Hibernating": "Low-cost reactivation email; don't over-spend.",
    "No purchases": "Welcome discount on a first order.",
}
AGE_BANDS = [(18, 24), (25, 34), (35, 44), (45, 54), (55, 64), (65, 120)]


def _ts(today: date) -> pd.Timestamp:
    return pd.Timestamp(today)


def pct_change(current: float, previous: float) -> float | None:
    """Percentage change from ``previous`` to ``current``; None when there is no base to compare with."""
    if not previous:
        return None
    return (current - previous) / previous * 100


def month_bounds(today: date) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    """Start of last month, start of this month, start of next month."""
    this_month = _ts(today).to_period("M").to_timestamp()
    return this_month - pd.DateOffset(months=1), this_month, this_month + pd.DateOffset(months=1)


# --------------------------------------------------------------------------- memberships


def membership_status(customers: pd.DataFrame, memberships: pd.DataFrame, today: date) -> pd.DataFrame:
    """Each customer's latest plan: tier, expiry, days left and status (Active / Expired / None)."""
    base = customers[["id"]].rename(columns={"id": "customer_id"})
    if memberships.empty:
        latest = pd.DataFrame(columns=["customer_id", "tier", "expires_on"])
    else:
        latest = (
            memberships.sort_values(["expires_on", "id"])
            .groupby("customer_id", as_index=False)
            .last()[["customer_id", "tier", "expires_on"]]
        )
    out = base.merge(latest, on="customer_id", how="left")
    out["expires_on"] = pd.to_datetime(out["expires_on"])
    out["days_left"] = (out["expires_on"] - _ts(today)).dt.days
    out["status"] = np.where(out["tier"].isna(), "None", np.where(out["days_left"] >= 0, "Active", "Expired"))
    out["tier"] = out["tier"].fillna("None")
    return out


def expiring_soon(status: pd.DataFrame, customers: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    """Active memberships ending within ``days`` (renewal call list)."""
    soon = status[(status["status"] == "Active") & (status["days_left"] <= days)]
    soon = soon.merge(customers[["id", "name", "email", "phone"]], left_on="customer_id", right_on="id")
    return soon[["customer_id", "name", "email", "phone", "tier", "expires_on", "days_left"]].sort_values("days_left")


def tier_summary(customers: pd.DataFrame, purchases: pd.DataFrame, memberships: pd.DataFrame, today: date) -> pd.DataFrame:
    """Customers, average spend and plan revenue for each current tier."""
    status = membership_status(customers, memberships, today)
    status["tier"] = np.where(status["status"] == "Active", status["tier"], "None")
    spend = purchases.groupby("customer_id")["amount"].sum()
    status["spend"] = status["customer_id"].map(spend).fillna(0)
    plan_revenue = memberships.groupby("tier")["price"].sum() if not memberships.empty else pd.Series(dtype=float)
    out = status.groupby("tier").agg(customers=("customer_id", "count"), avg_spend=("spend", "mean")).reset_index()
    out["plan_revenue"] = out["tier"].map(plan_revenue).fillna(0)
    order = {"Gold": 0, "Premium": 1, "Basic": 2, "None": 3}
    return out.sort_values("tier", key=lambda s: s.map(order)).reset_index(drop=True)


# --------------------------------------------------------------------------- KPIs and trends


def kpis(customers: pd.DataFrame, purchases: pd.DataFrame, memberships: pd.DataFrame, today: date) -> dict:
    """Headline numbers with month-over-month comparisons."""
    last_start, this_start, next_start = month_bounds(today)
    signup = customers["created_at"]
    new_this = int(((signup >= this_start) & (signup < next_start)).sum())
    new_last = int(((signup >= last_start) & (signup < this_start)).sum())

    # Compare month-to-date with the same days of last month, so a partial
    # month is never compared with a full one.
    when = purchases["purchased_at"]
    elapsed = _ts(today) + pd.Timedelta(days=1) - this_start
    rev_this = float(purchases.loc[(when >= this_start) & (when < next_start), "amount"].sum())
    rev_last = float(purchases.loc[(when >= last_start) & (when < min(last_start + elapsed, this_start)), "amount"].sum())

    orders_per_customer = purchases.groupby("customer_id").size()
    status = membership_status(customers, memberships, today)
    gross = purchases["amount"].sum() + purchases["discount"].sum()
    return {
        "customers": len(customers),
        "new_this_month": new_this,
        "new_last_month": new_last,
        "new_change": new_this - new_last,
        "revenue": float(purchases["amount"].sum()),
        "revenue_mtd": rev_this,
        "revenue_prev_mtd": rev_last,
        "revenue_change_pct": pct_change(rev_this, rev_last),
        "orders": len(purchases),
        "avg_order_value": float(purchases["amount"].mean()) if len(purchases) else 0.0,
        "buyers": int(orders_per_customer.size),
        "repeat_rate": float((orders_per_customer >= 2).mean() * 100) if orders_per_customer.size else 0.0,
        "active_members": int((status["status"] == "Active").sum()),
        "member_rate": float((status["status"] == "Active").mean() * 100) if len(status) else 0.0,
        "membership_revenue": float(memberships["price"].sum()) if not memberships.empty else 0.0,
        "discount_rate": float(purchases["discount"].sum() / gross * 100) if gross else 0.0,
    }


def monthly_revenue(purchases: pd.DataFrame) -> pd.DataFrame:
    """Revenue, orders, active buyers and average order value per calendar month."""
    if purchases.empty:
        return pd.DataFrame(columns=["month", "revenue", "orders", "buyers", "aov"])
    df = purchases.assign(month=purchases["purchased_at"].dt.to_period("M").dt.to_timestamp())
    out = df.groupby("month").agg(
        revenue=("amount", "sum"), orders=("id", "count"), buyers=("customer_id", "nunique"), savings=("discount", "sum")
    )
    out["aov"] = out["revenue"] / out["orders"]
    return out.reset_index()


def monthly_signups(customers: pd.DataFrame) -> pd.DataFrame:
    if customers.empty:
        return pd.DataFrame(columns=["month", "new_customers", "total_customers"])
    month = customers["created_at"].dt.to_period("M").dt.to_timestamp()
    out = month.value_counts().sort_index().rename_axis("month").reset_index(name="new_customers")
    out["total_customers"] = out["new_customers"].cumsum()
    return out


def revenue_by_category(purchases: pd.DataFrame) -> pd.DataFrame:
    out = purchases.groupby("category").agg(
        revenue=("amount", "sum"), orders=("id", "count"), savings=("discount", "sum"), buyers=("customer_id", "nunique")
    )
    out["share"] = out["revenue"] / out["revenue"].sum() * 100
    return out.sort_values("revenue", ascending=False).reset_index()


def category_by_tier(customers, purchases, memberships, today: date) -> pd.DataFrame:
    """Revenue per category split by the buyer's current tier (for a stacked bar)."""
    status = membership_status(customers, memberships, today)
    tier = status.set_index("customer_id").apply(lambda r: r["tier"] if r["status"] == "Active" else "None", axis=1)
    df = purchases.assign(tier=purchases["customer_id"].map(tier).fillna("None"))
    return df.groupby(["category", "tier"], as_index=False)["amount"].sum()


# --------------------------------------------------------------------------- customers


def ages(customers: pd.DataFrame, today: date) -> pd.Series:
    dob = pd.to_datetime(customers["dob"])
    t = _ts(today)
    years = t.year - dob.dt.year - ((dob.dt.month > t.month) | ((dob.dt.month == t.month) & (dob.dt.day > t.day)))
    return years


def age_band(age: float) -> str:
    if pd.isna(age):
        return "Unknown"
    for low, high in AGE_BANDS:
        if low <= age <= high:
            return f"{low}-{high}" if high < 120 else f"{low}+"
    return "Under 18"


def demographics(customers: pd.DataFrame, purchases: pd.DataFrame, today: date) -> pd.DataFrame:
    """Customers and average spend per age band and gender."""
    df = customers[["id", "gender"]].copy()
    df["age_band"] = ages(customers, today).map(age_band)
    df["spend"] = df["id"].map(purchases.groupby("customer_id")["amount"].sum()).fillna(0)
    return df.groupby(["age_band", "gender"], as_index=False).agg(customers=("id", "count"), avg_spend=("spend", "mean"))


def geography(customers: pd.DataFrame, purchases: pd.DataFrame) -> pd.DataFrame:
    """Customers and revenue per country and city."""
    spend = purchases.groupby("customer_id")["amount"].sum()
    df = customers.assign(spend=customers["id"].map(spend).fillna(0))
    return (
        df.groupby(["country", "city"], as_index=False)
        .agg(customers=("id", "count"), revenue=("spend", "sum"))
        .sort_values("revenue", ascending=False)
    )


def _score(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """1-5 quintile score by rank (robust to ties and small samples)."""
    pct = values.rank(method="first", ascending=higher_is_better, pct=True)
    return np.ceil(pct * 5).clip(1, 5).astype(int)


def _segment(r: int, fm: float) -> str:
    if r >= 4 and fm >= 4:
        return "Champions"
    if r >= 3 and fm >= 3:
        return "Loyal"
    if r >= 4:
        return "New"
    if r == 3:
        return "Needs attention"
    if fm >= 3:
        return "At risk"
    return "Hibernating"


def rfm(customers: pd.DataFrame, purchases: pd.DataFrame, today: date) -> pd.DataFrame:
    """Recency / frequency / monetary scores and a segment for every customer."""
    t = _ts(today)
    grouped = purchases.groupby("customer_id").agg(
        last_purchase=("purchased_at", "max"), frequency=("id", "count"), monetary=("amount", "sum")
    )
    grouped["recency_days"] = (t - grouped["last_purchase"]).dt.days
    if not grouped.empty:
        grouped["r_score"] = _score(grouped["recency_days"], higher_is_better=False)
        grouped["f_score"] = _score(grouped["frequency"])
        grouped["m_score"] = _score(grouped["monetary"])
        grouped["segment"] = [
            _segment(r, (f + m) / 2) for r, f, m in zip(grouped["r_score"], grouped["f_score"], grouped["m_score"], strict=True)
        ]
    out = customers[["id", "name"]].rename(columns={"id": "customer_id"}).merge(
        grouped.reset_index(), on="customer_id", how="left"
    )
    out["segment"] = out["segment"].fillna("No purchases") if "segment" in out else "No purchases"
    out[["frequency", "monetary"]] = out[["frequency", "monetary"]].fillna(0)
    return out


def segment_summary(rfm_table: pd.DataFrame) -> pd.DataFrame:
    total_revenue = rfm_table["monetary"].sum() or 1
    out = rfm_table.groupby("segment").agg(
        customers=("customer_id", "count"),
        revenue=("monetary", "sum"),
        avg_orders=("frequency", "mean"),
        avg_recency_days=("recency_days", "mean"),
    )
    out["revenue_share"] = out["revenue"] / total_revenue * 100
    out["action"] = out.index.map(SEGMENT_ACTIONS)
    order = {s: i for i, s in enumerate(SEGMENT_ORDER)}
    return out.reset_index().sort_values("segment", key=lambda s: s.map(order)).reset_index(drop=True)


def cohort_retention(
    customers: pd.DataFrame, purchases: pd.DataFrame, today: date | None = None, max_months: int = 12
) -> pd.DataFrame:
    """Share of each signup-month cohort that bought something N months after joining.

    With ``today`` the unfinished current month is left out, so it doesn't
    look like a sudden drop in retention.
    """
    if today is not None:
        this_month = _ts(today).to_period("M").to_timestamp()
        customers = customers[customers["created_at"] < this_month]
        purchases = purchases[purchases["purchased_at"] < this_month]
    if customers.empty or purchases.empty:
        return pd.DataFrame()
    cohort = customers.set_index("id")["created_at"].dt.to_period("M")
    df = purchases[["customer_id", "purchased_at"]].copy()
    df["cohort"] = df["customer_id"].map(cohort)
    df = df.dropna(subset=["cohort"])
    df["offset"] = (df["purchased_at"].dt.to_period("M") - df["cohort"]).apply(lambda d: d.n)
    df = df[(df["offset"] >= 0) & (df["offset"] <= max_months)]
    active = df.groupby(["cohort", "offset"])["customer_id"].nunique().unstack(fill_value=0)
    sizes = cohort.value_counts()
    table = active.div(sizes.reindex(active.index), axis=0) * 100
    # Months a cohort hasn't reached yet are unknown, not zero.
    last = df["purchased_at"].max().to_period("M")
    for cohort_month in table.index:
        reached = (last - cohort_month).n
        table.loc[cohort_month, table.columns > reached] = np.nan
    table.index = table.index.astype(str)
    table.insert(0, "customers", sizes.reindex(active.index.to_numpy()).to_numpy())
    return table.round(1)


def customer_table(customers, purchases, memberships, today: date) -> pd.DataFrame:
    """One row per customer with membership, spend and segment (the admin's customer list)."""
    status = membership_status(customers, memberships, today)
    seg = rfm(customers, purchases, today)[["customer_id", "segment", "frequency", "monetary", "last_purchase"]]
    out = customers[["id", "name", "email", "phone", "gender", "city", "country", "created_at"]].rename(
        columns={"id": "customer_id"}
    )
    out = out.merge(status[["customer_id", "tier", "status", "expires_on"]], on="customer_id").merge(seg, on="customer_id")
    return out.rename(columns={"frequency": "orders", "monetary": "total_spent", "created_at": "joined"})


# --------------------------------------------------------------------------- personal dashboard


def personal_summary(purchases: pd.DataFrame) -> dict:
    """Totals for one customer's purchases."""
    if purchases.empty:
        return {"spent": 0.0, "saved": 0.0, "orders": 0, "avg_order": 0.0, "top_category": None}
    return {
        "spent": float(purchases["amount"].sum()),
        "saved": float(purchases["discount"].sum()),
        "orders": len(purchases),
        "avg_order": float(purchases["amount"].mean()),
        "top_category": purchases.groupby("category")["amount"].sum().idxmax(),
    }


# --------------------------------------------------------------------------- insights


def insights(customers, purchases, memberships, today: date) -> list[str]:
    """Plain-language findings for the admin overview."""
    if purchases.empty or customers.empty:
        return ["Not enough data yet. Run `python -m cms.manage seed-demo` for a demo dataset."]
    notes: list[str] = []
    k = kpis(customers, purchases, memberships, today)
    cats = revenue_by_category(purchases)
    top = cats.iloc[0]
    notes.append(f"**{top['category']}** brings in {top['share']:.0f}% of revenue (${top['revenue']:,.0f}).")

    seg = segment_summary(rfm(customers, purchases, today)).set_index("segment")
    if "Champions" in seg.index:
        c = seg.loc["Champions"]
        notes.append(
            f"**Champions** are {c['customers'] / len(customers) * 100:.0f}% of customers but "
            f"{c['revenue_share']:.0f}% of revenue."
        )
    if "At risk" in seg.index:
        r = seg.loc["At risk"]
        notes.append(
            f"**{int(r['customers'])} at-risk customers** used to buy often but haven't bought in "
            f"{r['avg_recency_days']:.0f} days on average; they hold ${r['revenue']:,.0f} of past revenue."
        )

    tiers = tier_summary(customers, purchases, memberships, today).set_index("tier")
    if "None" in tiers.index and tiers.loc["None", "avg_spend"] > 0:
        best = tiers.drop(index="None")["avg_spend"]
        if not best.empty:
            ratio = best.max() / tiers.loc["None", "avg_spend"]
            notes.append(f"**{best.idxmax()}** members spend {ratio:.1f}x as much as non-members on average.")

    status = membership_status(customers, memberships, today)
    soon = int(((status["status"] == "Active") & (status["days_left"] <= 30)).sum())
    if soon:
        notes.append(f"**{soon} memberships expire in the next 30 days.** See Memberships for the renewal list.")

    if k["revenue_change_pct"] is not None:
        direction = "up" if k["revenue_change_pct"] >= 0 else "down"
        notes.append(
            f"Month-to-date revenue is ${k['revenue_mtd']:,.0f}, {direction} "
            f"{abs(k['revenue_change_pct']):.0f}% on the same days last month."
        )
    return notes

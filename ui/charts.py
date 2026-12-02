"""Plotly figures shared by the admin and customer pages."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PRIMARY = "#4169E1"
ACCENT = "#F59E0B"
MUTED = "#94A3B8"
TIER_COLORS = {"Gold": "#D4A017", "Premium": "#6A3FB5", "Basic": "#6D8196", "None": "#CBD5E1"}
SEGMENT_COLORS = {
    "Champions": "#1E8E5A",
    "Loyal": "#4169E1",
    "New": "#38BDF8",
    "Needs attention": "#F59E0B",
    "At risk": "#E4572E",
    "Hibernating": "#94A3B8",
    "No purchases": "#CBD5E1",
}
CATEGORY_COLORS = px.colors.qualitative.Safe


def _style(fig: go.Figure, height: int = 360, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=50, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None) if legend else None,
        showlegend=legend,
        hoverlabel=dict(font_size=13),
    )
    return fig


def revenue_trend(monthly: pd.DataFrame, partial: bool = True) -> go.Figure:
    """Bars per month; the last (unfinished) month is drawn faded."""
    fig = go.Figure()
    colors = [PRIMARY] * len(monthly)
    if partial and colors:
        colors[-1] = "rgba(65,105,225,0.35)"
    fig.add_bar(x=monthly["month"], y=monthly["revenue"], name="Revenue", marker_color=colors,
                hovertemplate="%{x|%b %Y}<br>$%{y:,.0f}<extra></extra>")
    fig.add_scatter(x=monthly["month"], y=monthly["buyers"], name="Active buyers", yaxis="y2", mode="lines+markers",
                    line=dict(color=ACCENT, width=2), hovertemplate="%{x|%b %Y}<br>%{y} buyers<extra></extra>")
    fig.update_layout(
        title="Monthly revenue and active buyers (current month faded: still in progress)",
        yaxis=dict(title="Revenue ($)", tickprefix="$", separatethousands=True),
        yaxis2=dict(title="Buyers", overlaying="y", side="right", showgrid=False, rangemode="tozero", tickformat=",d"),
        xaxis=dict(tickformat="%b %y"),
    )
    return _style(fig)


def signups(monthly: pd.DataFrame) -> go.Figure:
    fig = px.area(monthly, x="month", y="total_customers", title="Customer base growth",
                  labels={"month": "", "total_customers": "Customers"})
    fig.update_traces(line_color=PRIMARY, fillcolor="rgba(65,105,225,0.15)")
    fig.add_bar(x=monthly["month"], y=monthly["new_customers"], name="New that month", marker_color=ACCENT, opacity=0.8)
    return _style(fig)


def category_revenue(cat: pd.DataFrame) -> go.Figure:
    df = cat.sort_values("revenue")
    fig = px.bar(df, x="revenue", y="category", orientation="h", title="Revenue by category",
                 text=df["share"].map("{:.0f}%".format), labels={"revenue": "Revenue ($)", "category": ""})
    fig.update_traces(marker_color=PRIMARY, textposition="outside", cliponaxis=False,
                      hovertemplate="%{y}<br>$%{x:,.0f}<extra></extra>")
    return _style(fig, legend=False)


def category_by_tier(df: pd.DataFrame) -> go.Figure:
    fig = px.histogram(df, x="category", y="amount", color="tier", barnorm="percent",
                 title="Share of each category's revenue by buyer's current plan",
                 color_discrete_map=TIER_COLORS, category_orders={"tier": ["Gold", "Premium", "Basic", "None"]},
                 labels={"amount": "Revenue", "category": ""})
    fig.update_layout(yaxis_title="% of category revenue", yaxis_ticksuffix="%")
    return _style(fig)


def tier_donut(tiers: pd.DataFrame) -> go.Figure:
    fig = px.pie(tiers, names="tier", values="customers", hole=0.55, title="Customers by active membership",
                 color="tier", color_discrete_map=TIER_COLORS)
    fig.update_traces(textinfo="percent+label", sort=False)
    return _style(fig, legend=False)


def tier_spend(tiers: pd.DataFrame) -> go.Figure:
    fig = px.bar(tiers, x="tier", y="avg_spend", color="tier", color_discrete_map=TIER_COLORS,
                 title="Average lifetime spend by tier", text=tiers["avg_spend"].map("${:,.0f}".format),
                 labels={"avg_spend": "Avg spend ($)", "tier": ""})
    fig.update_traces(textposition="outside", cliponaxis=False)
    return _style(fig, legend=False)


def segment_bars(seg: pd.DataFrame) -> go.Figure:
    fig = px.bar(seg, x="segment", y="customers", color="segment", color_discrete_map=SEGMENT_COLORS,
                 title="Customers per segment", text="customers", labels={"segment": "", "customers": "Customers"})
    fig.update_traces(textposition="outside", cliponaxis=False)
    return _style(fig, legend=False)


def segment_revenue(seg: pd.DataFrame) -> go.Figure:
    df = seg[seg["revenue"] > 0]
    fig = px.pie(df, names="segment", values="revenue", hole=0.55, title="Share of revenue by segment",
                 color="segment", color_discrete_map=SEGMENT_COLORS, category_orders={"segment": list(SEGMENT_COLORS)})
    fig.update_traces(textinfo="percent", textposition="inside", insidetextorientation="horizontal", sort=False)
    fig.update_layout(uniformtext_minsize=11, uniformtext_mode="hide",
                      legend=dict(orientation="v", x=1.02, y=0.5, title=None))
    return fig.update_layout(height=360, margin=dict(l=10, r=10, t=50, b=10))


def rfm_scatter(rfm: pd.DataFrame) -> go.Figure:
    df = rfm.dropna(subset=["recency_days"])
    fig = px.scatter(df, x="recency_days", y="monetary", size="frequency", color="segment",
                     color_discrete_map=SEGMENT_COLORS, hover_name="name", size_max=22,
                     title="Recency vs lifetime spend (bubble size = orders)",
                     labels={"recency_days": "Days since last purchase", "monetary": "Lifetime spend ($)"},
                     category_orders={"segment": list(SEGMENT_COLORS)})
    return _style(fig, height=430)


def cohort_heatmap(table: pd.DataFrame) -> go.Figure:
    values = table.drop(columns="customers")
    labels = [f"{c} ({n})" for c, n in zip(table.index, table["customers"], strict=True)]
    fig = go.Figure(go.Heatmap(
        z=values.to_numpy(), x=[f"M{c}" for c in values.columns], y=labels, colorscale="Blues", zmin=0, zmax=100,
        text=values.map(lambda v: "" if pd.isna(v) else f"{v:.0f}").to_numpy(), texttemplate="%{text}", hovertemplate="%{y}<br>%{x}: %{z:.0f}% bought<extra></extra>",
        colorbar=dict(title="% active"),
    ))
    fig.update_layout(title="Cohort retention: % of each signup month buying N months later",
                      yaxis=dict(autorange="reversed", title="Signup month (customers)"), xaxis_title="Months since signup")
    return _style(fig, height=max(360, 26 * len(table) + 120), legend=False)


def demographics(demo: pd.DataFrame) -> go.Figure:
    fig = px.bar(demo, x="age_band", y="customers", color="gender", barmode="group", title="Customers by age and gender",
                 labels={"age_band": "Age", "customers": "Customers"},
                 color_discrete_map={"Male": PRIMARY, "Female": "#E4572E", "Other": MUTED},
                 category_orders={"age_band": ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]})
    return _style(fig)


def spend_by_age(demo: pd.DataFrame) -> go.Figure:
    df = demo.groupby("age_band", as_index=False).apply(
        lambda g: pd.Series({"avg_spend": (g["avg_spend"] * g["customers"]).sum() / g["customers"].sum()}),
        include_groups=False,
    )
    fig = px.bar(df, x="age_band", y="avg_spend", title="Average lifetime spend by age",
                 labels={"age_band": "Age", "avg_spend": "Avg spend ($)"},
                 category_orders={"age_band": ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]})
    fig.update_traces(marker_color=PRIMARY)
    return _style(fig, legend=False)


COUNTRY_COLORS = px.colors.qualitative.Safe


def _country_colors(geo: pd.DataFrame) -> dict[str, str]:
    return {c: COUNTRY_COLORS[i % len(COUNTRY_COLORS)] for i, c in enumerate(sorted(geo["country"].unique()))}


def country_treemap(geo: pd.DataFrame) -> go.Figure:
    fig = px.treemap(geo, path=[px.Constant("All countries"), "country", "city"], values="revenue",
                     color="country", color_discrete_map={"(?)": "#F1F5F9", **_country_colors(geo)},
                     hover_data=["customers"],
                     title="Revenue by country and city")
    fig.update_traces(texttemplate="%{label}<br>$%{value:,.0f}", root_color="#F1F5F9")
    return _style(fig, height=420, legend=False)


def city_bars(geo: pd.DataFrame, top: int = 12) -> go.Figure:
    df = geo.head(top).sort_values("revenue")
    order = sorted(geo["country"].unique())
    fig = px.bar(df, x="revenue", y="city", orientation="h", color="country", title=f"Top {top} cities by revenue",
                 labels={"revenue": "Revenue ($)", "city": ""}, hover_data=["customers"],
                 color_discrete_map=_country_colors(geo), category_orders={"country": order})
    fig.update_yaxes(categoryorder="total ascending")
    _style(fig, height=440)
    return fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0, title=None))


def personal_trend(purchases: pd.DataFrame) -> go.Figure:
    df = purchases.assign(month=purchases["purchased_at"].dt.to_period("M").dt.to_timestamp())
    m = df.groupby("month", as_index=False)[["amount", "discount"]].sum()
    fig = go.Figure()
    fig.add_bar(x=m["month"], y=m["amount"], name="Spent", marker_color=PRIMARY,
                hovertemplate="%{x|%b %Y}<br>Spent $%{y:,.2f}<extra></extra>")
    fig.add_bar(x=m["month"], y=m["discount"], name="Saved", marker_color="#1E8E5A",
                hovertemplate="%{x|%b %Y}<br>Saved $%{y:,.2f}<extra></extra>")
    fig.update_layout(title="Your monthly spending and savings", barmode="group",
                      yaxis=dict(tickprefix="$"), xaxis=dict(tickformat="%b %y"))
    return _style(fig)


def personal_categories(purchases: pd.DataFrame) -> go.Figure:
    c = purchases.groupby("category", as_index=False)["amount"].sum()
    fig = px.pie(c, names="category", values="amount", hole=0.55, title="Where your money goes",
                 color_discrete_sequence=CATEGORY_COLORS)
    fig.update_traces(textinfo="percent", textposition="inside", sort=True)
    fig.update_layout(uniformtext_minsize=11, uniformtext_mode="hide", height=360, margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="v", x=1.02, y=0.5, title=None))
    return fig

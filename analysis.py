"""Reproduce the Maven Hospital Patient Records analysis and Power BI exports."""
import argparse
from pathlib import Path
from zipfile import ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

FOLLOW_UP = pd.Timedelta(days=30)


def group_stays(inpatient):
    rows = inpatient.sort_values(["PATIENT", "START", "STOP", "Id"])
    latest_end = rows.groupby("PATIENT")["STOP"].cummax()
    previous_end = latest_end.groupby(rows["PATIENT"]).shift()
    starts_stay = previous_end.isna() | rows["START"].gt(previous_end)
    numbers = starts_stay.groupby(rows["PATIENT"]).cumsum()
    grouped = rows.assign(stay_number=numbers).groupby(["PATIENT", "stay_number"], as_index=False)
    stays = grouped.agg(admitted_at=("START", "min"), discharged_at=("STOP", "max"),
                        encounter_records=("Id", "size"))
    stays["stay_days"] = (stays["discharged_at"] - stays["admitted_at"]).dt.total_seconds() / 86_400
    return stays.sort_values(["PATIENT", "admitted_at"])


def annual_trends(stays, extract_end):
    eligible = stays["discharged_at"].le(extract_end - FOLLOW_UP)
    next_start = stays.groupby("PATIENT")["admitted_at"].shift(-1)
    gap = next_start - stays["discharged_at"]
    returned = eligible & gap.gt(pd.Timedelta(0)) & gap.le(FOLLOW_UP)
    admissions = stays.groupby(stays["admitted_at"].dt.year).agg(
        admissions=("stay_days", "size"), unique_admitted_patients=("PATIENT", "nunique"),
        mean_days=("stay_days", "mean"), median_days=("stay_days", "median"),
        total_stay_days=("stay_days", "sum"),
    )
    returns = stays.assign(returned=returned).loc[eligible].groupby(stays["discharged_at"].dt.year).agg(
        eligible_discharges=("returned", "size"), returns_within_30d=("returned", "sum"),
    )
    annual = admissions.join(returns).rename_axis("year")
    annual["return_rate_pct"] = (
        100 * annual["returns_within_30d"] / annual["eligible_discharges"]
    ).round(1)
    return annual, eligible, returned


def backtest(stays):
    counts = stays.set_index("admitted_at").resample("MS").size().loc["2011":"2021"]
    forecasts = pd.DataFrame({
        "previous_month": counts.shift(1),
        "same_month_last_year": counts.shift(12),
        "exponential_smoothing": counts.ewm(alpha=0.30, adjust=False).mean().shift(1),
    }).loc["2019":"2021"]
    return forecasts.sub(counts.reindex(forecasts.index), axis=0).abs().mean().sort_values()


def cost_change_by_class(encounters):
    yearly = encounters.groupby(["year", "ENCOUNTERCLASS"])["TOTAL_CLAIM_COST"].agg(
        visits="size", mean_cost="mean",
    )
    yearly["share"] = yearly["visits"] / yearly.groupby(level="year")["visits"].transform("sum")
    earlier, later = yearly.loc[2019], yearly.loc[2020]
    return pd.DataFrame({
        "visit_mix": (later["share"] - earlier["share"]) * earlier["mean_cost"],
        "within_class_cost": later["share"] * (later["mean_cost"] - earlier["mean_cost"]),
    })


def render_trends(annual, path):
    years = annual.loc[2011:2021]
    fig, (volume, rates) = plt.subplots(2, 1, figsize=(9, 4.6), sharex=True, layout="constrained")
    fig.patch.set_facecolor("#f5f8fa")
    for ax in (volume, rates):
        ax.set_facecolor("#f5f8fa")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="y", color="#dce4eb")
        ax.set_axisbelow(True)
    volume.bar(years.index, years["admissions"], color="#167c80")
    volume.set_title("Inpatient admissions and 30-day returns", loc="left", fontweight="bold")
    volume.set_ylabel("Admissions")
    rates.plot(years.index, years["return_rate_pct"], color="#363d83", marker="o", linewidth=2)
    rates.annotate("72.3% · 81 of 112 eligible discharges", (2019, 72.3), xytext=(2018.6, 93),
                   ha="right", fontsize=9, arrowprops={"arrowstyle": "-", "color": "#363d83"})
    rates.set(ylim=(0, 100), ylabel="Return rate (%)", xticks=years.index, xlabel="Year")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Maven dataset ZIP")
    parser.add_argument("--output", type=Path, default=Path("exports"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    with ZipFile(args.source) as archive:
        encounters = pd.read_csv(archive.open("encounters.csv"))
        procedures = pd.read_csv(archive.open("procedures.csv"), usecols=["ENCOUNTER"])
    for column in ["START", "STOP"]:
        encounters[column] = pd.to_datetime(encounters[column], format="ISO8601", utc=True)
    encounters["year"] = encounters["START"].dt.year
    inpatient = encounters.loc[encounters["ENCOUNTERCLASS"].eq("inpatient")]
    stays = group_stays(inpatient)
    annual, eligible, returned = annual_trends(stays, encounters["STOP"].max())

    finance = encounters[["ENCOUNTERCLASS", "TOTAL_CLAIM_COST", "PAYER_COVERAGE", "year"]]
    by_class = finance.groupby("ENCOUNTERCLASS")["TOTAL_CLAIM_COST"].agg(
        visits="size", mean_claim_cost="mean", median_claim_cost="median",
    )
    joined = procedures.merge(encounters[["Id", "PAYER_COVERAGE"]], left_on="ENCOUNTER",
                              right_on="Id", how="left", validate="many_to_one")
    if joined["PAYER_COVERAGE"].isna().any():
        raise ValueError("Missing procedure-to-encounter coverage data")
    covered = finance["PAYER_COVERAGE"].gt(0)
    procedures_at_covered_visits = joined["PAYER_COVERAGE"].gt(0)
    longest = (inpatient["STOP"] - inpatient["START"]).idxmax()
    sensitivity = group_stays(inpatient.drop(longest))
    returns_2019 = stays.loc[returned & stays["discharged_at"].dt.year.eq(2019)]
    top_three = returns_2019.groupby("PATIENT").size().nlargest(3).sum()
    print(f"{len(stays):,} stays from {len(inpatient):,} inpatient records")
    print(f"Mean / median stay: {stays.stay_days.mean():.2f} / {stays.stay_days.median():.2f} days")
    print(f"Mean after excluding longest source record: {sensitivity.stay_days.mean():.2f} days")
    print(f"30-day returns: {returned.sum()} / {eligible.sum()} eligible discharges")
    print(f"2019 returns attributed to the top three patients: {top_three} / {len(returns_2019)}")
    print(f"Mean claim cost: ${finance.TOTAL_CLAIM_COST.mean():,.2f}")
    print(f"Visits with coverage: {covered.sum():,} ({covered.mean():.1%})")
    print(f"Payer share of claim costs: {finance.PAYER_COVERAGE.sum() / finance.TOTAL_CLAIM_COST.sum():.1%}")
    print(f"Procedure rows at visits with coverage: {procedures_at_covered_visits.sum():,}")
    print(f"2019–2020 cost contributions:\n{cost_change_by_class(encounters).sum().round(2)}")
    print(f"Forecast MAE (2019–2021):\n{backtest(stays).round(2)}")

    annual.to_csv(args.output / "inpatient_trends.csv")
    finance.to_csv(args.output / "encounter_financials.csv", index=False)
    by_class.round(2).to_csv(args.output / "cost_by_class.csv")
    render_trends(annual, args.output / "inpatient_trends.png")


if __name__ == "__main__":
    main()

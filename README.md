# Hospital Patient Records

**What drove the 2019 spike in 30-day inpatient returns?** Three patients accounted for **77 of the 81 returns** associated with 2019 discharges. I found that concentration by following patient timelines behind the annual rate of 72.3%.

This project analyzes synthetic Massachusetts General Hospital records from 2011 to February 2022 using Python and Power BI. It covers inpatient utilization, claim costs, payer coverage, and a short forecast backtest.

![Annual admissions and 30-day return rates, with the 2019 spike annotated](inpatient_trends.png)

## Findings

| Question | Result |
| --- | --- |
| How often did patients return? | 351 of 932 eligible discharges were followed by another inpatient stay within 30 days (37.7%), involving 23 unique patients. |
| How long were stays? | The median was 1.00 day and the mean was 1.66 days. Removing one unusually long source encounter and rebuilding stays lowered the mean to 1.29 days. |
| What did visits cost? | Across 27,891 encounters, the mean claim cost was $3,639.68 and the median was $278.58. The highest-cost 10% of urgent-care encounters accounted for 51.5% of that class’s claim costs. |
| What did payers cover? | Payers covered 30.6% of reported claim costs. Positive coverage was recorded for 14,305 encounters. Those encounters accounted for 24,791 of 47,701 procedure records. |

From 2019 to 2020, admissions fell from 111 to 51 while total stay days for those admission cohorts rose from 111.20 to 168.52. Fewer admissions would have reduced total days by 60.11 at the 2019 average length. Longer stays added 117.43 days at the 2020 volume. Average claim cost rose by $85.07 over the same comparison. Changes in costs within visit types added $225.80 per visit, while the shift in visit mix reduced the average by $140.73.

A 36-month backtest compared one-month-ahead forecasts from 2019 through 2021. Mean absolute error was **3.91 admissions** for exponential smoothing, **4.25** for the prior month, and **5.28** for the same month a year earlier. The improvement over the prior-month baseline was modest for this dataset.

## How the metrics were built

- **Stays.** Within each patient, overlapping or touching inpatient records were grouped into one stay. Start and end timestamps define its duration. This produced 934 stays from 1,135 source records. Total stay days by admission year assign the entire stay to its start year.
- **Returns.** The next recorded inpatient stay had to start within 30 days of discharge. The denominator uses only discharges with 30 days before the observed extract end. Return rates are grouped by discharge year and include planned and unplanned returns.
- **Costs and coverage.** Claims are measured per source encounter. Procedure rows are linked to encounters with positive coverage, since payer contributions are available only at encounter level. Costs are in USD.
- **Period.** The annual trend ends in 2021 because the extract ends on February 5, 2022. Full-extract cards and financial totals include the partial 2022 data.

## Reproduce the analysis

Download the [Hospital Patient Records ZIP from Maven Analytics](https://mavenanalytics.io/data-playground/hospital-patient-records) and run:

```bash
python -m pip install -r requirements.txt
python analysis.py "/path/to/Hospital+Patient+Records.zip"
```

The script writes the two CSVs used by Power BI, a cost breakdown by encounter class, and the trend figure to `exports/`. Open [Hospital_Patient_Records.pbix](Hospital_Patient_Records.pbix) in Power BI Desktop. To refresh the report, point its two CSV sources to the generated `inpatient_trends.csv` and `encounter_financials.csv` on your computer.

**Data source:** Maven Analytics Data Playground, based on SyntheticMass.

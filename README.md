# 🇲🇹 Malta Retail Credit Risk Monitoring

**Who is likely to fall behind, what could it cost, and what should a lender do about it?**

An end-to-end credit risk project for a fictional Maltese lender offering credit cards and personal loans, built with **SQL (DuckDB), Python, Excel and Power BI**.

> ⚠️ **All data is simulated.** The patterns come from assumptions written into the data generator. They show a method and are not facts about Maltese borrowers or any bank.

## Headline results (2024 lending, 6,042 accounts)

| Measure | Result |
|---|---|
| 12-month default rate (90+ days late) | **7.2%** |
| Amount lent or card limit | **€40.5 million** |
| Expected loss | **€1.14 million** |
| Model AUC (0.5 is guessing) | 0.65, a modest ranking power |
| Predicted vs actual default | 6.0% vs 7.2%, so the model needs recalibrating |

## Recommendations

| Action | Why | Trade-off or caveat |
|---|---|---|
| Trial a tighter cut-off (PD up to 10.44%) and 20% lower limits for riskier cards | Expected loss falls about €223,000 (20%) in the 2024 test | 10% fewer approvals and €3.3m less lending. Lost income is not measured |
| Manually review higher-risk applications | Temporary contracts default at 13.9% and past missed payments at 14.6% | Needs staff time |
| Test contacting customers at 1–29 days late | 34% of them are 30–59 days late the next month | The effect of early contact is untested |

## Screenshots

### Power BI: portfolio overview
![Portfolio overview](images/overview.png)

### Power BI: who defaults more?
![Default rate by customer group](images/segments.png)

Temporary contracts, incomes under €1,300 and debt-to-income of 45% or more show the highest default rates.

### Power BI: is newer lending getting worse?
![Vintage curves and roll rates](images/trends.png)

By month 20, 13.9% of the early-2025 group had reached 90+ days late, against 11.0% to 11.8% for the early-2022 and early-2023 groups.

### Power BI: which applications need a person?
![Manual review queue](images/review_queue.png)

### Excel: strategy simulator
![Strategy simulator](images/excel_simulator.png)

Shown here with a stricter 8% cut-off. The recommendation above uses 10.44%.

## How it works

```mermaid
flowchart LR
  A[Simulated data] --> B[SQL: outcomes, vintages, roll rates]
  B --> C[Python: scorecard and expected loss]
  C --> D[Excel: dashboard and simulator]
  C --> E[Power BI: report]
```

- **Default:** 90 or more days late within 12 months of the account opening.
- **Scorecard:** logistic regression, trained on 2022–2023 lending and tested on 2024.
- **Expected loss:** PD × LGD × EAD. LGD is assumed to be 75% for cards and 60% for personal loans.

## What is in here

| Path | Contents |
|---|---|
| `generate_data.py` | Creates 24,000 simulated accounts (2022–2025) with monthly history |
| `sql/analysis.sql` | 12-month outcomes, vintage curves, roll rates, monthly portfolio |
| `run_project.py` | Scorecard, expected loss and review queue |
| `dashboard.py` | Builds the Excel dashboard |
| `reports/` | Excel dashboard (with strategy simulator), Power BI report, one-page case study |

## Run it

```bash
pip install -r requirements.txt
python generate_data.py
python run_project.py
```

The data is created in `data/` and the results in `output/`. A fixed random seed is used.

To try the simulator, open the Excel file in `reports/` and change the yellow cells on the **Simulator** tab. The Power BI file opens in Power BI Desktop.

## Limitations

- The data is simulated, so no finding applies to real borrowers.
- Refused applicants are not modelled.
- LGD values are assumptions, and fairness testing has not been done.
- The limit-cut estimate assumes customer behaviour does not change.

---
*Independent portfolio project, not affiliated with any bank. Built with help from an AI assistant.*

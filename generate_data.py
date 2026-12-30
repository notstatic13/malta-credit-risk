"""Creates SIMULATED Maltese retail lending data. No real customers. All patterns are assumptions set here."""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).parent; (ROOT / "data").mkdir(exist_ok=True)
rng = np.random.default_rng(42)
END = 2026 * 12 + 10  # November 2026, as a month number

def month_str(m):
    return [f"{v // 12}-{v % 12 + 1:02d}-01" for v in m]

def customers(n, issue):
    pick = lambda opts, p: rng.choice(opts, n, p=p)
    d = pd.DataFrame({
        "product": pick(["Credit card", "Personal loan"], [.55, .45]),
        "district": pick(["Northern Harbour", "Southern Harbour", "South Eastern", "Western", "Northern", "Gozo and Comino"], [.28, .15, .15, .12, .22, .08]),
        "employment_type": pick(["Private sector", "Public sector", "Self-employed", "Temporary contract"], [.58, .20, .14, .08]),
        "years_employed": np.round(rng.gamma(2, 3, n), 1),
        "monthly_income": np.clip(rng.lognormal(np.log(1700), .38, n), 900, 9000).round(-1),
        "dti": np.round(rng.beta(2.2, 4.5, n) * 100, 1),
        "prior_missed": pick([0, 1], [.91, .09]),
    })
    card = d["product"] == "Credit card"
    d["amount"] = np.where(card, np.clip(d.monthly_income * rng.uniform(.8, 3, n), 500, 10000),
                           np.clip(rng.lognormal(np.log(9000), .6, n), 2000, 30000)).round(-2)
    d["term_months"] = np.where(card, 0, rng.choice([36, 48, 60], n))
    d["issue_date"] = month_str(issue)
    return d

def risk_multiplier(d, issue):
    z = (np.select([d.monthly_income < 1300, d.monthly_income < 1800, d.monthly_income > 3000], [.55, .2, -.4], 0)
         + np.select([d.dti >= 45, d.dti >= 30, d.dti < 15], [.7, .3, -.25], 0)
         + d.employment_type.map({"Private sector": 0, "Public sector": -.35, "Self-employed": .3, "Temporary contract": .55})
         + np.where(d.years_employed < 1, .45, 0) + d.prior_missed * .9
         + np.where(d["product"] == "Credit card", .15, -.1)
         + np.where(issue >= 2024 * 12, .18, 0))  # assumed: newer lending is slightly riskier
    return np.exp(z - .3).to_numpy()

N = 24000
issue = rng.integers(2022 * 12, 2025 * 12 + 12, N)
loans = customers(N, issue)
loans.insert(0, "account_id", np.arange(100001, 100001 + N))
mult = risk_multiplier(loans, issue)

# Month-by-month repayment history. States: 0 current, 1 = 1-29 days late, 2 = 30-59, 3 = 60-89, 4 = 90+
state = np.zeros(N, int); alive = np.ones(N, bool)
amt = loans.amount.to_numpy(); term = loans.term_months.to_numpy()
util = rng.uniform(.2, .9, N); rows = []
for mob in range(1, 60):
    active = alive & (issue + mob <= END) & ((term == 0) | (mob <= term))
    if not active.any(): break
    u = rng.random(N); new = state.copy()
    entry = np.minimum(.03 * mult * (1.3 if 4 <= mob <= 15 else .8), .5)
    new[(state == 0) & (u < entry)] = 1
    for s, forward, stay in [(1, .34, .08), (2, .50, .10), (3, .66, .10)]:
        m = state == s
        new[m] = np.where(u[m] < forward, s + 1, np.where(u[m] < forward + stay, s, 0))
    state = np.where(active, new, state)
    util = np.clip(util + rng.normal(0, .05, N) + np.where(state > 0, .04, 0), .05, 1.0)
    bal = np.where(term == 0, amt * util, amt * np.clip(1 - .9 * mob / np.where(term == 0, 1, term), 0, 1))
    i = np.where(active)[0]
    rows.append(pd.DataFrame({"account_id": loans.account_id.to_numpy()[i], "months_on_book": mob,
        "report_month": month_str(issue[i] + mob), "dpd_bucket": state[i], "balance": bal[i].round(2)}))
    alive &= ~(active & (state == 4))  # written off after reaching 90+

loans.to_csv(ROOT / "data/loans.csv", index=False)
pd.concat(rows).to_csv(ROOT / "data/monthly.csv", index=False)
apps = customers(600, np.full(600, END + 1))
apps.insert(0, "application_id", np.arange(900001, 900601))
apps.to_csv(ROOT / "data/applications.csv", index=False)
print("Data created:", N, "accounts")

"""Runs everything: SQL analysis, scorecard, expected loss, review queue, Excel dashboard."""
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from dashboard import build

ROOT = Path(__file__).parent; OUT = ROOT / "output"; OUT.mkdir(exist_ok=True)
con = duckdb.connect()
for t in ["loans", "monthly", "applications"]:
    con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_csv_auto('{(ROOT / 'data' / (t + '.csv')).as_posix()}')")
con.execute((ROOT / "sql/analysis.sql").read_text())
acc = con.execute("SELECT * FROM accounts ORDER BY account_id").df()
apps = con.execute("SELECT * FROM applications ORDER BY application_id").df()

def band(s, edges, labels):
    return pd.cut(s, [-np.inf, *edges, np.inf], labels=labels, right=False).astype(str)

def features(d):
    return pd.DataFrame({
        "Income": band(d.monthly_income, [1300, 1800, 3000], ["1. under 1,300", "2. 1,300-1,799", "3. 1,800-2,999", "4. 3,000+"]),
        "Debt-to-income": band(d.dti, [15, 30, 45], ["1. under 15%", "2. 15-29%", "3. 30-44%", "4. 45%+"]),
        "Time in job": band(d.years_employed, [1, 3, 8], ["1. under 1 yr", "2. 1-2 yrs", "3. 3-7 yrs", "4. 8+ yrs"]),
        "Employment": d.employment_type, "Product": d["product"], "District": d.district,
        "Past missed payment": np.where(d.prior_missed == 1, "Yes", "No"),
    }, index=d.index)

acc = pd.concat([acc, features(acc).add_prefix("f_")], axis=1)
X, XA = features(acc), features(apps)
D = pd.get_dummies(X, prefix_sep="=", dtype=float)
DA = pd.get_dummies(XA, prefix_sep="=", dtype=float).reindex(columns=D.columns, fill_value=0)
year = pd.to_datetime(acc.issue_date).dt.year
train, test = year <= 2023, year == 2024
model = LogisticRegression(max_iter=3000).fit(D[train], acc.default_12m[train])

# Expected loss = PD x LGD x EAD. LGD values are ASSUMPTIONS.
LGD = {"Credit card": .75, "Personal loan": .60}
bad = con.execute("""SELECT l.account_id, l.product, m.balance / l.amount AS ratio
  FROM monthly m JOIN loans l USING (account_id) WHERE m.dpd_bucket = 4 AND m.months_on_book <= 12""").df()
ead_ratio = bad[bad.account_id.isin(acc.account_id[train])].groupby("product").ratio.mean()

def score(d, dummies):
    d["pd"] = model.predict_proba(dummies)[:, 1]
    d["ead"] = d.amount * d["product"].map(ead_ratio)
    d["expected_loss"] = d.pd * d["product"].map(LGD) * d.ead

score(acc, D); score(apps, DA)
tested = acc[test].copy()
auc = roc_auc_score(tested.default_12m, tested.pd)

# Manual-review queue for new, undecided applications.
q85, q95 = tested.pd.quantile([.85, .95])
apps["priority"] = np.select([apps.pd >= q95, (apps.pd >= q85) | ((apps.amount >= 20000) & (apps.pd >= tested.pd.quantile(.75)))], ["High", "Medium"], "Standard")
contrib = (DA - D[train].mean()) * model.coef_[0]
groups = contrib.T.groupby(lambda c: c.split("=")[0]).sum().T
apps["top_drivers"] = [
    "; ".join(f"{k}: {XA.at[i, k].split('. ')[-1]}" for k, v in row.sort_values(ascending=False).head(3).items() if v > 0)
    for i, row in groups.iterrows()]
queue = apps[apps.priority != "Standard"].sort_values("pd", ascending=False)

for name in ["vintage", "roll_rate", "portfolio"]:
    con.table(name).df().to_csv(OUT / f"{name}.csv", index=False)
acc.to_csv(OUT / "accounts_scored.csv", index=False)
queue.to_csv(OUT / "review_queue.csv", index=False)
build(OUT / "Malta_credit_risk_dashboard.xlsx", tested, queue, con.table("vintage").df(),
      con.table("roll_rate").df(), con.table("portfolio").df(), tested.pd.quantile(.90), tested.pd.quantile(.80))

# Key findings, printed and saved.
lines = [f"2024 accounts tested: {len(tested):,}", f"Model AUC: {auc:.3f}",
         f"Predicted / actual 12-month default: {tested.pd.mean():.2%} / {tested.default_12m.mean():.2%}",
         f"Amount lent or limit: EUR {tested.amount.sum():,.0f}", f"Expected loss: EUR {tested.expected_loss.sum():,.0f}",
         "Default by issue year:", acc.groupby(year).default_12m.mean().dropna().to_string()]
for c in X.columns:
    g = tested.groupby("f_" + c).default_12m.agg(["count", "mean"])
    lines += [f"\n{c}", g.to_string()]
for keep in [1, .95, .90, .85]:
    a = tested[tested.pd <= tested.pd.quantile(keep)]
    lines.append(f"keep {keep:.0%}: cutoff {tested.pd.quantile(keep):.4f} approved {len(a)/len(tested):.1%} EL {a.expected_loss.sum():,.0f} actual default {a.default_12m.mean():.2%}")
hi = (tested.pd > tested.pd.quantile(.8)) & (tested["product"] == "Credit card")
lines.append(f"20% lower limit for riskiest-fifth cards saves EL {tested.expected_loss[hi].sum()*.2:,.0f}; exposure given up {tested.amount[hi].sum()*.2:,.0f}; accounts {hi.sum()}")
lines.append(f"cut 0.8 threshold {tested.pd.quantile(.8):.4f}")
lines.append(f"queue: {queue.priority.value_counts().to_dict()}")
lines.append("\nRoll rates\n" + con.table("roll_rate").df().to_string(index=False))
text = "\n".join(lines); (OUT / "findings.txt").write_text(text); print(text)

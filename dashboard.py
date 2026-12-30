"""Builds the Excel dashboard. KPIs, segments and simulator are live formulas on the Data sheet."""
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.formatting.rule import ColorScaleRule

PCT, EUR = "0.00%", '"€"#,##0'
HEAD = PatternFill("solid", fgColor="14365C")

def header(ws, row, values):
    for c, v in enumerate(values, 1):
        x = ws.cell(row, c, v); x.fill = HEAD; x.font = Font(name="Arial", bold=True, color="FFFFFF")

def style_chart(ch, title, pos, ws):
    ch.title = title; ch.roundedCorners = False; ch.title.overlay = False
    ch.x_axis.delete = False; ch.y_axis.delete = False; ch.y_axis.number_format = "0%"
    ch.width, ch.height = 18, 7.5
    if ch.legend: ch.legend.overlay = False
    ws.add_chart(ch, pos)

def build(path, t, queue, vintage, roll, port, cutoff, limit_threshold):
    wb = Workbook(); ov = wb.active; ov.title = "Overview"
    n = len(t) + 1
    cols = ["account_id", "product", "district", "employment_type", "amount", "pd", "expected_loss", "default_12m",
            "f_Income", "f_Debt-to-income", "f_Time in job", "f_Past missed payment"]
    L = dict(zip(cols, "ABCDEFGHIJKL"))
    R = {c: f"Data!${l}$2:${l}${n}" for c, l in L.items()}

    ov["A1"] = "Retail credit portfolio: 2024 lending (SIMULATED DATA)"
    kpis = [("Accounts", f"=COUNTA({R['account_id']})", "#,##0"), ("Amount lent or card limit", f"=SUM({R['amount']})", EUR),
            ("12-month default rate", f"=AVERAGE({R['default_12m']})", PCT), ("Predicted default rate", f"=AVERAGE({R['pd']})", PCT),
            ("Expected loss", f"=SUM({R['expected_loss']})", EUR)]
    for i, (k, f, fmt) in enumerate(kpis, 3):
        ov.cell(i, 1, k); ov.cell(i, 2, f).number_format = fmt
    header(ov, 10, ["Month", "Open accounts", "Balance", "Share 30+ days late"])
    for i, r in enumerate(port.itertuples(), 11):
        for c, (v, fmt) in enumerate([(str(r.report_month)[:7], "@"), (r.open_accounts, "#,##0"), (r.balance, EUR), (r.share_30_plus, PCT)], 1):
            ov.cell(i, c, v).number_format = fmt
    ch = LineChart(); ch.add_data(Reference(ov, min_col=4, min_row=10, max_row=10 + len(port)), titles_from_data=True)
    ch.set_categories(Reference(ov, min_col=1, min_row=11, max_row=10 + len(port))); ch.legend = None
    style_chart(ch, "Share of balance 30+ days late", "F3", ov)

    sg = wb.create_sheet("Segments"); row = 1
    for title, key in [("Income (monthly net, EUR)", "f_Income"), ("Debt-to-income", "f_Debt-to-income"), ("Time in job", "f_Time in job"),
                       ("Employment type", "employment_type"), ("Product", "product"), ("District", "district"), ("Past missed payment", "f_Past missed payment")]:
        header(sg, row, [title, "Accounts", "Default rate", "Expected loss"]); start = row
        for v in sorted(t[key].unique()):
            row += 1; sg.cell(row, 1, v)
            sg.cell(row, 2, f"=COUNTIF({R[key]},A{row})")
            sg.cell(row, 3, f"=AVERAGEIF({R[key]},A{row},{R['default_12m']})").number_format = PCT
            sg.cell(row, 4, f"=SUMIF({R[key]},A{row},{R['expected_loss']})").number_format = EUR
        sg.conditional_formatting.add(f"C{start+1}:C{row}", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="F4A582"))
        ch = BarChart(); ch.add_data(Reference(sg, min_col=3, min_row=start, max_row=row), titles_from_data=True)
        ch.set_categories(Reference(sg, min_col=1, min_row=start + 1, max_row=row)); ch.legend = None
        style_chart(ch, f"Default rate: {title}", f"F{start}", sg)
        row = max(row + 3, start + 17)

    vs = wb.create_sheet("Vintage")
    piv = vintage.pivot(index="months_on_book", columns="vintage_quarter", values="cumulative_default_rate")
    names = [f"{d.year} Q{(d.month - 1)//3 + 1}" for d in piv.columns]
    header(vs, 1, ["Month on book", *names])
    for i, (mob, vals) in enumerate(piv.iterrows(), 2):
        vs.cell(i, 1, int(mob))
        for c, v in enumerate(vals, 2):
            if v == v: vs.cell(i, c, float(v)).number_format = PCT
    for k, y in enumerate([2022, 2023, 2024, 2025]):
        ch = LineChart()
        for c, nm in enumerate(names, 2):
            if nm.startswith(str(y)): ch.add_data(Reference(vs, min_col=c, min_row=1, max_row=len(piv) + 1), titles_from_data=True)
        ch.set_categories(Reference(vs, min_col=1, min_row=2, max_row=len(piv) + 1))
        ch.y_axis.scaling.min = 0; ch.y_axis.scaling.max = float(vintage.cumulative_default_rate.max()) * 1.05
        style_chart(ch, f"Cumulative 90+ rate, {y} vintages", f"B{len(piv) + 4 + k * 16}", vs)

    rr = wb.create_sheet("Roll rates")
    labels = ["Current", "1-29", "30-59", "60-89", "90+"]
    header(rr, 1, ["From / To next month", *labels])
    m = roll.set_index(["from_bucket", "to_bucket"]).roll_rate.to_dict()
    for i in range(4):
        rr.cell(i + 2, 1, labels[i])
        for j in range(5): rr.cell(i + 2, j + 2, float(m.get((i, j), 0))).number_format = "0.0%"
    rr.conditional_formatting.add("B2:F5", ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF", end_type="num", end_value=1, end_color="F4A582"))

    rq = wb.create_sheet("Review queue")
    qc = ["application_id", "priority", "pd", "product", "amount", "monthly_income", "dti", "employment_type", "expected_loss", "top_drivers"]
    header(rq, 1, ["Application", "Priority", "PD", "Product", "Amount (EUR)", "Monthly income", "DTI %", "Employment", "Expected loss", "Main reasons"])
    for i, r in enumerate(queue[qc].itertuples(index=False), 2):
        for c, v in enumerate(r, 1): rq.cell(i, c, v)
        rq.cell(i, 3).number_format = PCT
        for c in (5, 6, 9): rq.cell(i, c).number_format = EUR
    rq.auto_filter.ref = f"A1:J{len(queue) + 1}"; rq.freeze_panes = "A2"

    sm = wb.create_sheet("Simulator")
    sm["A1"] = "Change the yellow cells"
    inputs = [("Approve only if PD is at or below", round(float(cutoff), 4)), ("Card limit reduction for risky cards", .20), ("A card is risky if PD is above", round(float(limit_threshold), 4))]
    for i, (k, v) in enumerate(inputs, 2):
        sm.cell(i, 1, k); x = sm.cell(i, 2, v); x.number_format = PCT; x.fill = PatternFill("solid", fgColor="FFFF00"); x.font = Font(name="Arial", color="0000FF")
    ok = f'{R["pd"]},"<="&$B$2'
    risky = f'{ok},{R["pd"]},">"&$B$4,{R["product"]},"Credit card"'
    header(sm, 6, ["Result", "Today (approve all)", "Your strategy", "Change"])
    rows = [("Accounts approved", f"=COUNTA({R['account_id']})", f"=COUNTIF({ok})", "#,##0"),
            ("Amount lent or limit", f"=SUM({R['amount']})", f"=SUMIFS({R['amount']},{ok})-$B$3*SUMIFS({R['amount']},{risky})", EUR),
            ("Expected loss", f"=SUM({R['expected_loss']})", f"=SUMIFS({R['expected_loss']},{ok})-$B$3*SUMIFS({R['expected_loss']},{risky})", EUR),
            ("Actual default rate of approved", f"=AVERAGE({R['default_12m']})", f"=IFERROR(AVERAGEIFS({R['default_12m']},{ok}),0)", PCT)]
    for i, (k, a, b, fmt) in enumerate(rows, 7):
        sm.cell(i, 1, k); sm.cell(i, 2, a).number_format = fmt; sm.cell(i, 3, b).number_format = fmt
        sm.cell(i, 4, f"=C{i}-B{i}").number_format = fmt
    sm["A12"] = "Assumes a lower limit reduces loss in proportion and does not change customer behaviour."
    sm["A13"] = "LGD assumptions: credit card 75%, personal loan 60%."

    ds = wb.create_sheet("Data"); header(ds, 1, cols)
    for r in t[cols].itertuples(index=False): ds.append(list(r))

    for ws in wb:
        for row_ in ws.iter_rows():
            for x in row_:
                if x.fill != HEAD and x.font.color is None or x.font.name != "Arial" and x.fill != HEAD:
                    x.font = Font(name="Arial", color=x.font.color, bold=x.font.bold)
        for col in "ABCDEFGHIJKL": ws.column_dimensions[col].width = 18
    ov.column_dimensions["A"].width = sm.column_dimensions["A"].width = 38
    rq.column_dimensions["J"].width = 80; ov["A1"].font = Font(name="Arial", bold=True, size=14)
    wb.save(path)

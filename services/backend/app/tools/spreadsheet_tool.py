from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.tools.registry import ExecutionContext, ToolDefinition


DEFAULT_EXPENSES = [
    ("2026-12-01", "Housing", "Monthly Rent", 18000, "UPI"),
    ("2026-12-02", "Groceries", "Supermarket & Vegetables", 4200, "Card"),
    ("2026-12-03", "Utilities", "Electricity & Internet", 2650, "UPI"),
    ("2026-12-04", "Transport", "Metro & Fuel", 1850, "UPI"),
    ("2026-12-06", "Dining", "Coffee & Dinner", 1600, "Card"),
    ("2026-12-08", "Health", "Pharmacy & Gym", 1400, "Card"),
    ("2026-12-10", "Education", "Books & Online Course", 1999, "UPI"),
    ("2026-12-12", "Entertainment", "Streaming & Movie", 850, "Card"),
    ("2026-12-15", "Groceries", "Weekly Fresh Produce", 2300, "UPI"),
    ("2026-12-18", "Transport", "Cab Rides", 920, "UPI"),
]


def _resolve_output_path(params: dict[str, Any], ctx: ExecutionContext) -> Path:
    raw = params.get("output_path")
    if raw:
        p = Path(raw)
        if not p.is_absolute():
            p = Path(ctx.workspace_root) / p
    else:
        filename = params.get("filename", "Monthly_Expenses_Dashboard.xlsx")
        if not filename.lower().endswith(".xlsx"):
            filename += ".xlsx"
        p = Path(ctx.workspace_root) / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    return p.resolve()


async def create_expense_workbook(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    out_path = _resolve_output_path(params, ctx)
    title = params.get("title", "Monthly Expense Dashboard")
    currency_fmt = params.get("currency_format", "₹#,##0.00")
    monthly_budget = float(params.get("monthly_budget", 45000))
    rows_input = params.get("expenses") or DEFAULT_EXPENSES

    await ctx.progress(1, 4, "Preparing workbook structure and categories")

    # Preserve existing workbook if editing requested and file exists
    if params.get("append_to_existing") and out_path.exists():
        wb = openpyxl.load_workbook(out_path)
        ws_tx = wb["Transactions"] if "Transactions" in wb.sheetnames else wb.create_sheet("Transactions")
        next_row = ws_tx.max_row + 1
        for item in rows_input:
            ws_tx.cell(row=next_row, column=1, value=item[0])
            ws_tx.cell(row=next_row, column=2, value=item[1])
            ws_tx.cell(row=next_row, column=3, value=item[2])
            c = ws_tx.cell(row=next_row, column=4, value=float(item[3]))
            c.number_format = currency_fmt
            ws_tx.cell(row=next_row, column=5, value=item[4] if len(item) > 4 else "UPI")
            next_row += 1
        wb.save(out_path)
        return {
            "file_path": str(out_path),
            "sheets": wb.sheetnames,
            "mode": "appended",
            "rows_added": len(rows_input),
        }

    wb = openpyxl.Workbook()
    ws_summary = wb.active
    ws_summary.title = "Dashboard"
    ws_tx = wb.create_sheet("Transactions")

    # Styling palette matching MONDAY forest green
    header_fill = PatternFill("solid", fgColor="315C55")
    sub_fill = PatternFill("solid", fgColor="DDE9E5")
    zebra_fill = PatternFill("solid", fgColor="F7F8FA")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=16, bold=True, color="182522")
    bold_font = Font(name="Calibri", size=11, bold=True, color="182522")
    thin_border = Border(
        left=Side(style="thin", color="E1E7E4"),
        right=Side(style="thin", color="E1E7E4"),
        top=Side(style="thin", color="E1E7E4"),
        bottom=Side(style="thin", color="E1E7E4"),
    )

    # --- Sheet 2: Transactions ---
    tx_headers = ["Date", "Category", "Description", "Amount", "Payment Method"]
    for col_idx, h in enumerate(tx_headers, start=1):
        cell = ws_tx.cell(row=1, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    categories_seen: list[str] = []
    for r_idx, item in enumerate(rows_input, start=2):
        dt, cat, desc, amt = item[0], item[1], item[2], float(item[3])
        method = item[4] if len(item) > 4 else "UPI"
        if cat not in categories_seen:
            categories_seen.append(cat)
        ws_tx.cell(row=r_idx, column=1, value=dt)
        ws_tx.cell(row=r_idx, column=2, value=cat)
        ws_tx.cell(row=r_idx, column=3, value=desc)
        amt_cell = ws_tx.cell(row=r_idx, column=4, value=amt)
        amt_cell.number_format = currency_fmt
        ws_tx.cell(row=r_idx, column=5, value=method)
        for c_i in range(1, 6):
            c = ws_tx.cell(row=r_idx, column=c_i)
            c.border = thin_border
            if r_idx % 2 == 1:
                c.fill = zebra_fill

    last_tx_row = 1 + len(rows_input)
    # Add Excel Table on Transactions
    tab = Table(displayName="ExpensesTable", ref=f"A1:E{last_tx_row}")
    tab.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False, showRowStripes=True, showColumnStripes=False
    )
    ws_tx.add_table(tab)

    # Dropdown Data Validation for Category column
    dv = DataValidation(
        type="list",
        formula1=f'"{",".join(categories_seen)}"',
        allow_blank=True,
    )
    ws_tx.add_data_validation(dv)
    dv.add(f"B2:B{max(last_tx_row + 50, 100)}")

    # Conditional formatting for high-value expenses > 3000
    high_fill = PatternFill("solid", fgColor="FDE8E8")
    ws_tx.conditional_formatting.add(
        f"D2:D{last_tx_row}",
        CellIsRule(operator="greaterThan", formula=["3000"], fill=high_fill),
    )

    for col_idx, width in enumerate([14, 16, 30, 16, 18], start=1):
        ws_tx.column_dimensions[get_column_letter(col_idx)].width = width

    await ctx.progress(2, 4, "Adding category formulas, totals, and savings metrics")

    # --- Sheet 1: Dashboard ---
    ws_summary["A1"] = title
    ws_summary["A1"].font = title_font
    ws_summary["A2"] = f"Generated on {date.today().isoformat()} by MONDAY"
    ws_summary["A2"].font = Font(name="Calibri", size=10, italic=True, color="687773")

    # KPI Block
    kpis = [
        ("Monthly Budget", monthly_budget, currency_fmt),
        ("Total Spent", f"=SUM(Transactions!D2:D{last_tx_row})", currency_fmt),
        ("Remaining Savings", "=B4-B5", currency_fmt),
        ("Budget Used (%)", "=IF(B4>0,B5/B4,0)", "0.0%"),
        ("Average Transaction", f"=AVERAGE(Transactions!D2:D{last_tx_row})", currency_fmt),
    ]
    for idx, (label, formula_or_val, fmt) in enumerate(kpis, start=4):
        lbl_cell = ws_summary.cell(row=idx, column=1, value=label)
        lbl_cell.font = bold_font
        lbl_cell.fill = sub_fill
        lbl_cell.border = thin_border
        val_cell = ws_summary.cell(row=idx, column=2, value=formula_or_val)
        val_cell.font = bold_font
        val_cell.number_format = fmt
        val_cell.border = thin_border

    # Category Summary Table
    cat_start_row = 11
    cat_headers = ["Category", "Total Spend", "Transactions", "Share (%)"]
    for c_idx, h in enumerate(cat_headers, start=1):
        c = ws_summary.cell(row=cat_start_row, column=c_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center")

    for i, cat in enumerate(categories_seen):
        r = cat_start_row + 1 + i
        ws_summary.cell(row=r, column=1, value=cat).border = thin_border
        sum_cell = ws_summary.cell(
            row=r,
            column=2,
            value=f'=SUMIF(Transactions!$B$2:$B${last_tx_row},A{r},Transactions!$D$2:$D${last_tx_row})',
        )
        sum_cell.number_format = currency_fmt
        sum_cell.border = thin_border

        cnt_cell = ws_summary.cell(
            row=r,
            column=3,
            value=f'=COUNTIF(Transactions!$B$2:$B${last_tx_row},A{r})',
        )
        cnt_cell.border = thin_border

        pct_cell = ws_summary.cell(row=r, column=4, value=f"=IF($B$5>0,B{r}/$B$5,0)")
        pct_cell.number_format = "0.0%"
        pct_cell.border = thin_border

    cat_end_row = cat_start_row + len(categories_seen)
    total_row = cat_end_row + 1
    ws_summary.cell(row=total_row, column=1, value="Total").font = bold_font
    tot_amt = ws_summary.cell(row=total_row, column=2, value=f"=SUM(B{cat_start_row + 1}:B{cat_end_row})")
    tot_amt.font = bold_font
    tot_amt.number_format = currency_fmt
    tot_cnt = ws_summary.cell(row=total_row, column=3, value=f"=SUM(C{cat_start_row + 1}:C{cat_end_row})")
    tot_cnt.font = bold_font
    tot_pct = ws_summary.cell(row=total_row, column=4, value=f"=SUM(D{cat_start_row + 1}:D{cat_end_row})")
    tot_pct.font = bold_font
    tot_pct.number_format = "0.0%"

    await ctx.progress(3, 4, "Generating category bar chart and pie chart")

    # Bar chart
    bar = BarChart()
    bar.type = "col"
    bar.title = "Expenses by Category"
    bar.y_axis.title = "Amount"
    bar.x_axis.title = "Category"
    data_ref = Reference(ws_summary, min_col=2, min_row=cat_start_row, max_row=cat_end_row)
    cats_ref = Reference(ws_summary, min_col=1, min_row=cat_start_row + 1, max_row=cat_end_row)
    bar.add_data(data_ref, titles_from_data=True)
    bar.set_categories(cats_ref)
    bar.legend = None
    bar.width = 16
    bar.height = 10
    ws_summary.add_chart(bar, "F4")

    # Pie chart
    pie = PieChart()
    pie.title = "Spending Share"
    pie.add_data(data_ref, titles_from_data=True)
    pie.set_categories(cats_ref)
    pie.width = 14
    pie.height = 10
    ws_summary.add_chart(pie, "F20")

    for col_idx, width in enumerate([22, 18, 15, 14], start=1):
        ws_summary.column_dimensions[get_column_letter(col_idx)].width = width

    await ctx.progress(4, 4, f"Saving workbook to {out_path.name}")
    wb.save(out_path)

    return {
        "file_path": str(out_path),
        "sheets": wb.sheetnames,
        "categories": categories_seen,
        "transaction_count": len(rows_input),
        "charts_created": 2,
    }


async def verify_expense_workbook(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    path = Path(result["file_path"])
    if not path.exists() or path.stat().st_size == 0:
        return {"verified": False, "reason": "Workbook file missing or empty"}

    wb = openpyxl.load_workbook(path, data_only=False)
    if result.get("mode") == "appended":
        return {
            "verified": "Transactions" in wb.sheetnames,
            "file_size_bytes": path.stat().st_size,
            "sheets": wb.sheetnames,
        }

    if "Dashboard" not in wb.sheetnames or "Transactions" not in wb.sheetnames:
        return {"verified": False, "reason": "Required worksheets missing"}

    ws_dash = wb["Dashboard"]
    formulas = [
        ws_dash["B5"].value,
        ws_dash["B6"].value,
        ws_dash["B12"].value,
    ]
    has_formulas = all(isinstance(f, str) and f.startswith("=") for f in formulas)
    chart_count = len(ws_dash._charts)
    if not has_formulas:
        return {"verified": False, "reason": "Expected Excel formulas missing on Dashboard"}
    if chart_count < 2:
        return {"verified": False, "reason": f"Expected 2 charts, found {chart_count}"}

    return {
        "verified": True,
        "file_path": str(path),
        "file_size_bytes": path.stat().st_size,
        "sheets": wb.sheetnames,
        "formula_count_checked": len(formulas),
        "chart_count": chart_count,
        "transaction_rows": wb["Transactions"].max_row - 1,
    }


def build_spreadsheet_tool() -> ToolDefinition:
    return ToolDefinition(
        name="spreadsheet.create_expense_dashboard",
        description="Create or update a real Excel (.xlsx) workbook with categorized data, formulas, conditional formatting, data validation, and embedded charts.",
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "filename": {"type": "string"},
                "output_path": {"type": "string"},
                "monthly_budget": {"type": "number"},
                "expenses": {"type": "array"},
                "append_to_existing": {"type": "boolean"},
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "sheets": {"type": "array"},
                "charts_created": {"type": "integer"},
            },
        },
        required_permissions=[
            {
                "capability": "spreadsheet.create",
                "access_level": "write",
                "path_scoped": "true",
                "reason": "Save your generated Excel workbook to the selected folder",
            }
        ],
        supported_platforms=["windows", "macos", "linux"],
        risk_level="medium",
        timeout_sec=60,
        cancellation_behavior="safe_abort_before_save",
        verification_method="Re-open .xlsx with openpyxl and verify sheets, formulas, and charts",
        retry_policy={"max_retries": 1, "idempotent": True},
        handler=create_expense_workbook,
        verifier=verify_expense_workbook,
        scope_resolver=lambda params, ctx: str(_resolve_output_path(params, ctx).parent),
    )

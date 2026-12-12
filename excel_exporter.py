from __future__ import annotations
import io
import os
import datetime

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.formatting.rule import CellIsRule, FormulaRule
    from openpyxl.chart import BarChart, DoughnutChart, Reference
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


def parse_dt(d_str):
    if not d_str:
        return None
    try:
        return datetime.datetime.strptime(str(d_str)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def generate_excel_bytes(state: dict) -> tuple[bytes, str, str]:
    """Generate full 8-tab Excel report (.xlsx) from live local database state."""
    ts = datetime.datetime.now().strftime("%Y-%m-%d")
    if not HAS_OPENPYXL:
        # Fallback CSV export if openpyxl is unavailable
        import csv
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Sheet", "Date", "Month", "Category", "Item/Description", "Qty", "Unit", "Mode", "Amount (INR)"])
        for r in state.get("expense_log", []):
            w.writerow(["Expense Log", r["date"], r["month"], r["category"], r["description"], "", "", r["payment_mode"], r["amount"] or 0])
        for r in state.get("daily_kharcha", []):
            w.writerow(["Daily Kharcha", r["date"], r["month"], r["category"], f"{r['item_name']} - {r['description']}", "", "", r["payment_mode"], r["amount"] or 0])
        for r in state.get("grocery_list", []):
            w.writerow(["Grocery List", r["date"], r["month"], r["category"], r["item_name"], r["quantity"], r["unit"], "", r["total_price"] or 0])
        return buf.getvalue().encode("utf-8-sig"), f"Personal_Expense_Udhar_Report_{ts}.csv", "text/csv"

    exp_categories = [c["name"] for c in state.get("expense_categories", [])]
    cat_limits = {c["name"]: float(c.get("budget_limit", 0)) for c in state.get("expense_categories", [])}
    payment_modes = state.get("payment_modes", ["UPI", "Cash", "Credit Card", "Debit Card", "Bank Transfer", "Wallet"])
    lenden_types = state.get("lenden_types", ["Diya (Given)", "Wapas Mila (Received Back)", "Liya (Borrowed)", "Wapas Diya (Paid Back)"])
    groc_categories = state.get("grocery_categories", [])
    groc_units = state.get("grocery_units", [])
    kitchen_items = state.get("kitchen_items", [])
    daily_items = state.get("daily_items", [])
    exp_rows = state.get("expense_log", [])
    dk_rows = state.get("daily_kharcha", [])
    groc_rows = state.get("grocery_list", [])
    ld_rows = state.get("len_den", [])
    user_salary = float(state.get("settings", {}).get("monthly_salary", 40000))
    user_budget_limit = float(state.get("settings", {}).get("monthly_budget_limit", 25000))

    # Build dynamic month list covering Dec-2026..Dec-2027 plus any extra months in data
    base_months = [
        "Dec-2026", "Jan-2027", "Feb-2027", "Mar-2027", "Apr-2027", "May-2027",
        "Jun-2027", "Jul-2027", "Aug-2027", "Sep-2027", "Oct-2027", "Nov-2027", "Dec-2027"
    ]
    data_months = sorted({r.get("month") for r in (exp_rows + dk_rows + groc_rows) if r.get("month")})
    for dm in data_months:
        if dm not in base_months:
            base_months.append(dm)
    month_only_list = base_months[:15]
    months_list = ["All"] + month_only_list
    active_month = data_months[-1] if data_months else "Dec-2026"

    N_CATS = max(1, len(exp_categories))

    C_PRIMARY     = "1B4D46"
    C_SECONDARY   = "2E6F65"
    C_DAILY_HDR   = "2D5A7B"
    C_ZEBRA       = "F6FAF8"
    C_ZEBRA_BLUE  = "F4F8FB"
    C_CARD_BG     = "F3F8F6"
    C_INPUT_BG    = "FFFDF0"
    C_AUTO_BG     = "F2F4F7"
    C_TOTAL_BG    = "DCEBE6"
    C_BORDER      = "CBDAD5"
    C_DARK_TEXT   = "182B27"
    C_MUTED_TEXT  = "58706B"
    C_GREEN_BG    = "DEF4E8"
    C_GREEN_TXT   = "146C43"
    C_RED_BG      = "FCE4E4"
    C_RED_TXT     = "B02A37"
    C_GREY_BG     = "EDF0F2"
    C_GREY_TXT    = "59656F"
    C_FILTER_BG   = "D8EFE8"
    FONT_FAMILY   = "Calibri"

    f_title      = Font(name=FONT_FAMILY, size=16, bold=True, color=C_PRIMARY)
    f_subtitle   = Font(name=FONT_FAMILY, size=10, italic=True, color=C_MUTED_TEXT)
    f_sec_hdr    = Font(name=FONT_FAMILY, size=12, bold=True, color=C_PRIMARY)
    f_tbl_hdr    = Font(name=FONT_FAMILY, size=10, bold=True, color="FFFFFF")
    f_data       = Font(name=FONT_FAMILY, size=10, color=C_DARK_TEXT)
    f_data_bold  = Font(name=FONT_FAMILY, size=10, bold=True, color=C_DARK_TEXT)
    f_data_muted = Font(name=FONT_FAMILY, size=10, color=C_MUTED_TEXT)
    f_total      = Font(name=FONT_FAMILY, size=10, bold=True, color=C_PRIMARY)
    f_kpi_lbl    = Font(name=FONT_FAMILY, size=9, bold=True, color=C_SECONDARY)
    f_kpi_val    = Font(name=FONT_FAMILY, size=15, bold=True, color=C_PRIMARY)
    f_kpi_sub    = Font(name=FONT_FAMILY, size=8.5, italic=True, color=C_MUTED_TEXT)
    f_filter_val = Font(name=FONT_FAMILY, size=11, bold=True, color=C_PRIMARY)

    fill_hdr     = PatternFill("solid", fgColor=C_PRIMARY)
    fill_subhdr  = PatternFill("solid", fgColor=C_SECONDARY)
    fill_daily   = PatternFill("solid", fgColor=C_DAILY_HDR)
    fill_zebra   = PatternFill("solid", fgColor=C_ZEBRA)
    fill_zblue   = PatternFill("solid", fgColor=C_ZEBRA_BLUE)
    fill_white   = PatternFill("solid", fgColor="FFFFFF")
    fill_card    = PatternFill("solid", fgColor=C_CARD_BG)
    fill_input   = PatternFill("solid", fgColor=C_INPUT_BG)
    fill_auto    = PatternFill("solid", fgColor=C_AUTO_BG)
    fill_total   = PatternFill("solid", fgColor=C_TOTAL_BG)
    fill_filter  = PatternFill("solid", fgColor=C_FILTER_BG)

    thin_side    = Side(style="thin", color=C_BORDER)
    med_primary  = Side(style="medium", color=C_PRIMARY)
    double_bot   = Side(style="double", color=C_PRIMARY)

    b_cell   = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    b_header = Border(left=thin_side, right=thin_side, top=med_primary, bottom=med_primary)
    b_total  = Border(left=thin_side, right=thin_side, top=thin_side, bottom=double_bot)
    b_filter = Border(left=med_primary, right=med_primary, top=med_primary, bottom=med_primary)

    al_left   = Alignment(horizontal="left", vertical="center")
    al_right  = Alignment(horizontal="right", vertical="center")
    al_center = Alignment(horizontal="center", vertical="center")
    al_wrap   = Alignment(horizontal="left", vertical="center", wrap_text=True)

    FMT_INR     = "₹#,##0;-₹#,##0;₹0"
    FMT_INR_DEC = "₹#,##0.00;-₹#,##0.00;₹0.00"
    FMT_PCT     = "0.0%"
    FMT_QTY     = "0.##"
    FMT_INT     = "#,##0"
    FMT_DATE    = "yyyy-mm-dd"

    def style_range_border(ws, min_col, min_row, max_col, max_row, border=b_cell, fill=None):
        for r in range(min_row, max_row + 1):
            for c in range(min_col, max_col + 1):
                cell = ws.cell(r, c)
                if border:
                    cell.border = border
                if fill:
                    cell.fill = fill

    def build_kpi_card(ws, c1, c2, top_row, label_val, main_val, sub_val, num_fmt=FMT_INR, is_input=False):
        ws.merge_cells(start_row=top_row, start_column=c1, end_row=top_row, end_column=c2)
        ws.merge_cells(start_row=top_row+1, start_column=c1, end_row=top_row+1, end_column=c2)
        ws.merge_cells(start_row=top_row+2, start_column=c1, end_row=top_row+2, end_column=c2)
        card_fill = fill_input if is_input else fill_card
        for r in range(top_row, top_row + 3):
            for c in range(c1, c2 + 1):
                cell = ws.cell(r, c)
                cell.fill = card_fill
                cell.border = Border(
                    top=med_primary if r == top_row else None,
                    bottom=thin_side if r == top_row + 2 else None,
                    left=thin_side if c == c1 else None,
                    right=thin_side if c == c2 else None
                )
        c_lbl = ws.cell(top_row, c1, label_val)
        c_lbl.font = f_kpi_lbl
        c_lbl.alignment = al_center
        c_val = ws.cell(top_row + 1, c1, main_val)
        c_val.font = f_kpi_val
        c_val.alignment = al_center
        if num_fmt:
            c_val.number_format = num_fmt
        c_sub = ws.cell(top_row + 2, c1, sub_val)
        c_sub.font = f_kpi_sub
        c_sub.alignment = al_center

    def setup_sheet_view(ws, freeze_cell=None, show_gridlines=True):
        ws.views.sheetView[0].showGridLines = show_gridlines
        if freeze_cell:
            ws.freeze_panes = freeze_cell
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

    wb = openpyxl.Workbook()
    ws_dash  = wb.active
    ws_dash.title = "Dashboard"
    ws_exp   = wb.create_sheet("Expense Log")
    ws_daily = wb.create_sheet("Daily Kharcha")
    ws_groc  = wb.create_sheet("Grocery List")
    ws_gsum  = wb.create_sheet("Grocery Item Summary")
    ws_bud   = wb.create_sheet("Monthly Budget")
    ws_ld    = wb.create_sheet("Len-Den")
    ws_list  = wb.create_sheet("Lists")

    # TAB 8: LISTS
    list_headers = [
        "Expense Categories", "Payment Modes", "Len-Den Types", "Month Options",
        "Grocery Categories", "Grocery Units", "Grocery Status",
        "Kitchen Grocery Items", "Default Category", "Standard Unit",
        "Date Picker List", "Daily Kharcha Items", "Mapped Expense Category"
    ]
    ws_list.row_dimensions[1].height = 26
    for idx, h in enumerate(list_headers, 1):
        c = ws_list.cell(1, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_daily if idx in (12, 13) else fill_hdr
        c.alignment = al_center
        c.border = b_header

    def write_col(col_idx, items, al=al_left):
        for i, val in enumerate(items, 2):
            c = ws_list.cell(i, col_idx, val)
            c.font = f_data
            c.fill = fill_zebra if i % 2 == 1 else fill_white
            c.border = b_cell
            c.alignment = al

    write_col(1, exp_categories)
    write_col(2, payment_modes)
    write_col(3, lenden_types)
    write_col(4, months_list, al_center)
    write_col(5, groc_categories)
    write_col(6, groc_units, al_center)
    write_col(7, ["Pending", "Bought"], al_center)

    for i, it in enumerate(kitchen_items, 2):
        for ci, val, al in [(8, it["name"], al_left), (9, it["category"], al_left), (10, it["unit"], al_center)]:
            c = ws_list.cell(i, ci, val)
            c.font = f_data
            c.fill = fill_zebra if i % 2 == 1 else fill_white
            c.border = b_cell
            c.alignment = al

    curr_dt = datetime.date(2026, 12, 1)
    end_dt = datetime.date(2027, 12, 31)
    r_dt = 2
    while curr_dt <= end_dt:
        c = ws_list.cell(r_dt, 11, curr_dt)
        c.font = f_data
        c.fill = fill_zebra if r_dt % 2 == 1 else fill_white
        c.border = b_cell
        c.alignment = al_center
        c.number_format = FMT_DATE
        curr_dt += datetime.timedelta(days=1)
        r_dt += 1

    for i, it in enumerate(daily_items, 2):
        for ci, val in [(12, it["name"]), (13, it["category"])]:
            c = ws_list.cell(i, ci, val)
            c.font = f_data
            c.fill = fill_zblue if i % 2 == 1 else fill_white
            c.border = b_cell
            c.alignment = al_left

    for idx, w in enumerate([24, 17, 27, 15, 24, 14, 15, 36, 23, 14, 17, 36, 24], 1):
        ws_list.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_list, freeze_cell="A2")

    # TAB 2: EXPENSE LOG
    MAX_EXP = max(500, len(exp_rows) + 100)
    ws_exp.row_dimensions[1].height = 28
    for idx, h in enumerate(["Date", "Month (Auto)", "Category", "Description / Details", "Payment Mode", "Amount (₹)"], 1):
        c = ws_exp.cell(1, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header

    for i, row in enumerate(exp_rows, 2):
        ws_exp.cell(i, 1, parse_dt(row.get("date")))
        ws_exp.cell(i, 3, row.get("category", ""))
        ws_exp.cell(i, 4, row.get("description", ""))
        ws_exp.cell(i, 5, row.get("payment_mode", "UPI"))
        amt = row.get("amount")
        ws_exp.cell(i, 6, float(amt) if amt is not None else None)

    for r in range(2, MAX_EXP + 1):
        is_z = (r % 2 == 1)
        ws_exp.cell(r, 2, f'=IF(A{r}="","",TEXT(A{r},"mmm-yyyy"))')
        for ci in range(1, 7):
            cell = ws_exp.cell(r, ci)
            cell.border = b_cell
            if ci == 2:
                cell.font = f_data_muted
                cell.fill = fill_auto
                cell.alignment = al_center
            else:
                cell.font = f_data
                cell.fill = fill_zebra if is_z else fill_white
                if ci == 1:
                    cell.alignment = al_center
                    cell.number_format = FMT_DATE
                elif ci == 5:
                    cell.alignment = al_center
                elif ci == 6:
                    cell.alignment = al_right
                    cell.number_format = FMT_INR
                else:
                    cell.alignment = al_left

    for idx, w in enumerate([14, 14, 24, 34, 16, 15], 1):
        ws_exp.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_exp, freeze_cell="A2")

    # TAB 3: DAILY KHARCHA
    MAX_DK = max(500, len(dk_rows) + 100)
    ws_daily.row_dimensions[2].height = 28
    ws_daily.row_dimensions[9].height = 26
    ws_daily.merge_cells("A2:L2")
    ws_daily.cell(2, 1, "Daily Kharcha — Roz ke Non-Grocery Kharche").font = Font(name=FONT_FAMILY, size=15, bold=True, color=C_DAILY_HDR)
    ws_daily.cell(4, 1, "Month Filter:").font = f_data_bold
    ws_daily.merge_cells("B4:C4")
    c_df = ws_daily.cell(4, 2, "All")
    c_df.font = f_filter_val
    c_df.alignment = al_center
    style_range_border(ws_daily, 2, 4, 3, 4, border=b_filter, fill=fill_filter)

    build_kpi_card(ws_daily, 1, 2, 5, "TOTAL DAILY KHARCHA (ALL TIME)", f"=SUM(G10:G{MAX_DK})", "All recorded daily spends", FMT_INR)
    build_kpi_card(ws_daily, 3, 4, 5, '="SELECTED ("&B4&") SPEND"', f'=IF(B4="All",SUM(G10:G{MAX_DK}),SUMIF(B10:B{MAX_DK},B4,G10:G{MAX_DK}))', "Filtered spend", FMT_INR)
    build_kpi_card(ws_daily, 5, 7, 5, "PAID ENTRIES", f'=IF(B4="All",COUNTIF(G10:G{MAX_DK},">0"),COUNTIFS(B10:B{MAX_DK},B4,G10:G{MAX_DK},">0"))', "Transactions", FMT_INT)
    build_kpi_card(ws_daily, 9, 12, 5, "AVERAGE PER ENTRY", "=IF(E6=0,0,IFERROR(C6/E6,0))", "Avg ticket", FMT_INR)

    for idx, h in enumerate(["Date", "Month (Auto)", "Daily Expense Item", "Category", "Description / Notes", "Payment Mode", "Amount (₹)"], 1):
        c = ws_daily.cell(9, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_daily
        c.alignment = al_center
        c.border = b_header

    for i, row in enumerate(dk_rows, 10):
        ws_daily.cell(i, 1, parse_dt(row.get("date")))
        ws_daily.cell(i, 3, row.get("item_name", ""))
        ws_daily.cell(i, 4, row.get("category", "Other Expenses"))
        ws_daily.cell(i, 5, row.get("description", ""))
        ws_daily.cell(i, 6, row.get("payment_mode", "UPI"))
        ws_daily.cell(i, 7, float(row.get("amount", 0)))

    for r in range(10, MAX_DK + 1):
        is_z = (r % 2 == 1)
        ws_daily.cell(r, 2, f'=IF(A{r}="","",TEXT(A{r},"mmm-yyyy"))')
        for ci in range(1, 8):
            cell = ws_daily.cell(r, ci)
            cell.border = b_cell
            cell.font = f_data_muted if ci == 2 else f_data
            cell.fill = fill_auto if ci == 2 else (fill_zblue if is_z else fill_white)
            if ci == 1:
                cell.alignment = al_center
                cell.number_format = FMT_DATE
            elif ci in (2, 6):
                cell.alignment = al_center
            elif ci == 7:
                cell.alignment = al_right
                cell.number_format = FMT_INR
            else:
                cell.alignment = al_left

    for idx, w in enumerate([13, 13, 34, 22, 28, 15, 14, 3, 24, 10, 15, 10], 1):
        ws_daily.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_daily, freeze_cell="A10")

    # TAB 4: GROCERY LIST
    MAX_GR = max(500, len(groc_rows) + 100)
    ws_groc.row_dimensions[2].height = 28
    ws_groc.row_dimensions[9].height = 26
    ws_groc.merge_cells("A2:N2")
    ws_groc.cell(2, 1, "Kitchen Grocery & Vegetable Purchase Log").font = f_title
    ws_groc.cell(4, 1, "Month Filter:").font = f_data_bold
    ws_groc.merge_cells("B4:C4")
    c_gf = ws_groc.cell(4, 2, "All")
    c_gf.font = f_filter_val
    c_gf.alignment = al_center
    style_range_border(ws_groc, 2, 4, 3, 4, border=b_filter, fill=fill_filter)

    build_kpi_card(ws_groc, 1, 2, 5, "TOTAL GROCERY (ALL TIME)", f"=SUM(F10:F{MAX_GR})", "All purchases", FMT_INR)
    build_kpi_card(ws_groc, 3, 4, 5, '="SELECTED ("&B4&") SPEND"', f'=IF(B4="All",SUM(F10:F{MAX_GR}),SUMIF(B10:B{MAX_GR},B4,F10:F{MAX_GR}))', "Filtered spend", FMT_INR)
    build_kpi_card(ws_groc, 5, 6, 5, "PURCHASE ENTRIES", f'=IF(B4="All",COUNTIF(F10:F{MAX_GR},">0"),COUNTIFS(B10:B{MAX_GR},B4,F10:F{MAX_GR},">0"))', "Paid items", FMT_INT)

    for idx, h in enumerate(["Date", "Month (Auto)", "Item Name (Saman)", "Quantity", "Unit (Auto)", "Total Price (₹)", "Rate / Unit (₹)", "Category (Auto)", "Notes / Brand"], 1):
        c = ws_groc.cell(9, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header

    for i, row in enumerate(groc_rows, 10):
        ws_groc.cell(i, 1, parse_dt(row.get("date")))
        ws_groc.cell(i, 3, row.get("item_name", ""))
        ws_groc.cell(i, 4, float(row.get("quantity", 0)))
        ws_groc.cell(i, 6, float(row.get("total_price", 0)))
        ws_groc.cell(i, 9, row.get("notes", ""))

    for r in range(10, MAX_GR + 1):
        is_z = (r % 2 == 1)
        ws_groc.cell(r, 2, f'=IF(A{r}="","",TEXT(A{r},"mmm-yyyy"))')
        ws_groc.cell(r, 5, f'=IF(C{r}="","",IFERROR(VLOOKUP(C{r},Lists!$H$2:$J$250,3,FALSE),""))')
        ws_groc.cell(r, 7, f'=IF(OR(D{r}="",F{r}="",D{r}=0),"",F{r}/D{r})')
        ws_groc.cell(r, 8, f'=IF(C{r}="","",IFERROR(VLOOKUP(C{r},Lists!$H$2:$J$250,2,FALSE),"Other"))')
        for ci in range(1, 10):
            cell = ws_groc.cell(r, ci)
            cell.border = b_cell
            is_auto = ci in (2, 5, 7, 8)
            cell.font = f_data_muted if is_auto else f_data
            cell.fill = fill_auto if is_auto else (fill_zebra if is_z else fill_white)
            if ci == 1:
                cell.alignment = al_center
                cell.number_format = FMT_DATE
            elif ci in (2, 5):
                cell.alignment = al_center
            elif ci == 4:
                cell.alignment = al_right
                cell.number_format = FMT_QTY
            elif ci == 6:
                cell.alignment = al_right
                cell.number_format = FMT_INR
            elif ci == 7:
                cell.alignment = al_right
                cell.number_format = FMT_INR_DEC
            else:
                cell.alignment = al_left

    for idx, w in enumerate([13, 13, 30, 10, 11, 15, 14, 21, 20], 1):
        ws_groc.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_groc, freeze_cell="A10")

    # TAB 5: GROCERY ITEM SUMMARY
    MAX_KIT = max(160, len(kitchen_items) + 30)
    ws_gsum.row_dimensions[2].height = 28
    ws_gsum.row_dimensions[8].height = 28
    ws_gsum.merge_cells("A2:I2")
    ws_gsum.cell(2, 1, "Month-wise Kitchen Item Consumption Summary").font = f_title
    ws_gsum.cell(4, 1, "Select Month Filter:").font = f_data_bold
    c_gs = ws_gsum.cell(4, 2, active_month)
    c_gs.font = f_filter_val
    c_gs.alignment = al_center
    c_gs.fill = fill_filter
    c_gs.border = b_filter

    for idx, h in enumerate(["Item Name (Saman)", "Category", "Unit", "Selected Month Qty", "Selected Month Spend (₹)", "Avg Rate / Unit (₹)", "All-Time Qty", "All-Time Spend (₹)", "Month Entries"], 1):
        c = ws_gsum.cell(8, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header

    for offset in range(MAX_KIT):
        r = 9 + offset
        lr = 2 + offset
        is_z = (r % 2 == 1)
        ws_gsum.cell(r, 1, f'=IF(Lists!H{lr}="","",Lists!H{lr})')
        ws_gsum.cell(r, 2, f'=IF(A{r}="","",Lists!I{lr})')
        ws_gsum.cell(r, 3, f'=IF(A{r}="","",Lists!J{lr})')
        ws_gsum.cell(r, 4, f'=IF(A{r}="","",IF($B$4="All",SUMIF(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$D$10:$D${MAX_GR}),SUMIFS(\'Grocery List\'!$D$10:$D${MAX_GR},\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$B$10:$B${MAX_GR},$B$4)))')
        ws_gsum.cell(r, 5, f'=IF(A{r}="","",IF($B$4="All",SUMIF(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$F$10:$F${MAX_GR}),SUMIFS(\'Grocery List\'!$F$10:$F${MAX_GR},\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$B$10:$B${MAX_GR},$B$4)))')
        ws_gsum.cell(r, 6, f'=IF(A{r}="","",IF(D{r}=0,0,IFERROR(E{r}/D{r},0)))')
        ws_gsum.cell(r, 7, f'=IF(A{r}="","",SUMIF(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$D$10:$D${MAX_GR}))')
        ws_gsum.cell(r, 8, f'=IF(A{r}="","",SUMIF(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$F$10:$F${MAX_GR}))')
        ws_gsum.cell(r, 9, f'=IF(A{r}="","",IF($B$4="All",COUNTIFS(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$F$10:$F${MAX_GR},">0"),COUNTIFS(\'Grocery List\'!$C$10:$C${MAX_GR},A{r},\'Grocery List\'!$B$10:$B${MAX_GR},$B$4,\'Grocery List\'!$F$10:$F${MAX_GR},">0")))')
        for ci in range(1, 10):
            cell = ws_gsum.cell(r, ci)
            cell.font = f_data_bold if ci in (1, 5) else f_data
            cell.fill = fill_zebra if is_z else fill_white
            cell.border = b_cell
            if ci in (1, 2):
                cell.alignment = al_left
            elif ci in (3, 9):
                cell.alignment = al_center
            elif ci in (4, 7):
                cell.alignment = al_right
                cell.number_format = FMT_QTY
            elif ci in (5, 8):
                cell.alignment = al_right
                cell.number_format = FMT_INR
            else:
                cell.alignment = al_right
                cell.number_format = FMT_INR_DEC

    for idx, w in enumerate([34, 22, 10, 17, 20, 16, 13, 17, 13], 1):
        ws_gsum.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_gsum, freeze_cell="A9")

    # TAB 6: MONTHLY BUDGET
    BUD_START = 9
    BUD_END = BUD_START + N_CATS - 1
    BUD_TOTAL = BUD_END + 1
    ws_bud.row_dimensions[2].height = 28
    ws_bud.row_dimensions[8].height = 26
    ws_bud.merge_cells("A2:H2")
    ws_bud.cell(2, 1, '=J2&" — Actual Expense & Budget Tracker"').font = f_title
    ws_bud.cell(2, 9, "Select Month:").font = f_data_bold
    ws_bud.merge_cells("J2:L2")
    c_ms = ws_bud.cell(2, 10, active_month)
    c_ms.font = f_filter_val
    c_ms.alignment = al_center
    style_range_border(ws_bud, 10, 2, 12, 2, border=b_filter, fill=fill_filter)

    build_kpi_card(ws_bud, 1, 2, 4, "MONTHLY SALARY", user_salary, "Fixed Monthly Income", FMT_INR, is_input=True)
    build_kpi_card(ws_bud, 3, 4, 4, "MONTHLY BUDGET LIMIT", user_budget_limit, f'="Category Sum: ₹"&TEXT(B{BUD_TOTAL},"#,##0")', FMT_INR, is_input=True)
    build_kpi_card(ws_bud, 5, 6, 4, '="ACTUAL SPENT ("&J2&")"', f'=SUMIF(\'Expense Log\'!$B$2:$B${MAX_EXP},$J$2,\'Expense Log\'!$F$2:$F${MAX_EXP})+SUMIF(\'Daily Kharcha\'!$B$10:$B${MAX_DK},$J$2,\'Daily Kharcha\'!$G$10:$G${MAX_DK})+SUMIF(\'Grocery List\'!$B$10:$B${MAX_GR},$J$2,\'Grocery List\'!$F$10:$F${MAX_GR})', "All 3 Sheets Combined", FMT_INR)
    build_kpi_card(ws_bud, 7, 8, 4, "REMAINING BUDGET", "=C5-E5", "Limit - Actual", FMT_INR)
    build_kpi_card(ws_bud, 9, 10, 4, "PROJECTED SAVINGS", "=A5-E5", "Salary - Actual", FMT_INR)
    build_kpi_card(ws_bud, 11, 12, 4, "BUDGET STATUS", '=IF(E5=0,"Ready to Track",IF(E5<=C5,"Under Limit","Over Limit"))', "Spend Health", num_fmt=None)

    for idx, h in enumerate(["Category", "Budget Limit (₹)", "Actual Spent (₹)", "Remaining (₹)", "% Used", "Status"], 1):
        c = ws_bud.cell(8, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header

    for i, cat in enumerate(exp_categories):
        r = BUD_START + i
        is_z = (r % 2 == 1)
        ws_bud.cell(r, 1, f"=Lists!A{i+2}")
        ws_bud.cell(r, 2, cat_limits.get(cat, 0))
        ws_bud.cell(r, 3, f'=SUMIFS(\'Expense Log\'!$F$2:$F${MAX_EXP},\'Expense Log\'!$B$2:$B${MAX_EXP},$J$2,\'Expense Log\'!$C$2:$C${MAX_EXP},A{r})+SUMIFS(\'Daily Kharcha\'!$G$10:$G${MAX_DK},\'Daily Kharcha\'!$B$10:$B${MAX_DK},$J$2,\'Daily Kharcha\'!$D$10:$D${MAX_DK},A{r})+IF(A{r}="Groceries & Food",SUMIF(\'Grocery List\'!$B$10:$B${MAX_GR},$J$2,\'Grocery List\'!$F$10:$F${MAX_GR}),0)')
        ws_bud.cell(r, 4, f"=B{r}-C{r}")
        ws_bud.cell(r, 5, f"=IF(B{r}=0,IF(C{r}>0,1,0),IFERROR(C{r}/B{r},0))")
        ws_bud.cell(r, 6, f'=IF(C{r}=0,"Not Spent",IF(C{r}<=B{r},"Within Limit","Over Limit"))')
        for ci in range(1, 7):
            cell = ws_bud.cell(r, ci)
            cell.border = b_cell
            cell.font = f_data_bold if ci in (1, 6) else f_data
            cell.fill = fill_input if ci == 2 else (fill_zebra if is_z else fill_white)
            if ci in (2, 3, 4):
                cell.alignment = al_right
                cell.number_format = FMT_INR
            elif ci == 5:
                cell.alignment = al_right
                cell.number_format = FMT_PCT
            elif ci == 6:
                cell.alignment = al_center
            else:
                cell.alignment = al_left

    ws_bud.cell(BUD_TOTAL, 1, "Total Category Budget").alignment = al_left
    ws_bud.cell(BUD_TOTAL, 2, f"=SUM(B{BUD_START}:B{BUD_END})").number_format = FMT_INR
    ws_bud.cell(BUD_TOTAL, 3, f"=SUM(C{BUD_START}:C{BUD_END})").number_format = FMT_INR
    ws_bud.cell(BUD_TOTAL, 4, f"=SUM(D{BUD_START}:D{BUD_END})").number_format = FMT_INR
    ws_bud.cell(BUD_TOTAL, 5, f"=IFERROR(C{BUD_TOTAL}/B{BUD_TOTAL},0)").number_format = FMT_PCT
    ws_bud.cell(BUD_TOTAL, 6, f'=IF(C{BUD_TOTAL}=0,"Not Spent",IF(C{BUD_TOTAL}<=B{BUD_TOTAL},"Within Limit","Over Limit"))').alignment = al_center
    for ci in range(1, 7):
        ws_bud.cell(BUD_TOTAL, ci).font = f_total
        ws_bud.cell(BUD_TOTAL, ci).fill = fill_total
        ws_bud.cell(BUD_TOTAL, ci).border = b_total

    for idx, w in enumerate([23, 15, 15, 14, 10, 14, 3, 13, 15, 15, 14, 15], 1):
        ws_bud.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_bud, freeze_cell="A9", show_gridlines=False)

    # TAB 7: LEN-DEN
    MAX_LD = max(500, len(ld_rows) + 100)
    ws_ld.row_dimensions[1].height = 28
    for idx, h in enumerate(["Date", "Person Name", "Type", "Amount (₹)", "Payment Mode", "Expected Return Date", "Notes"], 1):
        c = ws_ld.cell(1, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header
    for idx, h in enumerate(["Person Name", "Total Diya (₹)", "Wapas Mila (₹)", "Total Liya (₹)", "Wapas Diya (₹)", "Net Balance (₹)", "Status"], 9):
        c = ws_ld.cell(1, idx, h)
        c.font = f_tbl_hdr
        c.fill = fill_subhdr
        c.alignment = al_center
        c.border = b_header

    for i, row in enumerate(ld_rows, 2):
        ws_ld.cell(i, 1, parse_dt(row.get("date")))
        ws_ld.cell(i, 2, row.get("person_name", ""))
        ws_ld.cell(i, 3, row.get("type", "Diya (Given)"))
        ws_ld.cell(i, 4, float(row.get("amount", 0)))
        ws_ld.cell(i, 5, row.get("payment_mode", "UPI"))
        ws_ld.cell(i, 6, parse_dt(row.get("expected_return_date")))
        ws_ld.cell(i, 7, row.get("notes", ""))

    for r in range(2, MAX_LD + 1):
        is_z = (r % 2 == 1)
        for ci in range(1, 8):
            cell = ws_ld.cell(r, ci)
            cell.font = f_data
            cell.fill = fill_zebra if is_z else fill_white
            cell.border = b_cell
            if ci in (1, 6):
                cell.alignment = al_center
                cell.number_format = FMT_DATE
            elif ci == 4:
                cell.alignment = al_right
                cell.number_format = FMT_INR
            elif ci == 5:
                cell.alignment = al_center
            else:
                cell.alignment = al_left

    unique_people = list(dict.fromkeys([str(r.get("person_name", "")).strip() for r in ld_rows if str(r.get("person_name", "")).strip()]))
    for idx, person in enumerate(unique_people, 2):
        ws_ld.cell(idx, 9, person)

    for r in range(2, 51):
        is_z = (r % 2 == 1)
        ws_ld.cell(r, 10, f'=IF(I{r}="","",SUMIFS($D$2:$D${MAX_LD},$B$2:$B${MAX_LD},I{r},$C$2:$C${MAX_LD},"Diya (Given)"))')
        ws_ld.cell(r, 11, f'=IF(I{r}="","",SUMIFS($D$2:$D${MAX_LD},$B$2:$B${MAX_LD},I{r},$C$2:$C${MAX_LD},"Wapas Mila (Received Back)"))')
        ws_ld.cell(r, 12, f'=IF(I{r}="","",SUMIFS($D$2:$D${MAX_LD},$B$2:$B${MAX_LD},I{r},$C$2:$C${MAX_LD},"Liya (Borrowed)"))')
        ws_ld.cell(r, 13, f'=IF(I{r}="","",SUMIFS($D$2:$D${MAX_LD},$B$2:$B${MAX_LD},I{r},$C$2:$C${MAX_LD},"Wapas Diya (Paid Back)"))')
        ws_ld.cell(r, 14, f'=IF(I{r}="","",(J{r}-K{r})-(L{r}-M{r}))')
        ws_ld.cell(r, 15, f'=IF(I{r}="","",IF(N{r}>0,"Lena Hai",IF(N{r}<0,"Dena Hai","Settled")))')
        for ci in range(9, 16):
            cell = ws_ld.cell(r, ci)
            cell.border = b_cell
            cell.font = f_data_bold if ci in (9, 14, 15) else f_data
            cell.fill = fill_zebra if is_z else fill_white
            if ci == 9:
                cell.alignment = al_left
            elif ci == 15:
                cell.alignment = al_center
            else:
                cell.alignment = al_right
                cell.number_format = FMT_INR

    ws_ld.cell(51, 9, "Total Summary").alignment = al_left
    for ci, col_ltr in zip(range(10, 15), ["J", "K", "L", "M", "N"]):
        c = ws_ld.cell(51, ci, f"=SUM({col_ltr}2:{col_ltr}50)")
        c.number_format = FMT_INR
        c.alignment = al_right
    ws_ld.cell(51, 15, '=IF(N51>0,"Net Lena Hai",IF(N51<0,"Net Dena Hai","Settled"))').alignment = al_center
    for ci in range(9, 16):
        ws_ld.cell(51, ci).font = f_total
        ws_ld.cell(51, ci).fill = fill_total
        ws_ld.cell(51, ci).border = b_total

    for idx, w in enumerate([13, 22, 24, 14, 15, 19, 34, 3, 22, 14, 15, 14, 15, 15, 13], 1):
        ws_ld.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_ld, freeze_cell="A2")

    # TAB 1: DASHBOARD
    CAT_START = 12
    CAT_END = CAT_START + N_CATS - 1
    CAT_TOTAL = CAT_END + 1
    MON_TITLE = CAT_TOTAL + 2
    MON_HDR = MON_TITLE + 1
    MON_START = MON_HDR + 1
    MON_END = MON_START + len(month_only_list) - 1
    MON_TOTAL = MON_END + 1
    UDH_TITLE = MON_TOTAL + 2
    UDH_HDR = UDH_TITLE + 1
    UDH_START = UDH_HDR + 1
    UDH_END = UDH_START + 11
    UDH_TOTAL = UDH_END + 1

    ws_dash.row_dimensions[2].height = 30
    ws_dash.row_dimensions[4].height = 25
    ws_dash.row_dimensions[11].height = 26
    ws_dash.merge_cells("B2:M2")
    ws_dash.cell(2, 2, "Personal Expense & Len-Den (Udhar) Dashboard").font = f_title
    ws_dash.cell(4, 2, "Select Month Filter:").font = f_data_bold
    c_dm = ws_dash.cell(4, 3, "All")
    c_dm.font = f_filter_val
    c_dm.alignment = al_center
    c_dm.fill = fill_filter
    c_dm.border = b_filter

    build_kpi_card(ws_dash, 2, 3, 6, "TOTAL EXPENSES (ALL TIME)", f"=SUM('Expense Log'!$F$2:$F${MAX_EXP})+SUM('Daily Kharcha'!$G$10:$G${MAX_DK})+SUM('Grocery List'!$F$10:$F${MAX_GR})", "All 3 Expense Sheets", FMT_INR)
    build_kpi_card(ws_dash, 4, 5, 6, '=IF($C$4="All","ALL MONTHS EXPENSES","SELECTED MONTH EXPENSES")', f'=IF($C$4="All",SUM(\'Expense Log\'!$F$2:$F${MAX_EXP})+SUM(\'Daily Kharcha\'!$G$10:$G${MAX_DK})+SUM(\'Grocery List\'!$F$10:$F${MAX_GR}),SUMIF(\'Expense Log\'!$B$2:$B${MAX_EXP},$C$4,\'Expense Log\'!$F$2:$F${MAX_EXP})+SUMIF(\'Daily Kharcha\'!$B$10:$B${MAX_DK},$C$4,\'Daily Kharcha\'!$G$10:$G${MAX_DK})+SUMIF(\'Grocery List\'!$B$10:$B${MAX_GR},$C$4,\'Grocery List\'!$F$10:$F${MAX_GR}))', '=IF($C$4="All","All months combined","Selected: "&$C$4)', FMT_INR)
    build_kpi_card(ws_dash, 6, 7, 6, "TOTAL GIVEN (DIYA)", f'=SUMIF(\'Len-Den\'!$C$2:$C${MAX_LD},"Diya (Given)",\'Len-Den\'!$D$2:$D${MAX_LD})', "Money lent out", FMT_INR)
    build_kpi_card(ws_dash, 8, 9, 6, "TOTAL RECEIVED (WAPAS MILA)", f'=SUMIF(\'Len-Den\'!$C$2:$C${MAX_LD},"Wapas Mila (Received Back)",\'Len-Den\'!$D$2:$D${MAX_LD})', "Money recovered", FMT_INR)
    build_kpi_card(ws_dash, 10, 11, 6, "NET TO RECEIVE (LENA HAI)", '=SUMIF(\'Len-Den\'!$N$2:$N$50,">0")', "Pending to collect", FMT_INR)
    build_kpi_card(ws_dash, 12, 13, 6, "NET TO PAY (DENA HAI)", '=ABS(SUMIF(\'Len-Den\'!$N$2:$N$50,"<0"))', "Pending to pay back", FMT_INR)

    ws_dash.merge_cells("B10:E10")
    ws_dash.cell(10, 2, "Category-wise Expense Breakdown").font = f_sec_hdr
    for ci, h in zip(range(2, 6), ["Category", "Total Spent (₹)", "% of Total", "Paid Entries"]):
        c = ws_dash.cell(11, ci, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header

    for i, cat in enumerate(exp_categories):
        r = CAT_START + i
        is_z = (r % 2 == 1)
        ws_dash.cell(r, 2, f"=Lists!A{i+2}")
        ws_dash.cell(r, 3, f'=IF($C$4="All",SUMIF(\'Expense Log\'!$C$2:$C${MAX_EXP},$B{r},\'Expense Log\'!$F$2:$F${MAX_EXP})+SUMIF(\'Daily Kharcha\'!$D$10:$D${MAX_DK},$B{r},\'Daily Kharcha\'!$G$10:$G${MAX_DK})+IF($B{r}="Groceries & Food",SUM(\'Grocery List\'!$F$10:$F${MAX_GR}),0),SUMIFS(\'Expense Log\'!$F$2:$F${MAX_EXP},\'Expense Log\'!$B$2:$B${MAX_EXP},$C$4,\'Expense Log\'!$C$2:$C${MAX_EXP},$B{r})+SUMIFS(\'Daily Kharcha\'!$G$10:$G${MAX_DK},\'Daily Kharcha\'!$B$10:$B${MAX_DK},$C$4,\'Daily Kharcha\'!$D$10:$D${MAX_DK},$B{r})+IF($B{r}="Groceries & Food",SUMIF(\'Grocery List\'!$B$10:$B${MAX_GR},$C$4,\'Grocery List\'!$F$10:$F${MAX_GR}),0))')
        ws_dash.cell(r, 4, f"=IFERROR(C{r}/$C${CAT_TOTAL},0)")
        ws_dash.cell(r, 5, f'=IF($C$4="All",COUNTIFS(\'Expense Log\'!$C$2:$C${MAX_EXP},$B{r},\'Expense Log\'!$F$2:$F${MAX_EXP},">0")+COUNTIFS(\'Daily Kharcha\'!$D$10:$D${MAX_DK},$B{r},\'Daily Kharcha\'!$G$10:$G${MAX_DK},">0")+IF($B{r}="Groceries & Food",COUNTIF(\'Grocery List\'!$F$10:$F${MAX_GR},">0"),0),COUNTIFS(\'Expense Log\'!$B$2:$B${MAX_EXP},$C$4,\'Expense Log\'!$C$2:$C${MAX_EXP},$B{r},\'Expense Log\'!$F$2:$F${MAX_EXP},">0")+COUNTIFS(\'Daily Kharcha\'!$B$10:$B${MAX_DK},$C$4,\'Daily Kharcha\'!$D$10:$D${MAX_DK},$B{r},\'Daily Kharcha\'!$G$10:$G${MAX_DK},">0")+IF($B{r}="Groceries & Food",COUNTIFS(\'Grocery List\'!$B$10:$B${MAX_GR},$C$4,\'Grocery List\'!$F$10:$F${MAX_GR},">0"),0))')
        for ci in range(2, 6):
            cell = ws_dash.cell(r, ci)
            cell.font = f_data_bold if ci == 2 else f_data
            cell.fill = fill_zebra if is_z else fill_white
            cell.border = b_cell
            if ci == 2:
                cell.alignment = al_left
            elif ci == 3:
                cell.alignment = al_right
                cell.number_format = FMT_INR
            elif ci == 4:
                cell.alignment = al_right
                cell.number_format = FMT_PCT
            else:
                cell.alignment = al_center
                cell.number_format = FMT_INT

    ws_dash.cell(CAT_TOTAL, 2, "Total").alignment = al_left
    ws_dash.cell(CAT_TOTAL, 3, f"=SUM(C{CAT_START}:C{CAT_END})").number_format = FMT_INR
    ws_dash.cell(CAT_TOTAL, 4, f"=IF(C{CAT_TOTAL}>0,SUM(D{CAT_START}:D{CAT_END}),0)").number_format = FMT_PCT
    ws_dash.cell(CAT_TOTAL, 5, f"=SUM(E{CAT_START}:E{CAT_END})").number_format = FMT_INT
    for ci in range(2, 6):
        ws_dash.cell(CAT_TOTAL, ci).font = f_total
        ws_dash.cell(CAT_TOTAL, ci).fill = fill_total
        ws_dash.cell(CAT_TOTAL, ci).border = b_total

    # Monthly Expense Summary
    ws_dash.merge_cells(start_row=MON_TITLE, start_column=2, end_row=MON_TITLE, end_column=5)
    ws_dash.cell(MON_TITLE, 2, "Monthly Expense Summary").font = f_sec_hdr
    for ci, h in zip(range(2, 6), ["Month", "Total Spend (₹)", "% of Total", "Paid Entries"]):
        c = ws_dash.cell(MON_HDR, ci, h)
        c.font = f_tbl_hdr
        c.fill = fill_hdr
        c.alignment = al_center
        c.border = b_header
    for i, m in enumerate(month_only_list):
        r = MON_START + i
        is_z = (r % 2 == 1)
        ws_dash.cell(r, 2, m)
        ws_dash.cell(r, 3, f'=SUMIF(\'Expense Log\'!$B$2:$B${MAX_EXP},B{r},\'Expense Log\'!$F$2:$F${MAX_EXP})+SUMIF(\'Daily Kharcha\'!$B$10:$B${MAX_DK},B{r},\'Daily Kharcha\'!$G$10:$G${MAX_DK})+SUMIF(\'Grocery List\'!$B$10:$B${MAX_GR},B{r},\'Grocery List\'!$F$10:$F${MAX_GR})')
        ws_dash.cell(r, 4, f"=IFERROR(C{r}/$C${MON_TOTAL},0)")
        ws_dash.cell(r, 5, f'=COUNTIFS(\'Expense Log\'!$B$2:$B${MAX_EXP},B{r},\'Expense Log\'!$F$2:$F${MAX_EXP},">0")+COUNTIFS(\'Daily Kharcha\'!$B$10:$B${MAX_DK},B{r},\'Daily Kharcha\'!$G$10:$G${MAX_DK},">0")+COUNTIFS(\'Grocery List\'!$B$10:$B${MAX_GR},B{r},\'Grocery List\'!$F$10:$F${MAX_GR},">0")')
        for ci in range(2, 6):
            cell = ws_dash.cell(r, ci)
            cell.font = f_data_bold if ci == 2 else f_data
            cell.fill = fill_zebra if is_z else fill_white
            cell.border = b_cell
            if ci == 2:
                cell.alignment = al_center
            elif ci == 3:
                cell.alignment = al_right
                cell.number_format = FMT_INR
            elif ci == 4:
                cell.alignment = al_right
                cell.number_format = FMT_PCT
            else:
                cell.alignment = al_center
                cell.number_format = FMT_INT
    ws_dash.cell(MON_TOTAL, 2, "Total").alignment = al_center
    ws_dash.cell(MON_TOTAL, 3, f"=SUM(C{MON_START}:C{MON_END})").number_format = FMT_INR
    ws_dash.cell(MON_TOTAL, 4, f"=IF(C{MON_TOTAL}>0,SUM(D{MON_START}:D{MON_END}),0)").number_format = FMT_PCT
    ws_dash.cell(MON_TOTAL, 5, f"=SUM(E{MON_START}:E{MON_END})").number_format = FMT_INT
    for ci in range(2, 6):
        ws_dash.cell(MON_TOTAL, ci).font = f_total
        ws_dash.cell(MON_TOTAL, ci).fill = fill_total
        ws_dash.cell(MON_TOTAL, ci).border = b_total

    # Udhar Summary
    ws_dash.merge_cells(start_row=UDH_TITLE, start_column=2, end_row=UDH_TITLE, end_column=6)
    ws_dash.cell(UDH_TITLE, 2, "Udhar / Len-Den Pending Summary").font = f_sec_hdr
    for ci, h in zip(range(2, 7), ["Person Name", "Total Diya (₹)", "Wapas Mila (₹)", "Net Balance (₹)", "Status"]):
        c = ws_dash.cell(UDH_HDR, ci, h)
        c.font = f_tbl_hdr
        c.fill = fill_subhdr
        c.alignment = al_center
        c.border = b_header
    for i in range(12):
        r = UDH_START + i
        lr = 2 + i
        is_z = (r % 2 == 1)
        ws_dash.cell(r, 2, f'=IF(\'Len-Den\'!I{lr}="","",\'Len-Den\'!I{lr})')
        ws_dash.cell(r, 3, f'=IF(B{r}="","",\'Len-Den\'!J{lr})')
        ws_dash.cell(r, 4, f'=IF(B{r}="","",\'Len-Den\'!K{lr})')
        ws_dash.cell(r, 5, f'=IF(B{r}="","",\'Len-Den\'!N{lr})')
        ws_dash.cell(r, 6, f'=IF(B{r}="","",\'Len-Den\'!O{lr})')
        for ci in range(2, 7):
            cell = ws_dash.cell(r, ci)
            cell.font = f_data_bold if ci in (2, 5, 6) else f_data
            cell.fill = fill_zebra if is_z else fill_white
            cell.border = b_cell
            if ci == 2:
                cell.alignment = al_left
            elif ci == 6:
                cell.alignment = al_center
            else:
                cell.alignment = al_right
                cell.number_format = FMT_INR
    ws_dash.cell(UDH_TOTAL, 2, "Total Summary").alignment = al_left
    ws_dash.cell(UDH_TOTAL, 3, "=SUM('Len-Den'!J2:J50)").number_format = FMT_INR
    ws_dash.cell(UDH_TOTAL, 4, "=SUM('Len-Den'!K2:K50)").number_format = FMT_INR
    ws_dash.cell(UDH_TOTAL, 5, "=SUM('Len-Den'!N2:N50)").number_format = FMT_INR
    ws_dash.cell(UDH_TOTAL, 6, f'=IF(E{UDH_TOTAL}>0,"Net Lena Hai",IF(E{UDH_TOTAL}<0,"Net Dena Hai","Settled"))').alignment = al_center
    for ci in range(2, 7):
        ws_dash.cell(UDH_TOTAL, ci).font = f_total
        ws_dash.cell(UDH_TOTAL, ci).fill = fill_total
        ws_dash.cell(UDH_TOTAL, ci).border = b_total

    ch1 = DoughnutChart()
    ch1.title = "Expense Breakdown by Category (₹)"
    ch1.style = 10
    ch1.holeSize = 55
    ch1.add_data(Reference(ws_dash, min_col=3, min_row=11, max_row=CAT_END), titles_from_data=True)
    ch1.set_categories(Reference(ws_dash, min_col=2, min_row=CAT_START, max_row=CAT_END))
    ch1.width = 19.5
    ch1.height = 11.5
    ws_dash.add_chart(ch1, "G10")

    ch2 = BarChart()
    ch2.type = "col"
    ch2.title = "Monthly Spending Trend (₹)"
    ch2.style = 10
    ch2.add_data(Reference(ws_dash, min_col=3, min_row=MON_HDR, max_row=MON_END), titles_from_data=True)
    ch2.set_categories(Reference(ws_dash, min_col=2, min_row=MON_START, max_row=MON_END))
    ch2.legend = None
    ch2.width = 19.5
    ch2.height = 10.0
    ws_dash.add_chart(ch2, f"G{MON_TITLE}")

    for idx, w in enumerate([3, 27, 16, 14, 14, 14, 14, 13, 13, 13, 13, 13, 13], 1):
        ws_dash.column_dimensions[get_column_letter(idx)].width = w
    setup_sheet_view(ws_dash, freeze_cell=None, show_gridlines=False)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), f"Personal_Expense_Udhar_Report_{ts}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

"""Publish one self-contained workbook per evaluation run."""

import json
from os import link
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from textwrap import wrap

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins
from openpyxl.workbook.properties import CalcProperties

REPORTS_DIR = Path(__file__).resolve().parents[2] / "AI eval results"
LEGACY_REPORTS_DIR = REPORTS_DIR.with_name("eval_reports")
NUMBERED_REPORT = re.compile(r"latest-([1-9][0-9]*)\.xlsx")
EVIDENCE_CELL_SIZE = 30_000

STATUS = {
    "PASS": ("E1F3E8", "145B38"),
    "FAIL": ("FBE5E5", "9C2424"),
}
FONT = "Helvetica Neue"
INK = "233B50"
HEADER_ROW = 5


def _json_display(value):
    if isinstance(value, (list, dict, tuple)):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    if isinstance(value, str):
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", value)
        if len(value) > 2100:
            value = value[:2025] + "\n[Full record in the Evidence tab]"
    return value


def _put(sheet, row, column, value):
    cell = sheet.cell(row, column, _json_display(value))
    if isinstance(cell.value, str):
        # Preserve literal user/provider text, including equal signs and Excel error strings.
        cell.data_type = "s"
    cell.font = Font(name=FONT, size=10, color=INK)
    cell.alignment = Alignment(
        vertical="center", wrap_text=True,
        horizontal="right" if type(value) in (int, float) else "left",
    )
    return cell


def _table(workbook, name, title, columns, rows, *, status_col=None, decimals=(), dashboard=False):
    sheet = workbook.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    if dashboard:
        sheet.sheet_properties.tabColor = INK
    sheet.column_dimensions["A"].width = 2.83
    sheet.sheet_format.defaultRowHeight = 14
    _put(sheet, 2, 2, title).font = Font(name=FONT, size=14, color=INK, bold=True)
    _put(sheet, 3, 2, name)
    sheet.row_dimensions[2].height = 21
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_margins = PageMargins(left=.25, right=.25, top=.25, bottom=.25)
    for column, (label, width) in enumerate(columns, 2):
        letter = get_column_letter(column)
        sheet.column_dimensions[letter].width = width
        sheet.cell(2, column).border = Border(bottom=Side(style="thin", color="BDD0DB"))
        header = _put(sheet, HEADER_ROW, column, label)
        header.fill = PatternFill("solid", fgColor="F2F2F2")
        header.font = Font(name=FONT, size=10, color=INK, bold=True)
        header.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    _put(sheet, HEADER_ROW, 1, "x").font = Font(name=FONT, size=10, color="B8C1C8")
    for row, values in enumerate(rows, HEADER_ROW + 1):
        line_count = 1
        for column, (value, (_, width)) in enumerate(zip(values, columns, strict=True), 2):
            cell = _put(sheet, row, column, value)
            if type(value) in (float, int):
                cell.number_format = "0.00" if column - 2 in decimals else "#,##0"
            if column - 2 == status_col:
                color, ink = STATUS[value]
                cell.fill = PatternFill("solid", fgColor=color)
                cell.font = Font(name=FONT, size=10, color=ink, bold=True)
            if isinstance(cell.value, str):
                lines = sum(max(1, len(wrap(line, width=max(8, round(width * 0.92)))))
                            for line in cell.value.splitlines())
                line_count = max(line_count, lines)
        sheet.row_dimensions[row].height = min(315, max(14, line_count * 13 + 3))
    if not dashboard:
        last_column = get_column_letter(len(columns) + 1)
        sheet.auto_filter.ref = f"B{HEADER_ROW}:{last_column}{sheet.max_row}"
        sheet.freeze_panes = f"C{HEADER_ROW + 1}"
        sheet.print_title_rows = f"1:{HEADER_ROW}"
    return sheet


def _answer_text(value):
    if not isinstance(value, dict):
        return value
    lines = [value.get('title'), value.get('text')]
    lines.extend(claim.get('text') for claim in value.get('claims', []))
    lines.extend(value.get('warnings', []))
    lines.extend(value.get('open_questions', []))
    if value.get('kind') == 'write_result':
        lines.extend(json.dumps(item.get('result', item), ensure_ascii=False)
                     for item in value.get('outcomes', []))
    return '\n'.join(line for line in lines if isinstance(line, str) and line) or value


def write_report(manifest, events, output_dir: Path = REPORTS_DIR) -> Path:
    outcomes = {event['case_id']: event for event in events if event.get('type') == 'case'}
    steps = {}
    for event in events:
        if event.get('type') == 'step':
            steps.setdefault(event['case_id'], []).append(event)
    rows = []
    for case in manifest['cases']:
        case_id = case['case_id']
        result = outcomes.get(case_id, {})
        status = 'PASS' if result.get('status') == 'PASS' else 'FAIL'
        turns = result.get('turns') or steps.get(case_id, [])
        actual = result.get('actual')
        if actual is None:
            actual = [turn.get('response') for turn in turns if turn.get('response') is not None]
        actual = _answer_text(actual)
        reason = result.get('reason') or ('Expected outcome observed.' if status == 'PASS'
                                         else 'No completed result; case was not run or was interrupted.')
        prompts = '\n\n'.join(step['text'] for step in case.get('steps', []) if step['op'] == 'message')
        rows.append((case_id, status, prompts, case.get('expected', {}).get('semantic'), actual, reason))
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.calculation = CalcProperties(calcMode='auto', iterate=False)
    workbook._named_styles[0].font = Font(name=FONT, size=10)
    sheet = _table(workbook, 'Results', 'AI evaluation results',
                   [('Case', 10), ('Result', 12), ('Question', 48), ('Expected outcome', 48),
                    ('Actual response', 64), ('Reason', 48)], rows, status_col=1)
    passed = sum(row[1] == 'PASS' for row in rows)
    _put(sheet, 3, 2, f"{passed} PASS / {len(rows)-passed} FAIL")
    _put(sheet, 3, 4, manifest.get('mode'))
    _put(sheet, 3, 5, 'Run: ' + manifest['run_id'])
    sheet.merge_cells('E3:G3')
    sheet.row_dimensions[3].height = 30
    _add_evidence(workbook, manifest, events)
    workbook['Evidence'].sheet_state = 'hidden'

    output_dir.mkdir(parents=True, exist_ok=True)
    folders = [output_dir]
    if output_dir == REPORTS_DIR and LEGACY_REPORTS_DIR.is_dir():
        folders.append(LEGACY_REPORTS_DIR)
    used = (NUMBERED_REPORT.fullmatch(path.name) for folder in folders for path in folder.iterdir() if path.is_file())
    index = max((int(match[1]) for match in used if match), default=0) + 1
    with NamedTemporaryFile(dir=output_dir, suffix=".tmp", delete=False) as tempfile:
        temporary = Path(tempfile.name)
    try:
        workbook.save(temporary)
        while True:
            destination = output_dir / f"latest-{index}.xlsx"
            try:
                link(temporary, destination)
            except FileExistsError:
                index += 1
            else:
                break
    finally:
        temporary.unlink(missing_ok=True)
        workbook.close()
    return destination


def _add_evidence(workbook, manifest, events):
    """Keep complete, reconstructable JSON inside the workbook's cell limits."""
    columns = [("Record", 12), ("Type", 15), ("Part", 10), ("JSON data", 100)]
    sheet = _table(workbook, "Evidence", "Complete run evidence", columns, [])
    _put(sheet, 3, 2, "Join the JSON parts for each record in part order.")
    row = HEADER_ROW + 1
    for record_id, record in enumerate([{"type": "manifest", **manifest}, *events]):
        payload = json.dumps(record, ensure_ascii=True)
        for part, start in enumerate(range(0, len(payload), EVIDENCE_CELL_SIZE), 1):
            _put(sheet, row, 2, record_id)
            _put(sheet, row, 3, record["type"])
            _put(sheet, row, 4, part)
            cell = sheet.cell(row, 5, payload[start:start + EVIDENCE_CELL_SIZE])
            cell.data_type = "s"
            row += 1
    sheet.auto_filter.ref = f"B{HEADER_ROW}:E{row - 1}"

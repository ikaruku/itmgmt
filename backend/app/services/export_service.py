"""Native .xlsx workbook builder (OOXML SpreadsheetML) using only Python stdlib."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import io
import re
from xml.sax.saxutils import escape
import zipfile

from app.models import Activity, ActivityStatus, Project, WorkStatus

XLSX_MEDIA_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

ACTIVITY_STATUS_LABELS = {
    ActivityStatus.started: 'Started',
    ActivityStatus.in_progress: 'In Progress',
    ActivityStatus.solved: 'Solved',
}

PROJECT_STATUS_LABELS = {
    WorkStatus.accepted: 'Accepted',
    WorkStatus.started: 'Started',
    WorkStatus.in_progress: 'In Progress',
    WorkStatus.completed: 'Completed',
    WorkStatus.cancelled: 'Cancelled',
}

PRIORITY_LABELS = {'low': 'Low', 'medium': 'Medium', 'high': 'High'}

# Phase color palette matching global.css (fg text, solid bar fill, soft badge fill)
PHASE_PALETTE = [
    ('teal', 'FF0D9488', 'FF0D9488', 'FFE6F7F5'),
    ('amber', 'FFD97706', 'FFF59E0B', 'FFFEF8EC'),
    ('blue', 'FF0284C7', 'FF0EA5E9', 'FFEEF8FF'),
    ('pink', 'FFDB2777', 'FFEC4899', 'FFFDF2F8'),
    ('purple', 'FF7C3AED', 'FF8B5CF6', 'FFF5F3FF'),
    ('green', 'FF16A34A', 'FF20B573', 'FFEAFAF1'),
]
PHASE_NAMES = [p[0] for p in PHASE_PALETTE]

_INVALID_SHEET_CHARS = re.compile(r'[\[\]\*\?/\\:]')
_DAY_INITIALS = ('S', 'M', 'T', 'W', 'T', 'F', 'S')  # indexed by (weekday + 1) % 7


def _col_letter(index: int) -> str:
    """Convert 1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    letters = []
    while index > 0:
        index, rem = divmod(index - 1, 26)
        letters.append(chr(65 + rem))
    return ''.join(reversed(letters))


def _xml_text(value: object) -> str:
    """Escape XML special characters and strip control chars disallowed in XML 1.0."""
    raw = '' if value is None else str(value)
    cleaned = ''.join(ch for ch in raw if ch in ('\t', '\n', '\r') or ord(ch) >= 32)
    return escape(cleaned)


def _clean_sheet_name(name: str) -> str:
    cleaned = _INVALID_SHEET_CHARS.sub(' ', name).strip() or 'Sheet'
    return cleaned[:31]


def _cell_xml(ref: str, value: object, style: int) -> str:
    if value is None or value == '':
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}" t="n" s="{style}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{_xml_text(value)}</t></is></c>'


def _build_styles() -> tuple[str, dict[str, int]]:
    """Build xl/styles.xml and return (xml_string, style_id_map)."""
    # Fonts: 0=normal, 1=bold, 2=title 14pt, 3=muted bold 9pt, 4=today bold, 5..10=phase bold, 11..16=phase task
    fonts = [
        '<font><sz val="11"/><color rgb="FF1E293B"/><name val="Calibri"/></font>',
        '<font><b/><sz val="11"/><color rgb="FF1E293B"/><name val="Calibri"/></font>',
        '<font><b/><sz val="14"/><color rgb="FF1E293B"/><name val="Calibri"/></font>',
        '<font><b/><sz val="9"/><color rgb="FF64748B"/><name val="Calibri"/></font>',
        '<font><b/><sz val="10"/><color rgb="FF199E63"/><name val="Calibri"/></font>',
    ]
    for _, fg, _, _ in PHASE_PALETTE:
        fonts.append(f'<font><b/><sz val="11"/><color rgb="{fg}"/><name val="Calibri"/></font>')
    for _, fg, _, _ in PHASE_PALETTE:
        fonts.append(f'<font><sz val="10"/><color rgb="{fg}"/><name val="Calibri"/></font>')

    # Fills: 0=none, 1=gray125, 2=header mint, 3=light slate, 4=today soft, 5..10=gantt bars, 11..16=badges, 17=cancelled
    fills = [
        '<fill><patternFill patternType="none"/></fill>',
        '<fill><patternFill patternType="gray125"/></fill>',
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE6F5EE"/></patternFill></fill>',
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>',
        '<fill><patternFill patternType="solid"><fgColor rgb="FFEAF9F0"/></patternFill></fill>',
    ]
    for _, _, bar, _ in PHASE_PALETTE:
        fills.append(f'<fill><patternFill patternType="solid"><fgColor rgb="{bar}"/></patternFill></fill>')
    for _, _, _, badge in PHASE_PALETTE:
        fills.append(f'<fill><patternFill patternType="solid"><fgColor rgb="{badge}"/></patternFill></fill>')
    fills.append('<fill><patternFill patternType="solid"><fgColor rgb="FFCBD5E1"/></patternFill></fill>')

    # Borders: 0=none, 1=bottom, 2=all thin, 3=bar separator (white top/bottom), 4=top divider, 5=today vcell
    borders = [
        '<border><left/><right/><top/><bottom/><diagonal/></border>',
        '<border><left/><right/><top/><bottom style="thin"><color rgb="FFCBD5E1"/></bottom><diagonal/></border>',
        '<border>'
        '<left style="thin"><color rgb="FFE2E8F0"/></left>'
        '<right style="thin"><color rgb="FFE2E8F0"/></right>'
        '<top style="thin"><color rgb="FFE2E8F0"/></top>'
        '<bottom style="thin"><color rgb="FFE2E8F0"/></bottom>'
        '<diagonal/></border>',
        '<border><left/><right/>'
        '<top style="medium"><color rgb="FFFFFFFF"/></top>'
        '<bottom style="medium"><color rgb="FFFFFFFF"/></bottom>'
        '<diagonal/></border>',
        '<border><left/><right/>'
        '<top style="thin"><color rgb="FFE2E8F0"/></top>'
        '<bottom/><diagonal/></border>',
        '<border>'
        '<left style="thin"><color rgb="FF20B573"/></left>'
        '<right style="thin"><color rgb="FFE2E8F0"/></right>'
        '<top/><bottom/><diagonal/></border>',
    ]

    xfs: list[str] = []
    styles: dict[str, int] = {}

    def add_xf(name: str, font: int = 0, fill: int = 0, border: int = 0, h: str = '', v: str = 'center', wrap: bool = False) -> int:
        idx = len(xfs)
        styles[name] = idx
        h_attr = f' horizontal="{h}"' if h else ''
        wrap_attr = ' wrapText="1"' if wrap else ''
        xfs.append(
            f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="{border}" xfId="0" '
            f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
            f'<alignment vertical="{v}"{h_attr}{wrap_attr}/></xf>'
        )
        return idx

    add_xf('normal', font=0, v='top', wrap=True)
    add_xf('header', font=1, fill=2, border=1, v='center')
    add_xf('bold', font=1, v='center')
    add_xf('title', font=2, v='center')
    add_xf('section', font=1, fill=3, border=1, v='center')
    add_xf('meta_label', font=3, fill=3, border=4, v='center')
    add_xf('meta_value', font=1, fill=3, border=1, v='center', wrap=True)
    add_xf('gantt_week', font=1, fill=3, border=2, h='left', v='center')
    add_xf('gantt_day', font=3, fill=3, border=2, h='center', v='center')
    add_xf('gantt_today_head', font=4, fill=4, border=2, h='center', v='center')
    add_xf('gantt_cell', font=0, border=2, v='center')
    add_xf('gantt_today_cell', font=0, fill=4, border=5, v='center')
    add_xf('table_cell', font=0, border=2, v='top', wrap=True)
    add_xf('table_cell_center', font=0, border=2, h='center', v='top', wrap=True)
    add_xf('gantt_bar_cancelled', font=0, fill=17, border=3, v='center')

    for i, name in enumerate(PHASE_NAMES):
        add_xf(f'phase_title_{name}', font=5 + i, border=4, v='center')
        add_xf(f'phase_task_{name}', font=11 + i, border=2, v='center', wrap=True)
        add_xf(f'gantt_bar_{name}', font=0, fill=5 + i, border=3, v='center')
        add_xf(f'phase_badge_{name}', font=11 + i, fill=11 + i, border=2, h='center', v='center', wrap=True)

    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<fonts count="{len(fonts)}">{"".join(fonts)}</fonts>'
        f'<fills count="{len(fills)}">{"".join(fills)}</fills>'
        f'<borders count="{len(borders)}">{"".join(borders)}</borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        f'<cellXfs count="{len(xfs)}">{"".join(xfs)}</cellXfs>'
        '</styleSheet>'
    )
    return xml, styles


_STYLES_XML, _S = _build_styles()


class _SheetBuilder:
    """Lightweight cell grid builder supporting widths, row heights, and merged cells."""

    def __init__(self, freeze_row: int = 0) -> None:
        self.freeze_row = freeze_row
        self.cells: dict[tuple[int, int], tuple[object, int]] = {}
        self.row_heights: dict[int, float] = {}
        self.col_widths: dict[int, float] = {}
        self.merges: list[str] = []
        self.max_row = 0
        self.max_col = 0

    def set(self, row: int, col: int, value: object, style: int = 0) -> None:
        self.cells[(row, col)] = (value, style)
        self.max_row = max(self.max_row, row)
        self.max_col = max(self.max_col, col)

    def merge(self, r1: int, c1: int, r2: int, c2: int, value: object, style: int) -> None:
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                self.set(r, c, value if (r == r1 and c == c1) else None, style)
        if r1 != r2 or c1 != c2:
            self.merges.append(f'{_col_letter(c1)}{r1}:{_col_letter(c2)}{r2}')

    def to_xml(self) -> str:
        sheet_views = (
            f'<sheetViews><sheetView workbookViewId="0">'
            f'<pane ySplit="{self.freeze_row}" topLeftCell="A{self.freeze_row + 1}" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews>'
            if self.freeze_row > 0
            else '<sheetViews><sheetView workbookViewId="0"/></sheetViews>'
        )

        cols_xml = ''
        if self.col_widths:
            parts = [
                f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>'
                for c, w in sorted(self.col_widths.items())
            ]
            cols_xml = f'<cols>{"".join(parts)}</cols>'

        rows_by_num: dict[int, list[tuple[int, object, int]]] = {}
        for (r, c), (val, style) in self.cells.items():
            rows_by_num.setdefault(r, []).append((c, val, style))

        row_parts = []
        for r_idx in range(1, self.max_row + 1):
            entries = sorted(rows_by_num.get(r_idx, []))
            ht = self.row_heights.get(r_idx)
            ht_attr = f' ht="{ht}" customHeight="1"' if ht else ''
            cells = ''.join(_cell_xml(f'{_col_letter(c)}{r_idx}', val, st) for c, val, st in entries)
            row_parts.append(f'<row r="{r_idx}"{ht_attr}>{cells}</row>')

        merges_xml = (
            f'<mergeCells count="{len(self.merges)}">'
            + ''.join(f'<mergeCell ref="{ref}"/>' for ref in self.merges)
            + '</mergeCells>'
            if self.merges
            else ''
        )

        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'{sheet_views}{cols_xml}<sheetData>{"".join(row_parts)}</sheetData>{merges_xml}'
            '</worksheet>'
        )


def _simple_sheet_xml(headers: list[str], rows: list[list[object]]) -> str:
    sb = _SheetBuilder(freeze_row=1)
    widths = [max(len(str(h)), 10) for h in headers]
    for c_idx, h in enumerate(headers, start=1):
        sb.set(1, c_idx, h, _S['header'])
    for r_idx, row in enumerate(rows, start=2):
        for c_idx, val in enumerate(row, start=1):
            sb.set(r_idx, c_idx, val, _S['normal'])
            if c_idx - 1 < len(widths) and val is not None:
                first_line = str(val).splitlines()[0] if str(val) else ''
                widths[c_idx - 1] = max(widths[c_idx - 1], min(len(first_line) + 2, 48))
    for c_idx, w in enumerate(widths, start=1):
        sb.col_widths[c_idx] = min(w + 3, 50)
    return sb.to_xml()


def _write_workbook(sheet_xmls: list[tuple[str, str]]) -> bytes:
    """Package [(sheet_name, worksheet_xml), ...] into a valid .xlsx archive."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        overrides = [
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        ]
        wb_sheets = []
        wb_rels = [
            '<Relationship Id="rIdStyles" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
        ]

        for idx, (raw_name, xml) in enumerate(sheet_xmls, start=1):
            name = _xml_text(_clean_sheet_name(raw_name))
            overrides.append(
                f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            wb_sheets.append(f'<sheet name="{name}" sheetId="{idx}" r:id="rId{idx}"/>')
            wb_rels.append(
                f'<Relationship Id="rId{idx}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{idx}.xml"/>'
            )
            zf.writestr(f'xl/worksheets/sheet{idx}.xml', xml)

        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'{"".join(overrides)}</Types>'
        )
        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/>'
            '</Relationships>'
        )
        workbook = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(wb_sheets)}</sheets></workbook>'
        )
        workbook_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(wb_rels)}</Relationships>'
        )

        zf.writestr('[Content_Types].xml', content_types)
        zf.writestr('_rels/.rels', root_rels)
        zf.writestr('xl/styles.xml', _STYLES_XML)
        zf.writestr('xl/workbook.xml', workbook)
        zf.writestr('xl/_rels/workbook.xml.rels', workbook_rels)

    return buf.getvalue()


def build_xlsx(sheets: list[tuple[str, list[str], list[list[object]]]]) -> bytes:
    """Build an in-memory .xlsx file from [(sheet_name, headers, rows), ...]."""
    return _write_workbook([(name, _simple_sheet_xml(headers, rows)) for name, headers, rows in sheets])


def _fmt_period(date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        return f'{date_from.isoformat()} to {date_to.isoformat()}'
    if date_from:
        return f'From {date_from.isoformat()}'
    if date_to:
        return f'Until {date_to.isoformat()}'
    return 'All dates'


def _fmt_dt(dt: datetime | None) -> str:
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if dt else ''


def _fmt_user(user) -> str:
    return f'{user.full_name} (@{user.username})' if user else ''


def _fmt_short_date(d: date) -> str:
    return f'{d.strftime("%b")} {d.day}'


def _distribute_spans(total: int, weights: list[int]) -> list[tuple[int, int]]:
    """Split columns 2..(1 + total) into contiguous (c1, c2) spans matching `weights`."""
    weight_sum = sum(weights)
    allocated = [max(1, round(total * w / weight_sum)) for w in weights]
    diff = total - sum(allocated)
    idx = 0
    while diff != 0:
        if diff > 0:
            allocated[idx % len(allocated)] += 1
            diff -= 1
        elif allocated[idx % len(allocated)] > 1:
            allocated[idx % len(allocated)] -= 1
            diff += 1
        idx += 1

    spans = []
    cur = 2
    for size in allocated:
        spans.append((cur, cur + size - 1))
        cur += size
    return spans


def export_activities_xlsx(
    activities: list[Activity],
    date_from: date | None = None,
    date_to: date | None = None,
    exported_by: str = '',
) -> bytes:
    """Create a 2-sheet Excel workbook for Daily Activities (data + summary)."""
    headers = [
        'No',
        'Date',
        'Start Time',
        'End Time',
        'Category',
        'Title',
        'Description',
        'Project',
        'Assignee',
        'Priority',
        'Status',
    ]
    rows: list[list[object]] = []
    counts = Counter(a.status for a in activities)

    for idx, a in enumerate(activities, start=1):
        rows.append(
            [
                idx,
                a.activity_date.isoformat(),
                a.start_time.strftime('%H:%M') if a.start_time else '',
                a.end_time.strftime('%H:%M') if a.end_time else '',
                a.category.name if a.category else '',
                a.title,
                a.description or '',
                f'{a.project.code} - {a.project.name}' if a.project else '',
                _fmt_user(a.assignee) or 'Unassigned',
                PRIORITY_LABELS.get(a.priority.value, a.priority.value),
                ACTIVITY_STATUS_LABELS.get(a.status, a.status.value),
            ]
        )

    summary_rows: list[list[object]] = [
        ['Report', 'Daily Activities Report'],
        ['Period', _fmt_period(date_from, date_to)],
        ['Exported By', exported_by],
        ['Generated At', _fmt_dt(datetime.now(timezone.utc))],
        ['Total Activities', len(activities)],
        ['', ''],
        ['Status Breakdown', 'Count'],
        *[[label, counts.get(st, 0)] for st, label in ACTIVITY_STATUS_LABELS.items()],
    ]

    return build_xlsx(
        [
            ('Daily Activities', headers, rows),
            ('Summary', ['Metric', 'Value'], summary_rows),
        ]
    )


def export_projects_xlsx(
    projects: list[Project],
    date_from: date | None = None,
    date_to: date | None = None,
    exported_by: str = '',
) -> bytes:
    """Create a 2-sheet Excel workbook for Projects (data + summary)."""
    headers = [
        'No',
        'Code',
        'Project Name',
        'Description',
        'Start Date',
        'Due Date',
        'Owner',
        'Stage Assignees',
        'Priority',
        'Status',
    ]
    rows: list[list[object]] = []
    counts = Counter(p.status for p in projects)

    for idx, p in enumerate(projects, start=1):
        assignees = ', '.join(
            sorted(
                {_fmt_user(t.assignee) for t in p.tasks if t.assignee is not None},
                key=str.lower,
            )
        )
        rows.append(
            [
                idx,
                p.code,
                p.name,
                p.description or '',
                p.start_date.isoformat(),
                p.due_date.isoformat(),
                _fmt_user(p.owner) or 'No owner',
                assignees or 'None',
                PRIORITY_LABELS.get(p.priority.value, p.priority.value),
                PROJECT_STATUS_LABELS.get(p.status, p.status.value),
            ]
        )

    summary_rows: list[list[object]] = [
        ['Report', 'Projects Report'],
        ['Period', _fmt_period(date_from, date_to)],
        ['Exported By', exported_by],
        ['Generated At', _fmt_dt(datetime.now(timezone.utc))],
        ['Total Projects', len(projects)],
        ['', ''],
        ['Status Breakdown', 'Count'],
        *[[label, counts.get(st, 0)] for st, label in PROJECT_STATUS_LABELS.items()],
    ]

    return build_xlsx(
        [
            ('Projects', headers, rows),
            ('Summary', ['Metric', 'Value'], summary_rows),
        ]
    )


def export_project_detail_xlsx(project: Project, exported_by: str = '') -> bytes:
    """Create a visual Gantt + Stage Tasks Excel report (plus Summary sheet)."""
    tasks = list(project.tasks)
    min_date = min([project.start_date, *(t.start_date for t in tasks)])
    max_date = max([project.due_date, *(t.due_date for t in tasks)])
    # Cap Gantt columns at 366 days so extreme typos never inflate the workbook.
    if (max_date - min_date).days > 365:
        max_date = min_date + timedelta(days=365)

    days: list[date] = []
    cur_d = min_date
    while cur_d <= max_date:
        days.append(cur_d)
        cur_d += timedelta(days=1)

    grid_cols = max(len(days), 24)
    total_cols = 1 + grid_cols
    today_local = datetime.now(timezone.utc).date()

    sb = _SheetBuilder()
    sb.col_widths[1] = 28
    for c in range(2, total_cols + 1):
        sb.col_widths[c] = 3.8

    completed_count = sum(1 for t in tasks if t.status == WorkStatus.completed)
    pct = round(completed_count / len(tasks) * 100) if tasks else 0
    phases_ordered: list[tuple[str, str, list]] = []
    phase_index: dict[str, int] = {}
    for t in tasks:
        key = t.phase.strip().lower()
        if key not in phase_index:
            phase_index[key] = len(phases_ordered)
            phases_ordered.append((t.phase, t.phase_color if t.phase_color in PHASE_NAMES else 'teal', []))
        phases_ordered[phase_index[key]][2].append(t)

    # ---- Top Project Header & Overview Strip ----
    r = 1
    sb.row_heights[r] = 26
    sb.merge(r, 1, r, total_cols, f'{project.code} · {project.name}', _S['title'])
    r += 1
    if project.description:
        sb.merge(r, 1, r, total_cols, project.description, _S['normal'])
        r += 1
    r += 1

    stage_assignees = sorted({_fmt_user(t.assignee) for t in tasks if t.assignee is not None}, key=str.lower)
    meta_items = [
        ('TIMELINE', f'{_fmt_short_date(project.start_date)} - {_fmt_short_date(project.due_date)}'),
        ('OWNER', _fmt_user(project.owner) or 'No owner'),
        ('STAGE ASSIGNEES', ', '.join(stage_assignees) if stage_assignees else 'None'),
        ('PRIORITY', PRIORITY_LABELS.get(project.priority.value, project.priority.value)),
        ('STATUS', PROJECT_STATUS_LABELS.get(project.status, project.status.value)),
        ('STAGES & PROGRESS', f'{completed_count}/{len(tasks)} tasks ({pct}%) · {len(phases_ordered)} stages'),
    ]
    meta_spans = [(1, 1), *_distribute_spans(grid_cols, [5, 4, 4, 5, 7])]
    sb.row_heights[r] = 18
    sb.row_heights[r + 1] = 24
    for (c1, c2), (label, val) in zip(meta_spans, meta_items):
        sb.merge(r, c1, r, c2, label, _S['meta_label'])
        sb.merge(r + 1, c1, r + 1, c2, val, _S['meta_value'])
    r += 3

    # ---- Middle Section: Visual Gantt Chart ----
    sb.row_heights[r] = 24
    sb.merge(r, 1, r, total_cols, 'Timeline & Stages Summary', _S['section'])
    r += 1

    # Week header row + weekday letter row + day-of-month number row
    week_row, letter_row, num_row = r, r + 1, r + 2
    sb.row_heights[week_row] = 20
    sb.row_heights[letter_row] = 18
    sb.row_heights[num_row] = 18
    sb.merge(week_row, 1, num_row, 1, 'Stages & Tasks', _S['gantt_week'])

    week_groups: list[tuple[int, int, str]] = []
    span_start = 2
    span_label = _fmt_short_date(days[0])
    for idx, d in enumerate(days):
        col = idx + 2
        if idx > 0 and d.weekday() == 0:  # Monday starts a new week block
            week_groups.append((span_start, col - 1, span_label))
            span_start = col
            span_label = _fmt_short_date(d)
        is_today = d == today_local
        head_style = _S['gantt_today_head'] if is_today else _S['gantt_day']
        sb.set(letter_row, col, _DAY_INITIALS[(d.weekday() + 1) % 7], head_style)
        sb.set(num_row, col, d.day, head_style)
    week_groups.append((span_start, 1 + len(days), span_label))
    for c1, c2, label in week_groups:
        sb.merge(week_row, c1, week_row, c2, label, _S['gantt_week'])
    r = num_row + 1

    if not phases_ordered:
        sb.row_heights[r] = 22
        sb.merge(r, 1, r, total_cols, 'No stages or tasks recorded yet.', _S['normal'])
        r += 1
    else:
        for phase_name, phase_color, phase_tasks in phases_ordered:
            sb.row_heights[r] = 22
            sb.set(r, 1, phase_name, _S[f'phase_title_{phase_color}'])
            for idx, d in enumerate(days):
                col = idx + 2
                sb.set(r, col, None, _S['gantt_today_cell'] if d == today_local else _S['gantt_cell'])
            r += 1

            for t in phase_tasks:
                t_color = t.phase_color if t.phase_color in PHASE_NAMES else phase_color
                bar_style = _S['gantt_bar_cancelled'] if t.status == WorkStatus.cancelled else _S[f'gantt_bar_{t_color}']
                sb.row_heights[r] = 22
                sb.set(r, 1, f'  {t.title}', _S[f'phase_task_{t_color}'])
                for idx, d in enumerate(days):
                    col = idx + 2
                    if t.start_date <= d <= t.due_date:
                        sb.set(r, col, None, bar_style)
                    else:
                        sb.set(r, col, None, _S['gantt_today_cell'] if d == today_local else _S['gantt_cell'])
                r += 1

    # ---- Bottom Section: Stage Tasks Detail Table ----
    r += 1
    sb.row_heights[r] = 24
    sb.merge(r, 1, r, total_cols, f'Stage Tasks ({len(tasks)})', _S['section'])
    r += 1

    # Col 1 = Stage; remaining narrow columns split across Task, Description, Timeline, Assignee, Status
    table_spans = [(1, 1), *_distribute_spans(grid_cols, [7, 7, 4, 5, 3])]
    table_headers = ['Stage', 'Task', 'Description', 'Timeline', 'Assignee', 'Status']
    sb.row_heights[r] = 22
    for (c1, c2), head in zip(table_spans, table_headers):
        sb.merge(r, c1, r, c2, head, _S['header'])
    r += 1

    if not tasks:
        sb.row_heights[r] = 22
        sb.merge(r, 1, r, total_cols, 'No tasks.', _S['table_cell'])
        r += 1
    else:
        for t in tasks:
            t_color = t.phase_color if t.phase_color in PHASE_NAMES else 'teal'
            vals = [
                t.phase,
                t.title,
                t.description or '',
                f'{_fmt_short_date(t.start_date)} - {_fmt_short_date(t.due_date)}',
                _fmt_user(t.assignee) or 'Unassigned',
                PROJECT_STATUS_LABELS.get(t.status, t.status.value),
            ]
            row_styles = [
                _S[f'phase_badge_{t_color}'],
                _S['table_cell'],
                _S['table_cell'],
                _S['table_cell_center'],
                _S['table_cell'],
                _S['table_cell_center'],
            ]
            sb.row_heights[r] = 22
            for (c1, c2), val, st in zip(table_spans, vals, row_styles):
                sb.merge(r, c1, r, c2, val, st)
            r += 1

    # ---- Sheet 2: Summary ----
    status_counts = Counter(t.status for t in tasks)
    phase_counts = Counter(t.phase for t in tasks)
    summary_rows: list[list[object]] = [
        ['Project', f'{project.code} - {project.name}'],
        ['Timeline', f'{project.start_date.isoformat()} to {project.due_date.isoformat()}'],
        ['Owner', _fmt_user(project.owner) or 'No owner'],
        ['Status', PROJECT_STATUS_LABELS.get(project.status, project.status.value)],
        ['Exported By', exported_by],
        ['Generated At', _fmt_dt(datetime.now(timezone.utc))],
        ['Total Tasks', len(tasks)],
        ['', ''],
        ['Stage Breakdown', 'Tasks'],
        *[[phase, count] for phase, count in phase_counts.items()],
        ['', ''],
        ['Status Breakdown', 'Count'],
        *[[label, status_counts.get(st, 0)] for st, label in PROJECT_STATUS_LABELS.items()],
    ]

    return _write_workbook(
        [
            ('Timeline & Details', sb.to_xml()),
            ('Summary', _simple_sheet_xml(['Metric', 'Value'], summary_rows)),
        ]
    )

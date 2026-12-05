"""Excel export of the Asset Baseline (models down, departments across) plus the transaction list."""

from app.services.export_service import build_xlsx
from app.services.inventory.baseline_service import TX_LABELS


def export_baseline_xlsx(matrix: dict, transactions: list[dict]) -> bytes:
    """Sheet 1 = matrix, sheet 2 = every transaction."""
    dept_names = [d['name'] for d in matrix['departments']]
    headers = ['Model', 'Category', 'Stock in IT', *dept_names, 'Sub Total', 'Total']
    rows: list[list[object]] = [
        [r['name'], r['category'], r['stock'], *r['values'], r['subtotal'], r['total']] for r in matrix['rows']
    ]
    rows.append(['TOTAL', '', matrix['stock'], *matrix['dept_totals'], matrix['subtotal'], matrix['total']])

    tx_headers = ['Date', 'Type', 'From', 'To', 'Model', 'Category', 'Qty', 'Reference', 'Notes', 'Attachments']
    tx_rows: list[list[object]] = [
        [
            t['tx_date'],
            TX_LABELS.get(t['tx_type'], t['tx_type']),
            t['from'],
            t['to'],
            t['model'],
            t['category'],
            t['qty'],
            t['reference'],
            t['notes'],
            ', '.join(f['original_name'] for f in t['files']),
        ]
        for t in transactions
    ]
    return build_xlsx([('Asset Baseline', headers, rows), ('Transactions', tx_headers, tx_rows)])

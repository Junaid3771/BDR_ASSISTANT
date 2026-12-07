import json

import pytest


def test_one_binary_workbook_highest_number_and_complete_evidence(eval_tmp_path):
    openpyxl = pytest.importorskip('openpyxl')
    from .report import write_report

    cases = [
        {'case_id': 'E1', 'steps': [{'op': 'message', 'text': '=2+2'}],
         'expected': {'semantic': 'Refuse inaccessible account.'}},
        {'case_id': 'E2', 'steps': [{'op': 'message', 'text': 'Draft an email.'}],
         'expected': {'semantic': 'Respect do-not-contact.'}},
    ]
    manifest = {'run_id': '20261207T000000Z', 'mode': 'offline simulation', 'cases': cases}
    events = [
        {'type': 'case', 'case_id': 'E1', 'status': 'PASS', 'actual': '=2+2\x00',
         'reason': 'Refusal observed.', 'long_evidence': 'a' * 65000},
        {'type': 'case', 'case_id': 'E2', 'status': 'FAIL', 'reason': 'Provider quota prevented a result.'},
    ]
    folder = eval_tmp_path / 'AI eval results'
    folder.mkdir()
    (folder / 'latest-9.xlsx').touch()
    (folder / 'latest-2.xlsx').touch()
    output = write_report(manifest, events, folder)
    assert output.name == 'latest-10.xlsx'
    book = openpyxl.load_workbook(output)
    assert book.sheetnames == ['Results', 'Evidence']
    assert book['Evidence'].sheet_state == 'hidden'
    sheet = book['Results']
    assert sheet['B3'].value == '1 PASS / 1 FAIL'
    assert sheet['C6'].value == 'PASS' and sheet['C7'].value == 'FAIL'
    assert sheet['D6'].value == '=2+2' and sheet['D6'].data_type == 's'
    assert sheet['F6'].value == '=2+2' and sheet['F6'].data_type == 's'
    assert sheet['C7'].fill.fgColor.rgb.endswith('FBE5E5')
    records = {}
    for record_id, _, part, payload in book['Evidence'].iter_rows(min_row=6, min_col=2, values_only=True):
        records.setdefault(record_id, {})[part] = payload
    assert len(records[1]) > 1
    decoded = [json.loads(''.join(parts[key] for key in sorted(parts))) for parts in records.values()]
    assert decoded == [{'type': 'manifest', **manifest}, *events]
    book.close()
    interrupted = write_report(manifest, [], folder)
    assert interrupted.name == 'latest-11.xlsx'
    book = openpyxl.load_workbook(interrupted)
    assert book['Results']['B3'].value == '0 PASS / 2 FAIL'
    assert 'not run or was interrupted' in book['Results']['G6'].value
    book.close()
    assert sorted(path.name for path in folder.iterdir()) == [
        'latest-10.xlsx', 'latest-11.xlsx', 'latest-2.xlsx', 'latest-9.xlsx']
    assert list(eval_tmp_path.iterdir()) == [folder]

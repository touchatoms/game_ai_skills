"""Evidence and coverage contracts shared by scanner and report renderer."""
import hashlib
import json
import re
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def coverage(scan):
    targets = scan['targets']
    refs = scan['references']
    code = scan['code_candidates']
    count = lambda xs, status: sum(x['status'] == status for x in xs)
    return dict(resources=len(scan['resources']), raw_success=count(scan['resources'], 'success'), raw_failed=count(scan['resources'], 'failed'), targets=len(targets), parsed=count(targets, 'success'),
                failed=count(targets, 'failed'), truncated=count(targets, 'truncated'),
                references=len(refs), references_checked=sum(x['status'] != 'unverified' for x in refs),
                references_unverified=count(refs, 'unverified'),
                code_candidates=len(code), code_verified=sum(x['status'] == 'verified' for x in code),
                code_pending=sum(x['status'] != 'verified' for x in code),
                parse_rate=(count(targets, 'success') / len(targets) if targets else None),
                code_rate=(count(code, 'verified') / len(code) if code else None))


def contained(root, value):
    p = (root / value).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError('evidence path escapes scan directory')
    return p


def validate_report(data, scan_dir):
    root = Path(scan_dir).resolve()
    scan = read_json(root / 'scan.json')
    if data.get('schema_version') != 2 or data.get('scan_id') != scan['scan_id']:
        raise ValueError('report/scan version or identity mismatch')
    if data.get('coverage') != coverage(scan):
        raise ValueError('coverage differs from scan inventory')
    if data.get('coverage_gaps') != scan['coverage_gaps']:
        raise ValueError('coverage gaps must match scan')
    project=Path(scan['project'])
    roots=[project/'Assets',project/'Packages',project/'Library/PackageCache']
    inventory=sorted(str(p.resolve()) for base in roots if base.exists() for p in base.rglob('*.meta'))
    if inventory!=scan['metadata_inventory']: raise ValueError('metadata inventory changed since scan')
    for entry in scan['files'].values():
        saved = contained(root, entry['snapshot']).read_bytes()
        if digest(saved) != entry['sha256']:
            raise ValueError('snapshot hash mismatch')
        live = Path(entry['absolute'])
        if not live.is_file() or digest(live.read_bytes()) != entry['sha256']:
            raise ValueError('source changed since scan: ' + str(live))
    for call in scan['calls']:
        raw = contained(root, call['raw']).read_bytes()
        if digest(raw) != call['sha256']:
            raise ValueError('MCP call evidence hash mismatch')
        record=json.loads(raw)
        if record['request']['id']!=call['id'] or record['request']['name']!=call['name'] or record['request']['arguments']!=call['arguments'] or record['response']['status']!=call['status']:
            raise ValueError('MCP call record mismatch')
    for item in data['findings']:
        for ev in item['evidence']:
            if not isinstance(ev, dict) or ev.get('id') not in scan['evidence']:
                raise ValueError('unknown evidence id')
            if ev != scan['evidence'][ev['id']]:
                raise ValueError('evidence differs from scan')
            source = scan['files'].get(ev['file'])
            if source is None or ev['sha256'] != source['sha256']:
                raise ValueError('evidence file/hash mismatch')
            lines = contained(root, source['snapshot']).read_text(encoding='utf-8-sig').splitlines()
            if type(ev['line_start']) is not int or type(ev['line_end']) is not int or not 1 <= ev['line_start'] <= ev['line_end'] <= len(lines):
                raise ValueError('evidence line range invalid')
            if ev['snippet'] != '\n'.join(lines[ev['line_start']-1:ev['line_end']]):
                raise ValueError('evidence snippet mismatch')
            if ev.get('call_id') is not None and ev['call_id'] not in {x['id'] for x in scan['calls']}:
                raise ValueError('unknown MCP call id')
    return scan


OUTPUT_EXCLUSION = re.compile(
    r'(?<![\w.-])Assets[\\/]Art[\\/]AmplifyShaderEditor(?:\.meta)?(?=$|[\\/:\s"\x27])',
    re.IGNORECASE,
)


def excluded_from_output(value):
    return isinstance(value, str) and bool(OUTPUT_EXCLUSION.search(value))


def redact_output(value):
    """Remove excluded paths from free-form diagnostics and snippets."""
    if isinstance(value, dict):
        return {key: redact_output(item) for key, item in value.items()
                if not excluded_from_output(key)}
    if isinstance(value, list):
        return [redact_output(item) for item in value]
    return '[excluded directory]' if excluded_from_output(value) else value


def visible_rows(rows, *path_fields):
    return [row for row in rows if not any(excluded_from_output(row.get(field))
                                           for field in path_fields)]


def visible_reference_report(data):
    findings = [
        dict(row, evidence=visible_rows(row['evidence'], 'file')) if 'evidence' in row else row
        for row in visible_rows(data['findings'], 'resource', 'location')
    ]
    gaps = [gap for gap in data['coverage_gaps'] if not excluded_from_output(gap)]
    return redact_output(dict(data, findings=findings, coverage_gaps=gaps))

"""Validate audit JSON and render a standalone, escaped HTML report."""
import argparse
import html
import json
from pathlib import Path
from audit_core import validate_report, visible_reference_report

FIELDS = ('id', 'status', 'severity', 'category', 'title', 'resource', 'node', 'location', 'expected', 'actual', 'trigger_impact', 'suggestion')


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('report must be an object')
    for key in ('project', 'version', 'generated_at', 'scope'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f'{key}: nonempty string required')
    gaps = data.get('coverage_gaps')
    if not isinstance(gaps, list) or any(not isinstance(x, str) or not x.strip() for x in gaps):
        raise ValueError('coverage_gaps: string array required')
    if not isinstance(data.get('findings'), list):
        raise ValueError('findings: array required')
    ids = set()
    for item in data['findings']:
        if not isinstance(item, dict):
            raise ValueError('finding must be an object')
        for key in FIELDS:
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f'finding {key}: nonempty string required')
        for key, allowed in [('status', {'confirmed', 'needs-verification'}), ('severity', {'critical', 'high', 'medium', 'low'}), ('category', {'missing-reference', 'code-path', 'missing-component', 'guid-conflict', 'other'})]:
            if item[key] not in allowed:
                raise ValueError(f'invalid {key}')
        if item['id'] in ids:
            raise ValueError('duplicate finding id')
        ids.add(item['id'])
        evidence = item.get('evidence')
        if not isinstance(evidence, list) or not evidence or any(not isinstance(x, dict) for x in evidence):
            raise ValueError('nonempty evidence array required')


def render(data, scan_dir):
    validate(data)
    validate_report(data, scan_dir)
    data = visible_reference_report(data)
    esc = lambda value: html.escape(str(value), quote=True)
    confirmed = sum(x['status'] == 'confirmed' for x in data['findings'])
    pending = len(data['findings']) - confirmed
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Unity 资源审核报告</title><style>body{font:16px/1.65 system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#182334;background:#f5f7fa}section,article{background:white;border:1px solid #ccd4df;border-radius:8px;padding:20px;margin:18px 0}h1,h2{line-height:1.3}dt{font-weight:bold;margin-top:10px}dd{margin-left:0;white-space:pre-wrap;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f4f8;padding:12px}@media print{body{max-width:none;background:white}article{break-inside:avoid}}</style></head><body><h1>Unity 资源审核报告</h1>']
    parts.append(f'<p>确定问题 {confirmed} · 待验证 {pending} · 覆盖缺口 {len(data["coverage_gaps"])}</p><section><h2>审查范围与版本</h2><dl>')
    for key, label in [('project', '项目'), ('version', '版本'), ('generated_at', '时间'), ('scope', '范围'), ('coverage', '覆盖情况')]:
        parts.append(f'<dt>{label}</dt><dd>{esc(json.dumps(data[key], ensure_ascii=False, indent=2) if isinstance(data[key], dict) else data[key])}</dd>')
    parts.append('</dl></section><section><h2>覆盖缺口</h2>')
    parts.extend(f'<p>{esc(x)}</p>' for x in data['coverage_gaps'])
    if not data['coverage_gaps']:
        parts.append('<p>未记录覆盖缺口；结论限于上述范围。</p>')
    parts.append('</section>')
    for status, heading in [('confirmed', '确定问题'), ('needs-verification', '待验证项')]:
        parts.append(f'<h2>{heading}</h2>')
        items = [x for x in data['findings'] if x['status'] == status]
        if not items:
            parts.append('<p>本轮未记录此类问题。</p>')
        for item in items:
            parts.append(f'<article><h2>{esc(item["id"])} · {esc(item["title"])}</h2><p>{esc(item["severity"])} / {esc(item["category"])}</p><dl>')
            for key, label in [('resource', '资源'), ('node', '节点'), ('location', '代码/字段定位'), ('expected', '预期'), ('actual', '实际'), ('trigger_impact', '触发与影响'), ('suggestion', '修复建议')]:
                parts.append(f'<dt>{label}</dt><dd>{esc(item[key])}</dd>')
            parts.append('</dl><h3>证据</h3>')
            parts.extend(f'<pre>{esc(json.dumps(x, ensure_ascii=False, indent=2))}</pre>' for x in item['evidence'])
            parts.append('</article>')
    parts.append('</body></html>')
    return '\n'.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scan', type=Path, help='scan directory, defaults to input parent')
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('input and output must differ')
    try:
        result = render(json.loads(args.input.read_text(encoding='utf-8-sig')), args.scan or args.input.parent)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding='utf-8')
    print(f'HTML report saved: {args.output}')


if __name__ == '__main__':
    main()

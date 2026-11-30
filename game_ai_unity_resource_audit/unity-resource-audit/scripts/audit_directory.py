"""Unified directory audit: MCP inventory, reference defects and usage search.

Uses explicit reviewed bindings for script paths. Never treats string hints as
runtime proof or unreferenced candidates as permission to delete.
"""
import argparse
import datetime
import hashlib
import html
import json
import subprocess
from pathlib import Path

from audit_core import (
    excluded_from_output, redact_output, visible_reference_report, visible_rows,
)
from scan import scan
from unused_resources import SCAN_TYPES, scan_unused
from render_report import render


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def supplement_mcp(project, inventory, scan_data, out, server, node):
    """Attempt every directory resource, retaining unsupported/binary failures."""
    done = {t['file']: t for t in scan_data['targets']}
    requests = [dict(id='I0', name='init_unity_project', arguments=dict(projectPath=str(project)))]
    extra = []
    for r in inventory['resources']:
        if r['resource'] not in done:
            req = dict(id='I'+str(len(requests)), name='parse_unity_file',
                       arguments=dict(filePath=str(project/r['resource']), config=dict(
                           preset='standard', includeNullReferences=True, includeDefaultValues=True,
                           includeDisabledObjects=True, arrayMaxElements=100000)))
            requests.append(req)
            extra.append((r['resource'], req))
    save(out/'mcp-inventory-requests.json', requests)
    rows = {}
    if extra:
        try:
            result = subprocess.run([str(node), str(Path(__file__).with_name('mcp_bridge.mjs')),
                                     str(server), str(out/'mcp-inventory-requests.json'),
                                     str(out/'mcp-inventory-results.jsonl')],
                                    capture_output=True, timeout=65*len(requests))
            (out/'mcp-inventory-stderr.txt').write_bytes(result.stderr)
        except (OSError, subprocess.TimeoutExpired) as exc:
            (out/'mcp-inventory-error.txt').write_text(str(exc), encoding='utf-8')
        if (out/'mcp-inventory-results.jsonl').exists():
            for line in (out/'mcp-inventory-results.jsonl').read_text(encoding='utf-8').splitlines():
                row = json.loads(line); rows[row['id']] = row
    records = [dict(resource=r['resource'], status=done[r['resource']]['status'],
                    evidence='references/scan.json') for r in inventory['resources'] if r['resource'] in done]
    for resource, request in extra:
        row = rows.get(request['id'], dict(status='failed', error='No MCP result'))
        raw = 'mcp-'+request['id']+'.json'
        save(out/raw, dict(request=request, response=row))
        status = row['status']
        if status == 'success' and any(word in json.dumps(row.get('result', {})).lower()
                                       for word in ('truncated', 'omitted', 'more elements')):
            status = 'truncated'
        records.append(dict(resource=resource, status=status, evidence=raw,
                            sha256=hashlib.sha256((out/raw).read_bytes()).hexdigest()))
    return sorted(records, key=lambda r: r['resource'])


RESOURCE_TYPES = {'prefab': 'Prefab', 'material': 'Material', 'texture': '纹理', 'other': '其他资源'}


def classify_resources(resources, findings, candidates, scope, usage_review):
    inventory = {row['resource']: row for row in resources}
    allowed = {row['resource'] for row in candidates
               if row.get('resource_type') in ('prefab', 'material', 'texture')}
    if not isinstance(usage_review, dict):
        raise ValueError('usage review must be an object keyed by resource path')
    if usage_review and scope != 'global':
        raise ValueError('confirmed redundancy requires global reference scope')
    for resource, evidence in usage_review.items():
        if resource not in allowed or not isinstance(evidence, str) or not evidence.strip():
            raise ValueError('usage review requires an eligible candidate and evidence: ' + resource)

    groups = {kind: dict(problem_resources=[], pending_findings=[], redundant_resources=[],
                         pending_redundancy=[]) for kind in RESOURCE_TYPES}
    by_resource = {key: [] for key in inventory}
    for finding in findings:
        affected = {finding.get('resource', '').replace(chr(92), '/')}
        if finding['category'] == 'guid-conflict':
            affected.update(ev['file'][:-5] for ev in finding.get('evidence', [])
                            if ev['file'].endswith('.meta'))
        for resource in affected & inventory.keys():
            field = next((ev.get('field') for ev in finding.get('evidence', [])
                          if ev.get('file') == resource), None)
            check = finding['category']
            if inventory[resource].get('resource_type') == 'material' and check == 'missing-reference':
                check = {'m_Shader': 'missing-shader', 'm_Texture': 'missing-texture'}.get(field, check)
            by_resource[resource].append(dict(finding, check=check))

    for resource, row in inventory.items():
        group = groups[row.get('resource_type', 'other')]
        for status, field in (('confirmed', 'problem_resources'), ('needs-verification', 'pending_findings')):
            matches = [finding for finding in by_resource[resource] if finding['status'] == status]
            if matches:
                group[field].append(dict(resource=resource, findings=matches))
    for row in candidates:
        resource = row['resource']
        kind = inventory[resource].get('resource_type', 'other')
        group = groups[kind]
        if resource in usage_review:
            group['redundant_resources'].append(dict(
                row, status='redundant', review_evidence=usage_review[resource]))
        else:
            group['pending_redundancy'].append(row)
    return groups


def assemble(scan_data, audit, usage, mcp_records, usage_review=None):
    audit = visible_reference_report(audit)
    resources = visible_rows(usage['resources'], 'resource')
    candidates = visible_rows(usage['unused_candidates'], 'resource')
    mcp_records = visible_rows(mcp_records, 'resource')
    usage_review = {key: value for key, value in usage_review.items() if not excluded_from_output(key)} if isinstance(usage_review, dict) else usage_review
    missing = [f for f in audit['findings'] if f['category'] in ('missing-reference', 'guid-conflict')]
    paths = [f for f in audit['findings'] if f['category'] in ('code-path', 'missing-component')]
    gaps = list(dict.fromkeys(audit['coverage_gaps'] + [gap for gap in usage['coverage_gaps'] if not excluded_from_output(gap)]))
    gaps = [gap for gap in gaps if not gap.startswith(('MCP failed: ', 'MCP truncated: '))]
    mcp_unverified = sum(row['status'] != 'success' for row in mcp_records)
    if mcp_unverified:
        gaps.append(f'{mcp_unverified} 个待审资源的 MCP 解析结果需要复核。')
    script_review_applicable = not usage.get('selected_resource_types') or any(
        row.get('resource_type') == 'prefab' for row in resources
    )
    script_review_complete = bool(scan_data['code_candidates']) and all(
        row['status'] == 'verified' for row in scan_data['code_candidates']
    )
    if script_review_applicable and not script_review_complete:
        gaps.append('Prefab 绑定脚本的节点路径与组件仍需复核。')
    scope = usage.get('scope', 'global')
    groups = classify_resources(resources, audit['findings'], candidates,
                                scope, {} if usage_review is None else usage_review)
    selected = usage.get('selected_resource_types', [])
    if selected:
        groups = {kind: group for kind, group in groups.items() if kind in selected}
    redundant = {kind: group.pop('redundant_resources') for kind, group in groups.items()}
    report = dict(schema_version=1, resource_types=groups, selected_resource_types=selected, mode='unified-directory-resource-audit',
                generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                project=audit['project'], target=usage['target'], scan_id=scan_data['scan_id'],
                scope=usage.get('scope', 'global'), reference_roots=usage.get('reference_roots', []),
                coverage=dict(directory_resources=len(resources),
                              mcp_success=sum(r['status']=='success' for r in mcp_records),
                              mcp_unverified=mcp_unverified,
                              reference_check=audit['coverage']),
                missing_resources_or_materials=missing, script_path_mismatches=paths,
                other_findings=[f for f in audit['findings'] if f not in missing and f not in paths],
                script_review_applicable=script_review_applicable,
                script_review_complete=script_review_complete,
                no_reference_or_dynamic_load_candidates=[
                    row for group in groups.values() for row in group['pending_redundancy']
                ],
                coverage_gaps=gaps,
                usage_conclusion='needs-verification',
                child_reports=dict(references='references/report.json', usage='usage/unused-resources.json'))
    return redact_output(report), redact_output(redundant)



REPORT_STYLE = """
:root{color-scheme:light;--ink:#142337;--muted:#44586d;--line:#d7e1ec;--surface:#fff;--accent:#14518c;--pending:#795000}
*{box-sizing:border-box}
body{margin:0;background:#f3f6fa;color:var(--ink);font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1080px;margin:auto;padding:2.5rem clamp(1rem,4vw,3rem) 4rem}
header{border-bottom:1px solid var(--line);padding-bottom:1.25rem}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(1.8rem,4vw,2.65rem);line-height:1.15;letter-spacing:-.025em}
h2{font-size:1.55rem;line-height:1.3;margin-bottom:1rem}
h3{font-size:1.05rem;margin:1.25rem 0 .5rem}
.meta{color:var(--muted);margin-top:.6rem;overflow-wrap:anywhere}
nav{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.25rem 0 0}
nav a{display:inline-flex;gap:.6rem;align-items:center;border:1px solid var(--line);border-radius:.45rem;background:var(--surface);color:var(--accent);padding:.55rem .8rem;text-decoration:none;font-weight:650}
a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
nav a:hover{background:#e8f2fc}
.count{font-variant-numeric:tabular-nums;color:var(--muted);font-size:.9rem;font-weight:600}
section{margin-top:2rem}
.card{background:var(--surface);border:1px solid var(--line);border-radius:.6rem;margin:.5rem 0;padding:.85rem 1rem;break-inside:avoid}
.problem{border-inline-start:3px solid var(--accent)}
.pending{border-inline-start:3px solid #9e6900}
.resource,code{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
.resource{display:block;color:var(--muted);font-size:.87rem}
.findings,.candidate-list,.notes{margin:.45rem 0 0;padding-left:1.3rem}
.findings>li,.candidate-list>li,.notes>li{padding:.34rem 0;overflow-wrap:anywhere}
.findings>li+li{border-top:1px solid var(--line)}
.findings p{color:var(--muted);font-size:.93rem;margin:.25rem 0}
summary{cursor:pointer;color:var(--accent);font-weight:600}
details{margin:.4rem 0}
.evidence{padding-left:1.25rem;font-size:.875rem}
.evidence code{display:block;white-space:pre-wrap}
.empty,.hint{color:var(--muted)}
.hint{margin:0 0 .75rem}
@media(max-width:480px){.card{padding:.75rem}.resource{font-size:.82rem}}
@media print{body{background:white}main{max-width:none;padding:0}nav{display:none}}
"""

CHECK_NAMES = {
    'missing-reference': '资源引用丢失',
    'guid-conflict': '资源 GUID 重复',
    'code-path': '代码查询路径不匹配',
    'missing-component': '目标组件缺失',
    'missing-shader': 'Shader 缺失或未赋值',
    'missing-texture': '贴图引用丢失',
}


def finding_html(finding, show_resource=False):
    esc = html.escape
    title = finding.get('title', '')
    category = CHECK_NAMES.get(finding.get('check', finding.get('category')), title)
    parts = [f'<li><strong>{esc(category)}</strong>']
    if show_resource and finding.get('resource'):
        parts.append(f'<code class="resource">{esc(finding["resource"])}</code>')
    if title and title != category:
        parts.append(f'<p>{esc(title)}</p>')
    if finding.get('actual'):
        parts.append(f'<p>{esc(finding["actual"])}</p>')
    if finding.get('location'):
        parts.append(f'<code>{esc(finding["location"])}</code>')
    evidence = finding.get('evidence', [])
    if evidence:
        parts.append('<details><summary>查看证据</summary><ul class="evidence">')
        for item in evidence:
            location = f'{item.get("file", "")}:{item.get("line_start", "")}'
            parts.append(f'<li><code>{esc(location)}</code><code>{esc(item.get("snippet", ""))}</code></li>')
        parts.append('</ul></details>')
    parts.append('</li>')
    return ''.join(parts)


def render_unified(data):
    esc = html.escape
    groups = data['resource_types']
    classified = {f.get('id') for group in groups.values()
                  for key in ('problem_resources', 'pending_findings') for row in group[key]
                  for f in row['findings']}
    remaining = [f for key in ('missing_resources_or_materials', 'script_path_mismatches', 'other_findings')
                 for f in data[key] if f.get('id') not in classified]
    extra_problems = [f for f in remaining if f['status'] == 'confirmed']
    extra_pending = [f for f in remaining if f['status'] != 'confirmed']
    issue_count = len(extra_problems) + sum(len(row['findings']) for group in groups.values()
                                          for row in group['problem_resources'])
    pending_count = len(extra_pending) + sum(
        len(group['pending_redundancy']) + sum(len(row['findings']) for row in group['pending_findings'])
        for group in groups.values()
    )
    gaps = data['coverage_gaps']
    pending_count += len(gaps)
    scope = '全局' if data['scope'] == 'global' else '局部'
    labels = '、'.join(RESOURCE_TYPES[kind] for kind in data['selected_resource_types']) or '全部资源类型'
    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>Unity 资源审查报告</title><style>', REPORT_STYLE, '</style></head><body><main>',
        '<header><h1>Unity 资源审查报告</h1>',
        f'<p class="meta"><code>{esc(data["target"])}</code> · {scope}引用检索 · {esc(labels)}</p>',
        '<nav aria-label="报告章节">',
        f'<a href="#issues">问题 <span class="count">{issue_count}</span></a>',
        f'<a href="#pending">待确认 <span class="count">{pending_count}</span></a></nav></header>',
    ]
    for section_id, title, group_key, extra in (
        ('issues', '问题', 'problem_resources', extra_problems),
        ('pending', '待确认', 'pending_findings', extra_pending),
    ):
        parts.append(f'<section id="{section_id}"><h2>{title}</h2>')
        is_pending = section_id == 'pending'
        row_count = 0
        for kind, group in groups.items():
            rows = group[group_key]
            candidates = group['pending_redundancy'] if is_pending else []
            if not rows and not candidates:
                continue
            row_count += len(rows) + len(candidates)
            parts.append(f'<h3>{RESOURCE_TYPES[kind]}</h3>')
            for row in rows:
                tone = 'pending' if is_pending else 'problem'
                parts.append(f'<article class="card {tone}"><code class="resource">{esc(row["resource"])}</code><ul class="findings">')
                parts.extend(finding_html(finding) for finding in row['findings'])
                parts.append('</ul></article>')
            if candidates:
                parts.append('<div class="card pending"><p class="hint">所选范围内未发现引用或动态加载线索，待复核。</p><ul class="candidate-list">')
                parts.extend(f'<li><code>{esc(row["resource"])}</code></li>' for row in candidates)
                parts.append('</ul></div>')
        if extra:
            row_count += len(extra)
            parts.append('<h3>其他发现</h3><ul class="card findings">')
            parts.extend(finding_html(finding, show_resource=True) for finding in extra)
            parts.append('</ul>')
        if is_pending and gaps:
            row_count += len(gaps)
            parts.append(f'<details class="card pending"><summary>覆盖缺口（{len(gaps)}）</summary><ul class="notes">')
            parts.extend(f'<li>{esc(gap)}</li>' for gap in gaps)
            parts.append('</ul></details>')
        if not row_count:
            parts.append('<p class="empty">本次未发现问题。</p>' if not is_pending else '<p class="empty">本次没有待确认项。</p>')
        parts.append('</section>')
    return '\n'.join(parts) + '</main></body></html>'


def run(project, target, out, code_root, bindings=None,
        server='D:/WorkSpace/unity-prefab-parser-mcp', node='D:/Nodejs/node.exe', scope='global', usage_review=None, resource_types=None):
    if scope not in ('local', 'global'):
        raise ValueError('scope must be local or global')
    project=Path(project).resolve(); out=Path(out).resolve()
    target = (project / target).resolve()
    resource_types = set(resource_types or ())
    if resource_types - set(SCAN_TYPES):
        raise ValueError('unknown resource type')
    code_root = Path(code_root).resolve() if code_root is not None else None
    if code_root is None and (not resource_types or 'prefab' in resource_types):
        raise ValueError('code root is required for prefab scans')
    if out.exists() or out.is_relative_to(project):
        raise ValueError('output must be a new directory outside project')
    if not target.is_dir() or not target.is_relative_to(project/'Assets'):
        raise ValueError('target must be a directory under Assets')
    if code_root is not None and (not code_root.is_dir() or not code_root.is_relative_to(project)):
        raise ValueError('code root must be an existing directory under project')
    out.mkdir(parents=True)
    print('Searching '+scope+' reverse references and dynamic load hints...', flush=True)
    u = scan_unused(project, target, out/'usage', code_roots=[code_root] if code_root else None,
                    scope=scope, resource_types=resource_types)
    selected_resources = (
        {row['resource']: row['resource_type'] for row in u['resources']}
        if resource_types else None
    )
    print('Scanning selected resources and applicable script paths...', flush=True)
    s, a = scan(project, target, out/'references', server, node, bindings, code_root,
                selected_resources=selected_resources)
    print('Submitting remaining directory resources to MCP...', flush=True)
    m=supplement_mcp(project,u,s,out,server,node)
    # Revalidate the reference evidence after the additional passes.
    references = out/'references'
    (references/'resource-audit.html').write_text(render(a, references), encoding='utf-8')
    save(references/'report.json', visible_reference_report(a))
    (references/'audit.json').replace(references/'raw/audit.json')
    for key, entry in u['files'].items():
        if hashlib.sha256((project/key).read_bytes()).hexdigest()!=entry['sha256']:
            raise ValueError('source changed during audit: '+key)
    d, redundant = assemble(s, a, u, m, usage_review)
    raw = out/'raw'
    raw.mkdir()
    save(raw/'mcp-inventory.json', m)
    if any(redundant.values()):
        save(out/'usage/redundant-resources.json', redundant)
    save(out/'audit.json',d)
    (out/'resource-audit.html').write_text(render_unified(d),encoding='utf-8')
    print(json.dumps(dict(output=str(out),coverage=d['coverage']),ensure_ascii=False))
    return d


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',type=Path,required=True); p.add_argument('--target',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True); p.add_argument('--code-root',type=Path)
    p.add_argument('--bindings',type=Path); p.add_argument('--server',default='D:/WorkSpace/unity-prefab-parser-mcp')
    p.add_argument('--node',default='D:/Nodejs/node.exe')
    p.add_argument('--scope',choices=('local','global'),required=True)
    p.add_argument('--usage-review', type=Path, help='JSON mapping candidate paths to reviewed usage evidence')
    p.add_argument('--resource-type', choices=SCAN_TYPES, action='append',
                   help='select a resource type; repeat to combine types')
    a=p.parse_args()
    bindings=json.loads(a.bindings.read_text(encoding='utf-8-sig')) if a.bindings else None
    try:
        usage_review = json.loads(a.usage_review.read_text(encoding='utf-8-sig')) if a.usage_review else None
        run(a.project, a.target, a.out, a.code_root, bindings, a.server, a.node,
            scope=a.scope, usage_review=usage_review, resource_types=a.resource_type)
    except (ValueError,OSError) as exc: p.error(str(exc))


if __name__=='__main__': main()

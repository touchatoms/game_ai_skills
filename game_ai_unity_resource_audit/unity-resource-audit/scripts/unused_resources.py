"""Directory inventory and conservative project-wide reverse reference search.

This is lexical evidence collection, not an Editor/runtime unused-asset proof.
"""
import argparse
import csv
import hashlib
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from audit_core import excluded_from_output, redact_output, visible_rows

GUID = re.compile(r'\bguid:\s*([a-fA-F0-9]{32})\b')
TEXT = {'.meta', '.prefab', '.unity', '.asset', '.mat', '.controller', '.anim',
        '.overridecontroller', '.spriteatlas', '.shader', '.shadergraph', '.shadersubgraph',
        '.cs', '.lua', '.json', '.xml', '.txt', '.csv', '.yaml', '.yml', '.uss', '.uxml',
        '.cginc', '.hlsl', '.compute', '.asmdef', '.asmref', '.rsp'}
SCAN_TYPES = ('prefab', 'material', 'texture')
TEXTURE_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.tga', '.psd', '.psb', '.tif', '.tiff',
    '.bmp', '.gif', '.iff', '.pict', '.pic', '.exr', '.hdr', '.dds',
}
CODE = {'.cs', '.lua', '.shader', '.cginc', '.hlsl', '.compute', '.asmdef', '.asmref'}
LOAD = re.compile(r'\b(?:Load\w*|GetAsset\w*|InstantiateAsync|DownloadDependenciesAsync)\s*(?:<[^>\n]+>)?\s*\(', re.I)


def scan_unused(project, target, out, code_roots=None, scope='global', resource_types=None):
    if scope not in ('local', 'global'):
        raise ValueError('scope must be local or global')
    selected_types = sorted(set(resource_types or ()))
    if set(selected_types) - set(SCAN_TYPES):
        raise ValueError('unknown resource type')
    project = Path(project).resolve()
    target = (project / target).resolve()
    out = Path(out).resolve()
    if not (project / 'Assets').is_dir() or not (project / 'ProjectSettings').is_dir():
        raise ValueError('project requires Assets and ProjectSettings')
    if not target.is_dir() or not target.is_relative_to(project / 'Assets'):
        raise ValueError('target must be a directory under Assets')
    if out.exists() or out.is_relative_to(project):
        raise ValueError('output must be a new directory outside project')
    out.mkdir(parents=True)
    (out / 'raw').mkdir()
    roots = ([target] if scope == 'local' else
             [project / x for x in ('Assets', 'Game', 'ProjectSettings', 'Packages', 'Library/PackageCache')])
    if scope == 'global':
        # Include custom project roots and root-level configuration as well.
        roots = [project]
    for code_root in code_roots or []:
        code_root = Path(code_root).resolve()
        if not code_root.is_dir() or not code_root.is_relative_to(project):
            raise ValueError('code roots must be existing project directories')
        if scope == 'global' and not any(code_root.is_relative_to(r) for r in roots):
            roots.append(code_root)
    def inventory():
        return sorted({p for root in roots if root.exists() for p in root.rglob('*')
                       if p.is_file() and not any(part in ('.git', '.svn', '.hg')
                                                 for part in p.relative_to(project).parts)})
    paths = inventory()
    files, texts, gaps = {}, {}, []
    def rel(p):
        return p.relative_to(project).as_posix()
    for p in paths:
        if p.is_symlink() or not p.resolve().is_relative_to(project):
            gaps.append('Skipped linked file: ' + rel(p))
            continue
        try:
            raw = p.read_bytes()
            key = rel(p)
            entry = dict(sha256=hashlib.sha256(raw).hexdigest(), size_bytes=len(raw))
            files[key] = entry
            if p.suffix.lower() not in TEXT:
                continue
            try:
                text = raw.decode('utf-8-sig')
                if '\0' in text:
                    raise UnicodeError('binary content')
            except UnicodeError:
                gaps.append('Unreadable/binary reference source: ' + key)
                continue
            saved = 'raw/' + str(len(texts) + 1) + '.txt'
            (out / saved).write_bytes(raw)
            entry['snapshot'] = saved
            texts[key] = text
        except OSError as exc:
            gaps.append('Unreadable file: ' + rel(p) + ': ' + str(exc))
    index = defaultdict(list)
    for key, text in texts.items():
        if key.endswith('.meta'):
            match = re.search(r'^guid:\s*([a-fA-F0-9]{32})\s*$', text, re.M)
            if match:
                index[match[1].lower()].append(key[:-5])
    reverse_index = defaultdict(list)
    for guid, values in index.items():
        for key in values:
            reverse_index[key].append(guid)
    targets = sorted(p for p in target.rglob('*') if p.is_file() and p.suffix.lower() != '.meta')
    records, aliases = {}, defaultdict(set)
    for p in targets:
        key = rel(p)
        meta = texts.get(key + '.meta', '')
        suffix = p.suffix.lower()
        resource_type = (
            'prefab' if suffix == '.prefab' else
            'material' if suffix == '.mat' else
            'texture' if re.search(r'^TextureImporter:', meta, re.M)
            or suffix in TEXTURE_EXTENSIONS else 'other'
        )
        if selected_types and resource_type not in selected_types:
            continue
        guids = reverse_index[key]
        r = records[key] = dict(resource=key, resource_type=resource_type,
                                guid=guids[0] if len(guids) == 1 else None,
                                size_bytes=files.get(key, {}).get('size_bytes'),
                                incoming=[], dynamic_hints=[], protections=[])
        if len(guids) != 1 or len(index[guids[0]]) != 1:
            r['protections'].append('Missing or ambiguous metadata GUID')
        if p.suffix.lower() in CODE:
            r['protections'].append('Code/shader entry; filename is not a usage proof')
        for segment in ('Resources', 'StreamingAssets', 'Editor', 'Plugins', 'Gizmos'):
            if segment.lower() in [x.lower() for x in p.relative_to(project / 'Assets').parts[:-1]]:
                r['protections'].append('Special Unity directory: ' + segment)
        if re.search(r'^\s*assetBundleName:\s*\S+', meta, re.M):
            r['protections'].append('AssetBundle assignment')
        # Short names deliberately over-protect: wrappers/config keys may use them.
        names = {key, key.removeprefix('Assets/'), str(Path(key).with_suffix('')).replace('\\', '/'), p.name, p.stem}
        parts = key.split('/')
        for i, part in enumerate(parts[:-1]):
            if part.lower() == 'resources':
                names.add(str(Path('/'.join(parts[i+1:])).with_suffix('')).replace('\\', '/'))
        for name in names:
            if name:
                aliases[name].add(key)
    # A referenced folder (atlas packable, label or config) can include descendants.
    folder_targets = {}
    for values in index.values():
        for key in values:
            if (project / key).is_dir():
                folder_targets[key] = [r for r in records if r.startswith(key + '/')]
    dynamic_calls = []
    # One token pass, rather than scanning the whole project once per asset.
    strings = re.compile(r'[\w./\\:@+ -]+', re.UNICODE)
    for source, text in texts.items():
        for line, snippet in enumerate(text.splitlines(), 1):
            ev = dict(file=source, line=line, snippet=snippet, sha256=files[source]['sha256'])
            if Path(source).suffix.lower() in {'.cs', '.lua'} and LOAD.search(snippet):
                dynamic_calls.append(ev)
            for match in GUID.finditer(snippet):
                for key in index.get(match[1].lower(), []):
                    if key in records and source not in (key, key + '.meta'):
                        records[key]['incoming'].append(ev)
                    if source != key + '.meta':
                        for child in folder_targets.get(key, []):
                            records[child]['incoming'].append(dict(ev, via_folder=key))
            hits = set()
            for token in strings.findall(snippet):
                token = token.strip().replace('\\', '/')
                hits.update(aliases.get(token, ()))
                # YAML/config values and unquoted paths often follow a colon.
                if ': ' in token:
                    hits.update(aliases.get(token.split(': ', 1)[1].strip(), ()))
            for key in hits:
                if source not in (key, key + '.meta'):
                    records[key]['dynamic_hints'].append(ev)
    for r in records.values():
        r['status'] = ('referenced' if r['incoming'] else 'dynamic-or-config-hint' if r['dynamic_hints']
                       else 'protected' if r['protections'] else 'unused-candidate')
    if scope == 'local':
        gaps.append('Local scope only: references and loading hints outside target were not searched; candidates are not project-wide unused assets.')
    gaps.extend([
        'Lexical scan only; MCP/Editor/runtime dependency APIs were not executed.',
        'Computed paths, custom wrappers, reflection, remote catalogs/configs and encrypted tables require manual verification.',
        'Binary/imported assets can contain dependencies not visible in text; no candidate is proven safe to delete.',
        'Package availability and external package links require manual verification; package cache is scanned only when present.',
        'GUID matches include comments/disabled entries; string hints are conservative and do not prove runtime loading.',
    ])
    # Refuse to publish a mixed-time inventory.
    current = inventory()
    if current != paths:
        raise ValueError('file inventory changed during scan; rerun to a new output directory')
    for key, entry in files.items():
        if hashlib.sha256((project / key).read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('source changed during scan: ' + key)
    rows = list(records.values())
    candidates = [r for r in rows if r['status'] == 'unused-candidate']
    data = dict(schema_version=1, mode='unused-resource-search', project=str(project), target=rel(target),
                scope=scope, selected_resource_types=selected_types, reference_roots=[rel(r) for r in roots],
                files=files, coverage=dict(inventory_files=len(paths), hashed_files=len(files), text_sources=len(texts),
                                          target_resources=len(rows), candidates=len(candidates)),
                coverage_gaps=gaps, dynamic_calls=dynamic_calls, resources=rows,
                unused_candidates=candidates, conclusion='needs-verification')
    (out / 'raw' / 'usage-scan.json').write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    visible_count = len(visible_rows(rows, 'resource'))
    candidates = visible_rows(candidates, 'resource')
    gaps = [gap for gap in gaps if not excluded_from_output(gap)]
    published = {key: value for key, value in data.items()
                 if key not in ('resources', 'files', 'dynamic_calls')}
    published.update(unused_candidates=candidates, coverage_gaps=gaps,
                     coverage=dict(data['coverage'], target_resources=visible_count,
                                   candidates=len(candidates)))
    published = redact_output(published)
    candidates = published['unused_candidates']
    (out / 'unused-resources.json').write_text(json.dumps(published, ensure_ascii=False, indent=2), encoding='utf-8')
    with (out / 'unused-resources.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['resource', 'guid', 'size_bytes', 'status'])
        writer.writerows([r[k] for k in ('resource', 'guid', 'size_bytes', 'status')] for r in candidates)
    esc = lambda x: html.escape(str(x), quote=True)
    body = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>未使用资源候选</title>',
            '<h1>未使用资源候选（待核证）</h1>', '<p>' + esc(published['coverage']) + '</p>',
            '<p>引用检索范围：' + esc(scope) + '；根目录：' + esc(published['reference_roots']) + '</p>',
            '<p>所选范围内无静态 GUID 引用、无路径/名称线索、无已识别保护规则命中。局部结果不代表全项目未使用。不能直接据此删除。</p>',
            '<h2>覆盖缺口</h2>', *['<p>' + esc(g) + '</p>' for g in gaps],
            '<h2>候选列表</h2><table><tr><th>资源</th><th>GUID</th><th>字节</th></tr>']
    body.extend('<tr>' + ''.join('<td>' + esc(r[k]) + '</td>' for k in ('resource', 'guid', 'size_bytes')) + '</tr>' for r in candidates)
    body.append('</table></html>')
    (out / 'unused-resources.html').write_text('\n'.join(body), encoding='utf-8')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--scope', choices=('local', 'global'), required=True)
    parser.add_argument('--resource-type', choices=SCAN_TYPES, action='append')
    args = parser.parse_args()
    try:
        scan_unused(args.project, args.target, args.out, scope=args.scope, resource_types=args.resource_type)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    published = json.loads((args.out / 'unused-resources.json').read_text(encoding='utf-8'))
    print(json.dumps(published['coverage']))


if __name__ == '__main__':
    main()

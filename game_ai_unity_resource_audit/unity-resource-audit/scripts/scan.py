"""Scan Unity text assets, preserve MCP/source evidence and produce a draft audit.
Requires PyYAML. Code verification is opt-in via explicit receiver bindings.
"""
import argparse
import datetime
import json
import re
import subprocess
import uuid
from pathlib import Path
import yaml
from audit_core import digest, coverage

TEXT_ASSETS = {'.prefab', '.unity', '.asset', '.mat', '.controller', '.anim', '.overridecontroller', '.spriteatlas', '.shader'}
BLOCK = re.compile(r'^--- !u!(\d+) &(-?\d+)(?: stripped)?\s*$', re.M)
REF = re.compile(r'\{\s*fileID:\s*(-?\d+)(?:,\s*guid:\s*([a-fA-F0-9]{32}),\s*type:\s*\d+)?\s*\}')
CALL = re.compile(r'(?P<receiver>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\.Find\(\s*(?P<argument>[^\n;]*?)\)(?:\.GetComponent<(?P<component>[\w.]+)>\(\))?')
CLASS = {4:'Transform', 224:'RectTransform', 212:'SpriteRenderer', 23:'MeshRenderer', 33:'MeshFilter', 20:'Camera', 108:'Light', 223:'Canvas'}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def scan(project, target, out, server, node, bindings=None, code_root=None, static_only=False, selected_resources=None):
    project, target, out = Path(project).resolve(), Path(target).resolve(), Path(out).resolve()
    if not (project/'Assets').is_dir() or not (project/'ProjectSettings').is_dir():
        raise ValueError('project requires Assets and ProjectSettings')
    if not target.is_relative_to(project/'Assets') or not target.exists():
        raise ValueError('target must exist under project Assets')
    code_root=Path(code_root).resolve() if code_root else target.parent if target.is_file() else target
    if not code_root.is_relative_to(project) or not code_root.is_dir():
        raise ValueError('code root must be an existing directory under project')
    if out.exists():
        raise ValueError('output must be a new directory')
    if out.is_relative_to(project):
        raise ValueError('output must be outside source project')
    out.mkdir(parents=True)
    (out/'raw').mkdir()
    s = dict(schema_version=2, scan_id=uuid.uuid4().hex, project=str(project), targets=[], references=[], code_candidates=[], files={}, evidence={}, calls=[], nodes=[], resources=[], coverage_gaps=[])
    findings=[]
    def gap(message):
        if message not in s['coverage_gaps']: s['coverage_gaps'].append(message)
    def snapshot(p):
        p=Path(p).resolve(); key=str(p.relative_to(project)).replace('\\','/')
        raw=p.read_bytes(); h=digest(raw)
        if key in s['files']:
            if s['files'][key]['sha256'] != h: raise ValueError('source changed during scan: '+key)
        else:
            saved='raw/source-'+str(len(s['files'])+1)+'.txt'
            (out/saved).write_bytes(raw)
            s['files'][key]=dict(absolute=str(p), snapshot=saved, sha256=h)
        return key,raw.decode('utf-8-sig')
    def evidence(p, line, guid=None, file_id=None, field=None):
        key,text=snapshot(p); lines=text.splitlines(); end=line
        if not 1 <= line <= len(lines): raise ValueError('invalid evidence line')
        eid='E'+str(len(s['evidence'])+1)
        ev=dict(id=eid,file=key,sha256=s['files'][key]['sha256'],line_start=line,line_end=end,snippet=lines[line-1],guid=guid,file_id=file_id,field=field,call_id=None)
        s['evidence'][eid]=ev
        return ev
    def issue(category, title, resource, location, actual, ev, status='confirmed', node_path='not applicable', expected='Valid reference/path/component'):
        findings.append(dict(id='R'+str(len(findings)+1),status=status,severity='high',category=category,title=title,resource=resource,node=node_path,location=location,expected=expected,actual=actual,trigger_impact='When this resource or call is used, binding/rendering may fail; validate the affected feature.',suggestion='Restore the intended object/reference or correct the binding using verified project evidence.',evidence=ev))
    # Capture settings and dependencies as part of the exact scan snapshot.
    for p in (project/'ProjectSettings/ProjectVersion.txt', project/'Packages/manifest.json', project/'Packages/packages-lock.json'):
        if p.is_file(): snapshot(p)
    roots=[project/'Assets', project/'Packages', project/'Library/PackageCache']
    index={}; index_complete=True
    manifest=project/'Packages/manifest.json'
    if manifest.is_file():
        dependencies=json.loads(manifest.read_text(encoding='utf-8-sig')).get('dependencies',{})
        lock=project/'Packages/packages-lock.json'
        if lock.is_file():
            dependencies={**dependencies,**json.loads(lock.read_text(encoding='utf-8-sig')).get('dependencies',{})}
        for name in dependencies:
            if not (project/'Packages'/name).exists() and not list((project/'Library/PackageCache').glob(name+'@*')):
                index_complete=False; gap('Package unavailable: '+name)
    else:
        index_complete=False; gap('Package manifest unavailable; unresolved GUIDs require verification')
    for root in roots:
        if not root.exists(): continue
        for p in sorted(root.rglob('*.meta')):
            if p.is_symlink(): gap('Symlink metadata omitted: '+str(p)); index_complete=False; continue
            try:
                key,text=snapshot(p)
                m=re.search(r'^guid:\s*([a-fA-F0-9]{32})\s*$',text,re.M)
                if m: index.setdefault(m[1].lower(),[]).append(p.with_suffix(''))
            except (OSError,UnicodeError) as exc:
                index_complete=False; gap('Metadata unreadable: '+str(p)+': '+str(exc))
    reported_conflicts=set()
    def conflict(guid):
        paths=index.get(guid,[])
        if len(paths)>1 and guid not in reported_conflicts:
            reported_conflicts.add(guid)
            evs=[]
            for path in paths:
                meta=Path(str(path)+'.meta'); _,text=snapshot(meta)
                line=next(i+1 for i,line in enumerate(text.splitlines()) if re.match(r'^guid:',line))
                evs.append(evidence(meta,line,guid))
            issue('guid-conflict','Duplicate GUID',str(paths[0].relative_to(project)),guid,'Multiple asset paths share this GUID',evs)
    candidates = (
        [project / resource for resource, kind in selected_resources.items() if kind != 'texture']
        if selected_resources is not None
        else [target] if target.is_file() else target.rglob('*')
    )
    queue = sorted(p for p in candidates if p.is_file() and p.suffix.lower() in TEXT_ASSETS)
    if not queue and selected_resources is None:
        gap('No supported target assets found')
    s['metadata_inventory']=sorted(str(p.resolve()) for root in roots if root.exists() for p in root.rglob('*.meta'))
    seen=set(); trees={}; pending_local=[]
    while queue:
        p=queue.pop(0).resolve()
        if p in seen: continue
        seen.add(p)
        for own_guid, own_paths in index.items():
            if p in own_paths: conflict(own_guid)
        key=str(p.relative_to(project)).replace('\\','/')
        resource=dict(file=key,status='failed'); s['resources'].append(resource)
        if p.suffix.lower() in {'.prefab','.unity','.asset'}: s['targets'].append(dict(file=key,status='failed'))
        try: key,text=snapshot(p)
        except (OSError,UnicodeError) as exc: gap('Asset unreadable: '+str(p)+': '+str(exc)); continue
        resource['status']='success'
        headers=list(BLOCK.finditer(text)); objects={}; effective=True
        try:
            for i, h in enumerate(headers):
                data=yaml.safe_load(text[h.end():headers[i+1].start() if i+1<len(headers) else len(text)])
                body=next(iter(data.values())) if data else {}
                objects[h[2]]=dict(class_id=int(h[1]),data=body,line=text.count('\n',0,h.start())+2)
                if h[1]=='1001' or 'stripped' in h[0]: effective=False
        except (yaml.YAMLError,AttributeError,TypeError) as exc:
            gap('YAML parse failed: '+key+': '+str(exc)); objects={}; effective=False; resource['status']='failed'
        if not effective: gap('Effective nested/variant structure unresolved: '+key)
        gos={oid:o for oid,o in objects.items() if o['class_id']==1}
        transforms={oid:o for oid,o in objects.items() if o['class_id'] in (4,224)}
        go_to_t={str(o['data'].get('m_GameObject',{}).get('fileID')):oid for oid,o in transforms.items()}
        def hierarchy(go, visited=None):
            visited=set() if visited is None else visited
            if go in visited: raise ValueError('transform cycle')
            visited.add(go); t=transforms.get(go_to_t.get(go)); name=gos[go]['data'].get('m_Name',go)
            if t is None: raise ValueError('missing transform')
            parent=str(t['data'].get('m_Father',{}).get('fileID',0))
            if parent=='0': return name
            if parent not in transforms: raise ValueError('unresolved parent')
            parent_go=str(transforms[parent]['data']['m_GameObject']['fileID'])
            return hierarchy(parent_go,visited)+'/'+name
        nodes=[]
        for go,o in gos.items():
            try: path=hierarchy(go)
            except (ValueError,KeyError): effective=False; gap('Unresolved hierarchy: '+key); continue
            components=[]
            for oid,c in objects.items():
                if str(c['data'].get('m_GameObject',{}).get('fileID')) != go: continue
                typ=CLASS.get(c['class_id'])
                if c['class_id']==114:
                    guid=str(c['data'].get('m_Script',{}).get('guid',''))
                    paths=index.get(guid,[])
                    typ=paths[0].stem if len(paths)==1 and paths[0].suffix=='.cs' else None
                components.append(dict(file_id=oid,class_id=c['class_id'],type=typ))
            n=dict(resource=key,file_id=go,path=path,components=components,evidence=evidence(p,o['line']))
            nodes.append(n); s['nodes'].append(n)
        trees[key]=(nodes,effective)
        for match in REF.finditer(text):
            fid=match[1]; guid=match[2].lower() if match[2] else None
            line=text.count('\n',0,match.start())+1
            ev=evidence(p,line,guid,fid,text.splitlines()[line-1].split(':')[0].strip())
            entry=dict(resource=key,file_id=fid,guid=guid,evidence_id=ev['id'],status='unverified')
            s['references'].append(entry)
            if fid == '0':
                entry['status'] = 'null'
                # Material shader is required. Empty texture slots are legal.
                material_shader = (
                    p.suffix.lower() == '.mat'
                    and ev['field'] == 'm_Shader'
                    and any(obj['class_id'] == 21 for obj in objects.values())
                )
                if material_shader:
                    entry['status'] = 'missing'
                    issue('missing-reference', 'Material shader is unassigned', key,
                          f'{key}:{line}', 'm_Shader has fileID 0', [ev])
                continue
            if not guid:
                if fid in objects: entry['status']='resolved'
                elif effective and headers:
                    entry['status']='missing'; issue('missing-reference','Dangling local fileID',key,f'{key}:{line}',fid+' absent from serialized object table',[ev])
                continue
            if guid.startswith('0000000000000000'): entry['status']='builtin'; continue
            paths=index.get(guid,[])
            if len(paths)>1: conflict(guid); entry['status']='conflict'; continue
            if not paths:
                if index_complete:
                    entry['status']='missing'; issue('missing-reference','Unresolved external GUID',key,f'{key}:{line}',guid+' absent from complete metadata index',[ev])
                else: gap('Unresolved GUID with incomplete package index: '+guid)
                continue
            dep=paths[0]
            if not dep.is_file():
                # Folder references (e.g. atlas packables) are valid.
                if dep.is_dir(): entry['status']='resolved'; continue
                entry['status']='missing'; issue('missing-reference','Asset file absent',key,f'{key}:{line}',str(dep)+' absent despite metadata',[ev,evidence(Path(str(dep)+'.meta'),2,guid)])
                continue
            if dep.suffix.lower() in TEXT_ASSETS: queue.append(dep)
            if dep.suffix.lower()=='.prefab' and fid=='100100000':
                entry['status']='unverified'; gap('Prefab source virtual fileID requires Editor verification: '+key); continue
            if dep.suffix.lower() in ('.prefab','.unity','.asset','.mat'):
                # Verify external local IDs only against complete text object tables.
                pending_local.append((entry,dep,ev,key,line))
            else: gap('Imported/external subasset fileID not verified: '+str(dep.relative_to(project)))
    for entry,dep,ev,key,line in pending_local:
        try:
            dep_key,dep_text=snapshot(dep)
            ids={h[2] for h in BLOCK.finditer(dep_text)}
            if entry['file_id'] in ids: entry['status']='resolved'
            elif ids and dep_key in trees and trees[dep_key][1]:
                entry['status']='missing'; issue('missing-reference','External fileID absent',key,f'{key}:{line}','Target YAML object table has no fileID '+entry['file_id'],[ev,evidence(dep,1)])
            else: gap('External fileID requires importer/effective-instance verification: '+dep_key)
        except (OSError,UnicodeError) as exc: gap('Dependency unreadable: '+str(exc))
    review_scripts = selected_resources is None or 'prefab' in selected_resources.values()
    bindings = [dict(binding, _used=False) for binding in bindings or []
                if selected_resources is None or selected_resources.get(binding['resource']) == 'prefab']
    # Hot-update source may live in Game/Scripts outside Assets.
    for p in sorted(code_root.rglob('*')) if review_scripts else ():
        if p.suffix not in ('.cs','.lua') or not p.is_file(): continue
        try: key,text=snapshot(p)
        except (OSError,UnicodeError): gap('Code unreadable: '+str(p)); continue
        for match in CALL.finditer(text):
            line=text.count('\n',0,match.start())+1; ev=evidence(p,line,field='Find')
            candidate=dict(id='C'+str(len(s['code_candidates'])+1),file=key,line=line,receiver=match['receiver'],expression=match[0],status='pending',evidence_id=ev['id'])
            s['code_candidates'].append(candidate)
            matches=[b for b in bindings if b['code']==key and b['receiver']==match['receiver'] and b.get('line')==line]
            if len(matches)!=1: continue
            if matches[0].get('api')!='Transform.Find' or matches[0].get('semantic_reviewed') is not True: continue
            b=matches[0]; b['_used']=True
            # Bindings are explicit audit assertions with a source location, not inferred from names.
            b_ev=evidence(project/b['mapping_file'],b['mapping_line'],field='resource mapping assertion')
            nodes,effective=trees.get(b['resource'],([],False))
            if not effective or not re.fullmatch(r'"[^"\\]*"',match['argument'].strip()): continue
            start=[n for n in nodes if n['file_id']==str(b['root_file_id'])]
            if len(start)!=1: continue
            base=start[0]; path=base['path']+'/'+match['argument'].strip()[1:-1]
            candidate.update(resource=b['resource'], root_file_id=str(b['root_file_id']), resolved_path=path, mapping_evidence_id=b_ev['id'])
            hits=[n for n in nodes if n['path']==path]
            # Any duplicate path prefix makes lookup ambiguous.
            prefixes=['/'.join(path.split('/')[:i]) for i in range(1,len(path.split('/'))+1)]
            if any(sum(n['path']==prefix for n in nodes)>1 for prefix in prefixes): continue
            candidate['status']='verified'
            candidate['path_match']=bool(hits)
            if not hits:
                issue('code-path','Lookup path absent',b['resource'],f'{key}:{line}',path+' absent from effective hierarchy',[ev,b_ev,base['evidence']],node_path=path)
            elif match['component']:
                expected=match['component']; types=[c['type'] for c in hits[0]['components']]
                if expected in types or (expected=='Transform' and 'RectTransform' in types): continue
                # Unknown script/assignability must not become a false missing-component finding.
                if None in types or expected not in set(CLASS.values()): candidate['status']='pending'; continue
                issue('missing-component','Component absent on lookup result',b['resource'],f'{key}:{line}',expected+' absent',[ev,b_ev,hits[0]['evidence']],node_path=path)
    if any(c['status']=='pending' for c in s['code_candidates']): gap('Code candidates pending mapping, dynamic-path, wrapper or type verification')
    if review_scripts:
        gap('Code enumeration is lexical Find candidates only; other APIs, preprocessor branches, comments and wrappers require semantic review')
    for b in bindings:
        if not b['_used']: gap('Unused binding: '+str({k:v for k,v in b.items() if k!='_used'}))
    # MCP calls and raw source evidence remain independent. Static-only never counts as parsed.
    requests=[dict(id='M1',name='init_unity_project',arguments=dict(projectPath=str(project)))]
    for t in s['targets']:
        requests.append(dict(id='M'+str(len(requests)+1),name='parse_unity_file',arguments=dict(filePath=str(project/t['file']),config=dict(preset='standard',includeNullReferences=True,includeDefaultValues=True,includeDisabledObjects=True,arrayMaxElements=100000))))
    results={}
    if static_only: gap('MCP not executed (explicit static-only mode)')
    else:
        write(out/'requests.json',requests)
        try:
            result=subprocess.run([str(node),str(Path(__file__).with_name('mcp_bridge.mjs')),str(server),str(out/'requests.json'),str(out/'results.jsonl')],timeout=65*max(len(requests),1),capture_output=True)
            (out/'raw/bridge-stderr.txt').write_bytes(result.stderr)
            if result.returncode: gap('MCP bridge failed; inspect raw/bridge-stderr.txt')
        except (OSError,subprocess.TimeoutExpired) as exc: gap('MCP execution failed: '+str(exc))
        if (out/'results.jsonl').exists():
            for line in (out/'results.jsonl').read_text(encoding='utf-8').splitlines():
                row=json.loads(line); results[row['id']]=row
    for request in requests:
        row=results.get(request['id'],dict(id=request['id'],status='failed',error='No MCP result'))
        raw='raw/'+request['id']+'.json'; write(out/raw,dict(request=request,response=row))
        s['calls'].append(dict(id=request['id'],name=request['name'],arguments=request['arguments'],status=row['status'],raw=raw,sha256=digest((out/raw).read_bytes())))
        if request['name']=='parse_unity_file':
            t=next(t for t in s['targets'] if str(project/t['file'])==request['arguments']['filePath'])
            serialized=json.dumps(row.get('result',{}))
            truncated=bool(re.search(r'\b(truncated|omitted|more elements)\b',serialized,re.I))
            t['status']='truncated' if truncated and row['status']=='success' else row['status']
            if t['status']!='success': gap('MCP '+t['status']+': '+t['file'])
            for ev in s['evidence'].values():
                if ev['file']==t['file']: ev['call_id']=request['id']
    # Ensure source bytes have not changed while MCP scanned them.
    for key,f in s['files'].items():
        if not Path(f['absolute']).is_file() or digest(Path(f['absolute']).read_bytes())!=f['sha256']: raise ValueError('Source changed during scan: '+key)
    current_meta=sorted(str(p.resolve()) for root in roots if root.exists() for p in root.rglob('*.meta'))
    if current_meta!=s['metadata_inventory']: raise ValueError('Metadata inventory changed during scan')
    write(out/'guid-index.json',{g:[str(p.relative_to(project)).replace('\\','/') for p in ps] for g,ps in index.items()})
    version='not a Git worktree'
    unity=project/'ProjectSettings/ProjectVersion.txt'
    unity_version=unity.read_text(encoding='utf-8-sig').strip() if unity.is_file() else 'Unity version unavailable'
    try:
        commit=subprocess.run(['git','-C',str(project),'rev-parse','HEAD'],capture_output=True,text=True,timeout=10)
        if commit.returncode==0:
            dirty=subprocess.run(['git','-C',str(project),'status','--porcelain'],capture_output=True,text=True,timeout=10)
            version=commit.stdout.strip()+(' dirty' if dirty.stdout else ' clean')
    except (OSError,subprocess.TimeoutExpired): pass
    s['coverage']=coverage(s); write(out/'scan.json',s)
    report=dict(schema_version=2,scan_id=s['scan_id'],project=str(project),version=version+'; '+unity_version+'; source hashes in scan.json',generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope=str(target)+'; code='+str(code_root),coverage=coverage(s),coverage_gaps=s['coverage_gaps'],findings=findings)
    write(out/'audit.json',report)
    return s,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',required=True,type=Path); p.add_argument('--target',required=True,type=Path); p.add_argument('--out',required=True,type=Path)
    p.add_argument('--server',default='D:/WorkSpace/unity-prefab-parser-mcp'); p.add_argument('--node',default='D:/Nodejs/node.exe')
    p.add_argument('--code-root',type=Path); p.add_argument('--bindings',type=Path); p.add_argument('--static-only',action='store_true')
    a=p.parse_args(); bindings=json.loads(a.bindings.read_text(encoding='utf-8-sig')) if a.bindings else None
    try:
        s,r=scan(a.project,a.project/a.target,a.out,a.server,a.node,bindings,a.code_root,a.static_only)
        from render_report import render
        (a.out/'resource-audit.html').write_text(render(r,a.out),encoding='utf-8')
        print(json.dumps(dict(output=str(a.out),coverage=s['coverage'],findings=len(r['findings']))))
    except (ValueError,OSError) as exc: p.error(str(exc))


if __name__=='__main__': main()

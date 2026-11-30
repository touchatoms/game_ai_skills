import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_directory import supplement_mcp, assemble, render_unified, run
from unused_resources import scan_unused


class DirectoryTests(unittest.TestCase):
    def test_every_resource_attempted_and_mcp_failure_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            inventory={'resources':[{'resource':'Assets/A.prefab'}, {'resource':'Assets/B.png'}]}
            scan={'targets':[{'file':'Assets/A.prefab','status':'success'}]}
            def bridge(args, **kwargs):
                requests=json.loads(Path(args[-2]).read_text(encoding='utf-8'))
                self.assertEqual(requests[-1]['arguments']['filePath'],str(root/'Assets/B.png'))
                Path(args[-1]).write_text(json.dumps({'id':'I1','status':'failed','error':'unsupported image'})+'\n',encoding='utf-8')
                return type('Result',(),{'stderr':b''})()
            with patch('audit_directory.subprocess.run',side_effect=bridge):
                rows=supplement_mcp(root,inventory,scan,root,'server','node')
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[1]['status'],'failed')
            self.assertIn('unsupported image',(root/rows[1]['evidence']).read_text())

    def test_unified_report_contains_all_conclusion_groups(self):
        missing={'category':'missing-reference','title':'Missing material','status':'confirmed'}
        mismatch={'category':'code-path','title':'Missing child','status':'confirmed'}
        scan={'scan_id':'x','code_candidates':[{'file':'Game/Panel.cs','status':'pending'}]}
        audit={'project':'project','coverage':{},'coverage_gaps':[],'findings':[missing,mismatch]}
        usage={'target':'Assets/UI','resources':[{'resource':'Assets/UI/unused.png'}],
               'unused_candidates':[{'resource':'Assets/UI/unused.png'}],'dynamic_calls':[],'coverage_gaps':[]}
        d, _ = assemble(scan,audit,usage,[{'resource':'Assets/UI/unused.png','status':'failed'}])
        self.assertEqual(d['missing_resources_or_materials'],[missing])
        self.assertEqual(d['script_path_mismatches'],[mismatch])
        self.assertFalse(d['script_review_complete'])
        text=render_unified(d)
        self.assertNotIn('script_lookups', d)
        self.assertNotIn('resources', d)
        self.assertNotIn('mcp_inventory', d)
        self.assertNotIn('MCP 全量文件处理结果', text)
        self.assertIn('id="issues"', text)
        self.assertIn('id="pending"', text)
        self.assertNotIn('dynamic_load_calls', d)
        self.assertNotIn('全部目录资源的引用与动态加载线索', text)
        self.assertNotIn('Game/Panel.cs', text)
        self.assertNotIn('绑定脚本查找核对明细', text)
        for item in ('Missing material','Missing child','unused.png','所选范围内未发现引用'):
            self.assertIn(item,text)
        self.assertTrue(d['coverage_gaps'])

    def test_game_loader_excludes_resource_from_unused_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); project=root/'project'; target=project/'Assets/Art'
            target.mkdir(parents=True); (project/'ProjectSettings').mkdir()
            (target/'Dynamic.png').write_bytes(b'x')
            (target/'Dynamic.png.meta').write_text('guid: '+'1'*32+'\n')
            game=project/'Game/Scripts'; game.mkdir(parents=True)
            (game/'Loader.cs').write_text('Resources.Load("Dynamic");')
            data=scan_unused(project,target,root/'out')
            self.assertEqual(data['unused_candidates'],[])
            self.assertEqual(data['resources'][0]['status'],'dynamic-or-config-hint')
            self.assertEqual(data['dynamic_calls'][0]['file'],'Game/Scripts/Loader.cs')

    def test_classified_problems_and_reviewed_redundancy(self):
        material = 'Assets/UI/Example.mat'
        prefab = 'Assets/UI/Panel.prefab'
        texture = 'Assets/UI/Unused.png'
        resources = [
            dict(resource=material, resource_type='material'),
            dict(resource=prefab, resource_type='prefab'),
            dict(resource=texture, resource_type='texture', status='unused-candidate'),
        ]
        findings = [
            dict(resource=material, category='missing-reference', status='confirmed',
                 evidence=[dict(file=material, field=field)])
            for field in ('m_Shader', 'm_Texture')
        ]
        findings.append(dict(resource=prefab, category='missing-component', status='confirmed'))
        findings.append(dict(resource=prefab, category='code-path', status='needs-verification'))
        scan = dict(scan_id='fixture', code_candidates=[])
        audit = dict(project='project', findings=findings, coverage={}, coverage_gaps=[])
        usage = dict(target='Assets/UI', scope='global', resources=resources,
                     unused_candidates=[resources[-1]], dynamic_calls=[], coverage_gaps=[])
        report, redundant = assemble(scan, audit, usage, [], {texture: 'Reviewed loader and registry.'})
        groups = report['resource_types']
        self.assertEqual(
            [f['check'] for f in groups['material']['problem_resources'][0]['findings']],
            ['missing-shader', 'missing-texture'],
        )
        self.assertEqual(groups['prefab']['problem_resources'][0]['resource'], prefab)
        self.assertEqual(redundant['texture'][0]['status'], 'redundant')
        self.assertNotIn('redundant_resources', groups['texture'])
        self.assertEqual(groups['prefab']['pending_findings'][0]['resource'], prefab)
        self.assertEqual(report['no_reference_or_dynamic_load_candidates'], [])
        self.assertEqual(groups['texture']['pending_redundancy'], [])
        with self.assertRaises(ValueError):
            assemble(scan, audit, usage, [], {prefab: 'Not a candidate.'})
        local_usage = dict(usage, scope='local')
        with self.assertRaises(ValueError):
            assemble(scan, audit, local_usage, [], {texture: 'Local review.'})
        pending = assemble(scan, audit, local_usage, [])[0]['resource_types']['texture']
        self.assertEqual(pending['pending_redundancy'], [resources[-1]])

    def test_texture_selection_keeps_material_references_and_code_hints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / 'project'
            target = project / 'Assets/Art'
            target.mkdir(parents=True)
            (project / 'ProjectSettings').mkdir()
            for name, guid in (('Static.png', '1' * 32), ('Runtime.png', '2' * 32)):
                (target / name).write_bytes(b'texture')
                (target / (name + '.meta')).write_text('guid: ' + guid + '\n')
            mat = target / 'UsesStatic.mat'
            mat.write_text('m_Texture: {fileID: 2800000, guid: ' + '1' * 32 + ', type: 3}\n')
            (target / 'Loader.cs').write_text('Resources.Load("Runtime");')
            usage = scan_unused(project, target, root / 'out', scope='local',
                                resource_types=['texture'])
            rows = {row['resource']: row for row in usage['resources']}
            self.assertEqual(usage['selected_resource_types'], ['texture'])
            self.assertEqual(set(rows), {'Assets/Art/Static.png', 'Assets/Art/Runtime.png'})
            self.assertEqual(rows['Assets/Art/Static.png']['incoming'][0]['file'],
                             'Assets/Art/UsesStatic.mat')
            self.assertEqual(rows['Assets/Art/Runtime.png']['status'], 'dynamic-or-config-hint')
            self.assertEqual(usage['unused_candidates'], [])

    def test_output_excludes_amplify_tree_but_keeps_its_reference_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / 'project'
            art = project / 'Assets/Art'
            hidden = art / 'AmplifyShaderEditor'
            visible = art / 'AmplifyShaderEditorTools'
            hidden.mkdir(parents=True)
            visible.mkdir()
            (project / 'ProjectSettings').mkdir()
            for folder, name, guid in (
                (visible, 'Used.png', 'a' * 32), (hidden, 'Hidden.png', 'b' * 32)
            ):
                (folder / name).write_bytes(b'texture')
                (folder / (name + '.meta')).write_text('guid: ' + guid + '\n')
            (hidden / 'UsesTexture.mat').write_text(
                '%YAML 1.1\n--- !u!21 &2100000\nMaterial:\n'
                '  m_Shader: {fileID: 0}\n  m_SavedProperties:\n'
                '    m_TexEnvs:\n    - _MainTex:\n'
                '        m_Texture: {fileID: 2800000, guid: ' + 'a' * 32 + ', type: 3}\n'
            )
            out = root / 'out'
            report = run(project, art, out, None, server='missing-server', node='missing-node',
                         resource_types=['material', 'texture'])
            raw = json.loads((out / 'usage/raw/usage-scan.json').read_text(encoding='utf-8'))
            row = next(row for row in raw['resources'] if row['resource'].endswith('AmplifyShaderEditorTools/Used.png'))
            inventory = json.loads((out / 'raw/mcp-inventory.json').read_text(encoding='utf-8'))
            self.assertTrue(any(item['resource'] == row['resource'] for item in inventory))
            self.assertEqual(row['status'], 'referenced')
            self.assertTrue(row['incoming'][0]['file'].endswith('UsesTexture.mat'))
            self.assertEqual(report['coverage']['directory_resources'], 1)
            self.assertEqual(report['resource_types']['texture']['pending_redundancy'], [])
            for name in ('audit.json', 'resource-audit.html', 'usage/unused-resources.json',
                         'usage/unused-resources.html', 'usage/unused-resources.csv',
                         'references/report.json', 'references/resource-audit.html'):
                contents = (out / name).read_text(encoding='utf-8-sig')
                self.assertNotIn('AmplifyShaderEditor/', contents, name)
                self.assertNotIn('UsesTexture.mat', contents, name)
            scan = json.loads((out / 'references/raw/audit.json').read_text(encoding='utf-8'))
            self.assertTrue(any(f['resource'].endswith('UsesTexture.mat') for f in scan['findings']))
            self.assertEqual(report['resource_types']['material']['problem_resources'], [])
            render_path = out / 'references'
            from render_report import render
            render(scan, render_path)

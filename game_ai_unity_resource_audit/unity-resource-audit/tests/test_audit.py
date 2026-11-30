import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from scan import scan
from render_report import render
from audit_core import coverage
from fixture_project import make_project

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.project=self.root/'project'
        self.bindings=make_project(self.project)
        self.out=self.root/'scan'
        self.s,self.r=scan(self.project,self.project/'Assets',self.out,None,None,self.bindings,static_only=True)
    def test_material_texture_and_code_defects(self):
        cats=[f['category'] for f in self.r['findings']]
        self.assertEqual(cats.count('missing-reference'),3)
        self.assertEqual(cats.count('code-path'),1)
        self.assertEqual(cats.count('missing-component'),1)
        render(self.r,self.out)
    def test_null_material_shader_is_reported_but_empty_texture_slot_is_valid(self):
        path = self.project / 'Assets/Fixtures/Unassigned.mat'
        path.write_text(
            '%YAML 1.1\n--- !u!21 &2100000\nMaterial:\n'
            '  m_Shader: {fileID: 0}\n  m_SavedProperties:\n'
            '    m_TexEnvs:\n    - _MainTex:\n        m_Texture: {fileID: 0}\n',
            encoding='utf-8',
        )
        out = self.root / 'unassigned'
        _, audit = scan(self.project, self.project/'Assets', out, None, None, static_only=True)
        fields = [f['evidence'][0]['field'] for f in audit['findings']
                  if f['resource'] == 'Assets/Fixtures/Unassigned.mat']
        self.assertEqual(fields, ['m_Shader'])
        render(audit, out)

    def test_null_and_inactive_transform_find_not_reported(self):
        self.assertFalse(any(f['category']=='missing-reference' and f['resource'].endswith('/Panel.prefab') for f in self.r['findings']))
        self.assertFalse(any(f['location'].endswith('.cs:6') for f in self.r['findings']))
    def test_dynamic_and_variant_remain_pending(self):
        self.assertEqual(self.s['code_candidates'][-1]['status'],'pending')
        self.assertTrue(any('variant' in g for g in self.s['coverage_gaps']))
    def test_coverage_denominators(self):
        c=self.r['coverage']; self.assertEqual(c['parsed'],0); self.assertGreater(c['failed'],0)
        self.assertEqual(c['code_candidates'],4); self.assertEqual(c['code_verified'],3)
        self.assertEqual(c['code_pending'],1)
    def test_unknown_evidence_rejected(self):
        bad=copy.deepcopy(self.r); bad['findings'][0]['evidence'][0]['id']='invented'
        with self.assertRaises(ValueError): render(bad,self.out)
    def test_changed_line_rejected(self):
        bad=copy.deepcopy(self.r); bad['findings'][0]['evidence'][0]['line_start']=999999
        with self.assertRaises(ValueError): render(bad,self.out)
    def test_changed_source_rejected(self):
        p=self.project/'Assets/Fixtures/Panel.prefab'; p.write_text(p.read_text()+'\n',encoding='utf-8')
        with self.assertRaises(ValueError): render(self.r,self.out)
    def test_changed_snapshot_rejected(self):
        p=self.out/next(iter(self.s['files'].values()))['snapshot']; p.write_text('tamper',encoding='utf-8')
        with self.assertRaises(ValueError): render(self.r,self.out)
    def test_fake_coverage_rejected(self):
        bad=copy.deepcopy(self.r); bad['coverage']['parsed']=1000
        with self.assertRaises(ValueError): render(bad,self.out)
    def test_html_escaped(self):
        self.r['findings'][0]['title']='<script>alert(1)</script>'
        result=render(self.r,self.out)
        self.assertNotIn('<script>',result); self.assertIn('&lt;script&gt;',result)
    def test_duplicate_siblings_not_confirmed(self):
        out=self.root/'duplicates'
        bindings=copy.deepcopy(self.bindings)
        for b in bindings: b['resource']='Assets/Fixtures/Duplicate.prefab'
        s,r=scan(self.project,self.project/'Assets',out,None,None,bindings,static_only=True)
        self.assertEqual(sum(f['category']=='code-path' for f in r['findings']),1)
        self.assertFalse(any(f['category']=='missing-component' for f in r['findings']))
    def test_variant_not_used_as_base_tree(self):
        bindings=copy.deepcopy(self.bindings)
        for b in bindings: b['resource']='Assets/Fixtures/Variant.prefab'
        s,r=scan(self.project,self.project/'Assets',self.root/'variant',None,None,bindings,static_only=True)
        self.assertEqual(s['coverage']['code_verified'],0)

    def test_new_metadata_invalidates_negative_guid_proof(self):
        (self.project/'Assets/New.asset.meta').write_text('fileFormatVersion: 2\nguid: eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee\n',encoding='utf-8')
        with self.assertRaises(ValueError): render(self.r,self.out)
    def test_mcp_raw_tampering_rejected(self):
        (self.out/self.s['calls'][0]['raw']).write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError): render(self.r,self.out)
    def test_missing_packages_downgrade_unresolved_guid(self):
        (self.project/'Packages/manifest.json').write_text('{"dependencies":{"com.example.missing":"1.0.0"}}',encoding='utf-8')
        s,r=scan(self.project,self.project/'Assets',self.root/'package',None,None,static_only=True)
        missing = [f for f in r['findings'] if f['category'] == 'missing-reference']
        self.assertEqual([f['title'] for f in missing], ['Material shader is unassigned'])
        self.assertGreater(s['coverage']['references_unverified'],0)
    def test_unreadable_binary_target_stays_in_denominator(self):
        (self.project/'Assets/Binary.asset').write_bytes(bytes([255,254,0,1]))
        s,r=scan(self.project,self.project/'Assets',self.root/'binary',None,None,static_only=True)
        self.assertEqual(s['coverage']['targets'],6)
        self.assertEqual(s['coverage']['raw_failed'],1)
    def test_failed_bridge_retains_report_and_failure_counts(self):
        s,r=scan(self.project,self.project/'Assets',self.root/'failedbridge','missing-server','missing-node',static_only=False)
        self.assertEqual(s['coverage']['parsed'],0)
        self.assertEqual(s['coverage']['failed'],5)
        render(r,self.root/'failedbridge')

if __name__=='__main__': unittest.main()


class ExternalCodeRootTests(unittest.TestCase):
    def test_project_game_code_is_scanned_and_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); project=root/'project'
            bindings=make_project(project)
            code=project/bindings[0]['code']
            relocated=project/'Game/Scripts'/code.name
            relocated.parent.mkdir(parents=True)
            relocated.write_bytes(code.read_bytes())
            for binding in bindings:
                if binding['mapping_file']==binding['code']:
                    binding['mapping_file']=str(relocated.relative_to(project)).replace('\\','/')
                binding['code']=str(relocated.relative_to(project)).replace('\\','/')
            s,r=scan(project,project/'Assets',root/'out',None,None,bindings,relocated.parent,static_only=True)
            self.assertGreater(len(s['code_candidates']),0)
            self.assertTrue(all(c['file'].startswith('Game/Scripts/') for c in s['code_candidates']))
            self.assertTrue(any(c.get('path_match') is False for c in s['code_candidates']))
            self.assertTrue(any(f['category']=='code-path' for f in r['findings']))
            render(r,root/'out')

    def test_outside_project_rejected_before_output_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); project=root/'project'; make_project(project)
            with self.assertRaises(ValueError):
                scan(project,project/'Assets',root/'out',None,None,code_root=root,static_only=True)
            self.assertFalse((root/'out').exists())

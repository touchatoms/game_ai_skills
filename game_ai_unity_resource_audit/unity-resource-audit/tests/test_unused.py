import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from unused_resources import scan_unused


class UnusedTests(unittest.TestCase):
    def test_reverse_scope_dynamic_protection_and_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / 'project'
            target = project / 'Assets/Art'
            target.mkdir(parents=True)
            (project / 'ProjectSettings').mkdir()
            for n, name in enumerate(['Unused.png', 'Used.png', 'Loaded.png', 'Resources/Auto.png']):
                p = target / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b'fake image')
                Path(str(p) + '.meta').write_text('guid: ' + str(n+1)*32 + '\n', encoding='utf-8')
            (project / 'Assets/Outside.prefab').write_text('guid: ' + '2'*32, encoding='utf-8')
            (project / 'Assets/Loader.cs').write_text('Resources.Load("Loaded");\nResources.Load(prefix + id);', encoding='utf-8')
            out = root / 'out'
            data = scan_unused(project, Path('Assets/Art'), out)
            statuses = {Path(r['resource']).name: r['status'] for r in data['resources']}
            self.assertEqual(statuses, {'Unused.png': 'unused-candidate', 'Used.png': 'referenced',
                                        'Loaded.png': 'dynamic-or-config-hint', 'Auto.png': 'protected'})
            self.assertEqual(len(data['dynamic_calls']), 2)
            self.assertEqual(len(data['unused_candidates']), 1)
            local = scan_unused(project, Path('Assets/Art'), root / 'local',
                                code_roots=[project / 'Assets'], scope='local')
            local_status = {Path(r['resource']).name: r['status'] for r in local['resources']}
            self.assertEqual(local_status['Used.png'], 'unused-candidate')
            self.assertEqual(local_status['Loaded.png'], 'unused-candidate')
            self.assertEqual(local['dynamic_calls'], [])
            self.assertEqual(local['reference_roots'], ['Assets/Art'])
            self.assertNotIn('Assets/Outside.prefab', local['files'])
            (target / 'Inside.prefab').write_text('guid: ' + '2'*32, encoding='utf-8')
            inside = scan_unused(project, Path('Assets/Art'), root / 'inside', scope='local')
            used = next(r for r in inside['resources'] if r['resource'].endswith('Used.png'))
            self.assertEqual(used['status'], 'referenced')
            self.assertEqual(used['incoming'][0]['file'], 'Assets/Art/Inside.prefab')
            saved = json.loads((out / 'unused-resources.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['coverage']['candidates'], 1)
            self.assertTrue({'resources', 'files', 'dynamic_calls'}.isdisjoint(saved))
            raw = json.loads((out / 'raw/usage-scan.json').read_text(encoding='utf-8'))
            self.assertEqual(raw['resources'], data['resources'])
            self.assertEqual(raw['dynamic_calls'], data['dynamic_calls'])
            self.assertNotIn('Outside.prefab', (out / 'unused-resources.html').read_text(encoding='utf-8'))
            self.assertIn('Unused.png', (out / 'unused-resources.html').read_text(encoding='utf-8'))
            self.assertNotIn('Used.png', (out / 'unused-resources.csv').read_text(encoding='utf-8-sig'))
            with self.assertRaises(ValueError):
                scan_unused(project, Path('Assets/Art'), out)

    def test_missing_guid_and_folder_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / 'project'
            target = project / 'Assets/Art'
            target.mkdir(parents=True)
            (project / 'ProjectSettings').mkdir()
            (target / 'NoMeta.png').write_bytes(b'x')
            Path(str(target) + '.meta').write_text('guid: ' + 'a'*32, encoding='utf-8')
            (project / 'Assets/Atlas.asset').write_text('guid: ' + 'a'*32, encoding='utf-8')
            data = scan_unused(project, Path('Assets/Art'), root / 'out')
            self.assertEqual(data['resources'][0]['status'], 'referenced')
            self.assertEqual(data['resources'][0]['incoming'][0]['via_folder'], 'Assets/Art')
            self.assertEqual(data['unused_candidates'], [])

"""Process routing tests. No Photoshop or GUI access."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "game-ai-ui-component-breakdown/scripts"))
import photoshop_silent as silent
import photoshop_worker as worker


def instance(pid, active=False):
    return dict(id=dict(pid=pid, started=str(pid), path="/PS.app", executable="/PS.app/PS"),
                ready=True, active=active)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "worker.json"
        self.primary = instance(30, True)
        self.ai = instance(20)
        self.apps = [self.ai, self.primary]
        self.pair = dict(primary=self.primary["id"], worker=self.ai["id"], release="27")
        for name, value in [('STATE', self.root), ('version', lambda _: '27')]:
            p = patch.object(worker, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(worker, 'bridge')
        self.bridge = p.start()
        self.addCleanup(p.stop)

    def test_start_then_reuse_while_primary_active(self):
        self.bridge.side_effect = [[self.primary], self.ai["id"], self.apps]
        with patch.object(worker.time, 'sleep'):
            self.assertEqual(worker.select(self.state), self.pair)
        self.assertEqual(json.loads(self.state.read_text()), self.pair)
        self.bridge.side_effect = [self.apps]
        self.assertEqual(worker.select(self.state), self.pair)
        self.assertEqual([c.args[0] for c in self.bridge.call_args_list], ['list', 'launch', 'list', 'list'])

    def test_no_adoption(self):
        for apps in ([], self.apps, self.apps + [instance(90)]):
            self.bridge.return_value = apps
            with self.assertRaises(ValueError):
                worker.select(self.state)
        self.assertTrue(all(c.args == ('list',) for c in self.bridge.call_args_list))

    def test_identity_and_foreground(self):
        self.state.write_text(json.dumps(self.pair))
        for apps in ([self.ai], [self.primary, instance(20, True)],
                     [self.primary, instance(21)], [instance(31), self.ai],
                     [self.primary, dict(self.ai, id=dict(self.ai['id'], started='new'))]):
            self.bridge.return_value = apps
            with self.assertRaises(ValueError):
                worker.select(self.state)
        self.assertTrue(all(c.args == ('list',) for c in self.bridge.call_args_list))

    def test_reject_launch_returning_primary(self):
        self.bridge.side_effect = [[self.primary], self.primary["id"]]
        with self.assertRaises(ValueError):
            worker.select(self.state)
        self.assertFalse(self.state.exists())

    @unittest.skipIf(sys.platform == "win32", "macOS transport uses flock")
    def test_pid_only_no_retry_and_document_guard(self):
        self.state.write_text(json.dumps(self.pair))
        self.bridge.side_effect = [self.apps, ValueError("denied")]
        with patch.object(sys, "platform", "darwin"), self.assertRaisesRegex(ValueError, "denied"):
            silent.run_jsx('app.version;')
        self.assertEqual(self.bridge.call_count, 2)
        send = self.bridge.call_args
        self.assertEqual(send.args, ('send',))
        self.assertEqual(send.kwargs['worker'], self.ai['id'])
        self.assertTrue(send.kwargs['script'].startswith('if (app.documents.length !== 0)'))
        self.assertIn('app.version !== "27"', send.kwargs['script'])

    @unittest.skipIf(sys.platform == "win32", "macOS transport uses flock")
    def test_parallel_jobs_stop_before_send(self):
        import fcntl
        with (self.root / "worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError, "另一项任务"):
                worker.run_worker("test")
        self.bridge.assert_not_called()

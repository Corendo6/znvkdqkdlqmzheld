"""Relaunch after an update must replace the still-running old server, and only then."""
import sys, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
for p in (str(ROOT),str(ROOT/'webapp')):
    if p not in sys.path:sys.path.insert(0,p)
import launcher


class RelaunchTests(unittest.TestCase):
    def run_case(self,version,busy=False,locks=(False,True)):
        calls=[]
        def call(path,token='',method='GET'):
            calls.append((path,method))
            return {'/health':{'version':version},'/api/jobs':{'busy':busy}}.get(path,{})
        with patch.object(launcher,'call',call),patch.object(launcher,'acquire',side_effect=list(locks)),\
             patch.object(launcher,'notify') as notify,patch.object(launcher.time,'sleep'):
            return launcher.replace_outdated(None,'t'),calls,notify
    def test_same_version_keeps_running_server(self):
        result,calls,_=self.run_case(launcher.core.VERSION)
        self.assertFalse(result);self.assertEqual(calls,[('/health','GET')])
    def test_old_version_is_stopped_and_replaced(self):
        result,calls,_=self.run_case('0.0.1')
        self.assertTrue(result);self.assertEqual(calls[-1],('/api/shutdown','POST'))
    def test_running_api_job_is_never_interrupted(self):
        result,calls,notify=self.run_case('0.0.1',busy=True)
        self.assertFalse(result);self.assertNotIn(('/api/shutdown','POST'),calls);notify.assert_called_once()
    def test_server_that_does_not_exit_is_reported(self):
        with self.assertRaises(RuntimeError):self.run_case('0.0.1',locks=[False]*120)


if __name__=='__main__':unittest.main()

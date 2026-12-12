import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import usage

class UsageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        p=patch.object(usage,'home',self.home)
        p.start()
        self.addCleanup(p.stop)

    def test_partial_write(self):
        folder=self.home/'.codex/sessions'
        folder.mkdir(parents=True)
        quota=dict(primary=dict(window_minutes=300,used_percent=7),secondary=dict(window_minutes=10080,used_percent=26))
        event=dict(type='event_msg',timestamp=dt.datetime.now().isoformat(),payload=dict(type='token_count',rate_limits=quota))
        raw=json.dumps(event,separators=(',',':'))
        (folder/'rollout-test.jsonl').write_text('a'*2100000+'\n'+raw+'\n'+raw[:-8]+'\n'+raw[:-12])
        result=usage.codex()
        self.assertEqual(result['short']['pct'],93)
        self.assertEqual(result['week']['pct'],74)

    def test_vanished_hub_and_server(self):
        folder=self.home/'.gemini/antigravity/daemon'
        folder.mkdir(parents=True)
        (folder/'hub_9123.json').write_text('{"pid":33,"csrfToken":"fixture"}')
        (folder/'hub_8999.json').symlink_to(folder/'missing')
        with patch('usage.subprocess.check_output') as command,patch('usage.subprocess.run') as curl:
            command.return_value='/tmp/language_server_macos_arm'
            self.assertEqual(usage.antigravity(),{})
            curl.assert_not_called()
            command.side_effect=['/Applications/Antigravity.app/Contents/Resources/bin/language_server_macos_arm','127.0.0.1:9123 (LISTEN)']
            curl.return_value.returncode=0
            curl.return_value.stdout='{"ok":1}'
            self.assertEqual(usage.antigravity(),{'ok':1})

if __name__=='__main__': unittest.main()

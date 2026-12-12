"""Configuration compatibility and protection against damaged files."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from voice_input import bind, hidraw

HID = {'source':'hidraw','report_id':1,'byte':9,'bit':7}
KEY = {'source':'evdev-key','code':100}

class TriggerConfigTest(unittest.TestCase):
    def test_old_format_and_preserved_fields(self):
        cfg={'trigger':HID,'asr':{'model':'xasr'}}
        self.assertEqual(bind.configured_triggers(cfg),[HID])
        updated=bind.with_triggers(cfg,[HID,KEY])
        self.assertEqual(updated['triggers'],[HID,KEY])
        self.assertEqual(updated['asr'],cfg['asr'])
        self.assertNotIn('triggers',cfg)
        self.assertIsNot(updated['trigger'],updated['triggers'][0])
    def test_invalid_triggers_are_rejected(self):
        for triggers in ([], [None], [{'source':'hidraw','byte':64,'bit':0}],
                         [{'source':'evdev-key','code':True}], [{'source':'unknown'}]):
            with self.subTest(triggers=triggers), self.assertRaises(ValueError):
                bind.configured_triggers({'triggers':triggers})
    def test_strict_read_keeps_broken_json(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json'; path.write_text('{broken')
            with patch.object(hidraw,'CONFIG_PATH',str(path)):
                with self.assertRaises(ValueError): hidraw.load_config(strict=True)
                self.assertEqual(path.read_text(),'{broken')

if __name__ == '__main__': unittest.main()

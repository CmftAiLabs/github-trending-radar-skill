import json
import tempfile
import unittest
from pathlib import Path

from scripts.radar_report import load_history, prune_history


class HistoryRetentionTest(unittest.TestCase):
    def test_prune_history_deletes_old_snapshots_and_loads_recent_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            history_dir = Path(tmp)
            old = history_dir / "1999-01-01.json"
            recent = history_dir / "2999-01-01.json"
            old.write_text(json.dumps({"generated_at": "old"}), encoding="utf-8")
            recent.write_text(json.dumps({"generated_at": "recent"}), encoding="utf-8")

            deleted = prune_history(history_dir, retention_days=60)
            runs = load_history(history_dir, retention_days=60)

            self.assertIn(old, deleted)
            self.assertFalse(old.exists())
            self.assertTrue(recent.exists())
            self.assertEqual([run["generated_at"] for run in runs], ["recent"])


if __name__ == "__main__":
    unittest.main()

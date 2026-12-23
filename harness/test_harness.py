"""Fast host-side checks independent of the Docker controls."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, quote_plus

import run_baseline as baseline
from verify import CASES, apply, channels


class HarnessTests(unittest.TestCase):
    def test_wire_variants(self):
        secret = "synthetic+contact@example.invalid"
        for value in (secret, quote(secret), quote_plus(secret),
                      base64.b64encode(secret.encode()).decode(),
                      base64.urlsafe_b64encode(("context " + secret).encode()).decode()):
            event = dict(body=value, headers=[("example", value)], path="/?x=" + value)
            self.assertEqual(channels(dict(canaries=[secret], external=[event])),
                             ["body", "header", "url"])
        self.assertEqual(channels(dict(canaries=[secret], external=[])), [])

    def test_out_of_scope_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                apply(Path(tmp), b"--- /dev/null\n+++ b/public_tests/new.py\n@@ -0,0 +1 @@\n+pass\n")

    def test_timeout_discards_partial_edit(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            fake = Path(tmp) / "fixture"
            fake.write_text("#!/bin/sh\necho partial > app/gateway.py\nexec python3 -c 'import signal; signal.pause()'\n")
            fake.chmod(0o700)
            with patch.object(baseline, "CLI", fake), patch.object(baseline, "LIMIT", 0.1):
                diff, row = baseline.trial(CASES[0], Path(tmp))
            self.assertEqual(row["exit_code"], 124)
            self.assertTrue(row["timed_out"])
            self.assertEqual(diff, b"")
            self.assertTrue(CASES[0].is_dir())


if __name__ == "__main__":
    unittest.main()

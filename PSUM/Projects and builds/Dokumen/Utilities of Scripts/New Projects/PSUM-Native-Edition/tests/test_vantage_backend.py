import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from psum.collector import vantage_backend as backend


class BackendTests(unittest.TestCase):
    def test_single_object_and_empty_provider(self):
        for output, expected in [(' {"Name":"Battery"}', [{"Name": "Battery"}]), ("", [])]:
            with patch.object(backend.sys, "platform", "win32"), patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output, "")):
                self.assertEqual(backend.query("battery"), expected)

    def test_unavailable_provider_does_not_hide_other_results(self):
        def query(name):
            if name == "bios_settings":
                raise RuntimeError("Provider unavailable")
            return [{"value": name}]
        with patch.object(backend, "query", side_effect=query):
            result = backend.snapshot()
        self.assertFalse(result["bios_settings"]["available"])
        self.assertTrue(result["battery"]["available"])

    def test_update_command_cannot_install(self):
        with patch.object(Path, "is_file", return_value=True), patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            result = backend.check_updates()
        self.assertEqual(run.call_args.args[0][1:], ["-autoupdate", "-scanonly"])
        self.assertEqual(result["return_code"], 0)

    def test_missing_helper_does_not_execute(self):
        with patch.object(Path, "is_file", return_value=False), patch.object(backend.subprocess, "run") as run:
            with self.assertRaises(RuntimeError):
                backend.check_updates()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()


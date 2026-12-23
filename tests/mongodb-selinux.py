#!/usr/bin/env python3

#
# Author: Michael Welter <me@mikinho.com> - https://github.com/mikinho
#

"""Exercise policy verification failures without changing the local host."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True

SOURCE = Path(__file__).resolve().parents[1] / "mongodb/ftdc-policy.py"
SPEC = importlib.util.spec_from_file_location("mongodb_ftdc_policy", SOURCE)
policy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(policy)


class Binding:
    def __init__(self, missing=None, enforcing=1, permissive=False):
        self.missing = missing
        self.enforcing = enforcing
        self.permissive = permissive

    def security_getenforce(self):
        return self.enforcing

    @staticmethod
    def string_to_security_class(kind):
        return {"dir": 1, "file": 2}[kind]

    @staticmethod
    def string_to_av_perm(_kind, permission):
        return {"search": 1, "getattr": 2, "open": 4, "read": 8}[permission]

    @staticmethod
    def av_decision():
        return SimpleNamespace(allowed=0, flags=0)

    def security_compute_av(self, _source, target, kind, requested, decision):
        decision.allowed = requested
        decision.flags = int(self.permissive)
        if self.missing and (target.split(":")[2], kind) == self.missing[:2]:
            decision.allowed &= ~self.string_to_av_perm(kind, self.missing[2])
        return 0


class VerificationTests(unittest.TestCase):
    def test_complete_policy_passes_without_reinstallation(self):
        before = policy.effective_permissions(Binding())
        with patch.object(policy.os, "geteuid", return_value=0), \
                patch.object(policy, "validate_root_path"), \
                patch.object(policy, "run", side_effect=AssertionError("must not mutate")):
            self.assertFalse(policy.install_policy(Binding(), before)["changed"])

    def test_missing_file_read_fails_even_with_directory_search(self):
        result = policy.effective_permissions(Binding(missing=("sysctl_fs_t", 2, "read")))
        self.assertTrue(result["sysctl_fs_t:dir"])
        self.assertFalse(result["sysctl_fs_t:file"])

    def test_permissive_host_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "Enforcing"):
            policy.effective_permissions(Binding(enforcing=0))

    def test_permissive_domain_is_rejected_on_enforcing_host(self):
        with self.assertRaisesRegex(RuntimeError, "non-permissive"):
            policy.effective_permissions(Binding(permissive=True))

    def test_failed_post_install_verification_rolls_back(self):
        for prior in [False, True]:
            with self.subTest(prior=prior), tempfile.TemporaryDirectory() as tmp:
                commands = []
                original_copyfile = policy.shutil.copyfile

                def copyfile(source, target):
                    if str(source) == "/sys/fs/selinux/policy":
                        Path(target).write_bytes(b"original kernel policy")
                    else:
                        original_copyfile(source, target)

                def run(*args, cwd=None):
                    commands.append(args)
                    if args == ("semodule", "-lfull"):
                        return "300 config_mongodb_ftdc cil\n" if prior else ""
                    if "--extract" in args:
                        (cwd / policy.SOURCE.name).write_text("; original policy\n")
                    return ""

                missing = {key: False for key in policy.effective_permissions(Binding())}
                with patch.object(policy.os, "geteuid", return_value=0), \
                        patch.object(policy, "validate_root_path"), \
                        patch.object(policy, "STATE", Path(tmp) / "state" / "selinux"), \
                        patch.object(policy.shutil, "copyfile", side_effect=copyfile), \
                        patch.object(policy, "run", side_effect=run), \
                        patch.object(policy, "effective_permissions", return_value=missing):
                    with self.assertRaisesRegex(RuntimeError, "failed effective-permission"):
                        policy.install_policy(Binding(), missing)
                self.assertEqual(commands[-1][:3], ("semodule", "-X", "300"))
                self.assertEqual(commands[-1][3], "-i" if prior else "-r")
                if prior:
                    self.assertNotIn("candidate", commands[-1][-1])
                else:
                    self.assertEqual(commands[-1][-1], policy.MODULE)

    def test_policy_sources_are_reviewed(self):
        policy.validate_source()


if __name__ == "__main__":
    unittest.main()

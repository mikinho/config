#!/usr/bin/env python3

#
# Author: Michael Welter <me@mikinho.com> - https://github.com/mikinho
#

"""Install or verify the narrow MongoDB FTDC policy supplement."""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

MODULE = "config_mongodb_ftdc"
PRIORITY = "300"
SOURCE = Path(__file__).resolve().with_name(MODULE + ".cil")
STATE = Path("/var/lib/config-mongodb/selinux")
REQUIRED = {
    ("sysctl_fs_t", "dir"): ("search",),
    ("sysctl_fs_t", "file"): ("getattr", "open", "read"),
    ("var_lib_nfs_t", "dir"): ("search",),
}


def validate_source():
    if SOURCE.is_symlink() or not SOURCE.is_file():
        raise RuntimeError("FTDC policy must be a regular, non-symbolic-link file")
    statements = [line.strip() for line in SOURCE.read_text().splitlines()
                  if line.strip() and not line.lstrip().startswith(";")]
    expected = [f"(allow mongod_t {target} ({kind} ({' '.join(permissions)})))"
                for (target, kind), permissions in REQUIRED.items()]
    if statements != expected:
        raise RuntimeError("FTDC policy differs from the reviewed read-only permissions")


def validate_root_path(path):
    for entry in (path, *path.parents):
        if entry.is_symlink():
            raise RuntimeError(f"protected path must not contain symbolic links: {entry}")
        info = entry.stat()
        if info.st_uid or info.st_gid or info.st_mode & 0o022:
            raise RuntimeError(f"protected path must be root-owned and non-writable: {entry}")
        if entry == path and entry.is_file() and info.st_nlink != 1:
            raise RuntimeError(f"protected file must have one link: {entry}")


def effective_permissions(binding):
    if binding.security_getenforce() != 1:
        raise RuntimeError("SELinux must be Enforcing")
    result = {}
    for (target, kind), permissions in REQUIRED.items():
        klass = binding.string_to_security_class(kind)
        requested = sum(binding.string_to_av_perm(klass, permission)
                        for permission in permissions)
        if not klass or not requested:
            raise RuntimeError("required SELinux class or permission is unavailable")
        decision = binding.av_decision()
        rc = binding.security_compute_av(
            "system_u:system_r:mongod_t:s0",
            f"system_u:object_r:{target}:s0", klass, requested, decision)
        if rc != 0 or decision.flags & 1:
            raise RuntimeError("cannot verify a non-permissive mongod_t policy")
        result[f"{target}:{kind}"] = all(
            decision.allowed & binding.string_to_av_perm(klass, permission)
            for permission in permissions)
    return result


def run(*arguments, cwd=None):
    return subprocess.run(arguments, cwd=cwd, check=True, capture_output=True,
                          text=True, timeout=120).stdout


def install_policy(binding, before):
    if os.geteuid() != 0:
        raise RuntimeError("run policy installation as root")
    validate_root_path(Path(__file__).absolute())
    validate_root_path(SOURCE)
    if all(before.values()):
        return {"changed": False, "permissions": before}
    # Create each directory only after validating its existing parent.
    for directory in (STATE.parent, STATE):
        validate_root_path(directory.parent)
        directory.mkdir(mode=0o700, exist_ok=True)
        validate_root_path(directory)
    os.umask(0o077)
    backup = Path(tempfile.mkdtemp(prefix="repair-", dir=STATE))
    modules = run("semodule", "-lfull")
    prior = any(line.split()[:2] == [PRIORITY, MODULE]
                for line in modules.splitlines())
    if any(len(line.split()) > 1 and line.split()[1] == MODULE
           and line.split()[0] != PRIORITY for line in modules.splitlines()):
        raise RuntimeError("FTDC module exists at another priority; review it first")
    if prior:
        run("semodule", "-X", PRIORITY, "--cil", "--extract", MODULE, cwd=backup)
    shutil.copyfile("/sys/fs/selinux/policy", backup / "policy-before.bin")
    candidate = backup / "candidate"
    candidate.mkdir(mode=0o700)
    shutil.copyfile(SOURCE, candidate / SOURCE.name)
    rollback = (["semodule", "-X", PRIORITY, "-i", str(backup / SOURCE.name)]
                if prior else ["semodule", "-X", PRIORITY, "-r", MODULE])
    rollback_file = backup / "rollback.sh"
    rollback_file.write_text("#!/bin/sh\nset -eu\n" + shlex.join(rollback) + "\n")
    rollback_file.chmod(0o700)
    metadata = {
        "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "before": before, "prior_module": prior,
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "backup": str(backup), "rollback": str(rollback_file),
    }
    (backup / "before.json").write_text(json.dumps(metadata, indent=2))
    installed = False
    try:
        run("semodule", "-X", PRIORITY, "-i", str(candidate / SOURCE.name))
        installed = True
        after = effective_permissions(binding)
        if not all(after.values()):
            raise RuntimeError("loaded FTDC policy failed effective-permission checks")
    except Exception:
        if installed:
            run(*rollback)
        raise
    metadata.update(changed=True, after=after)
    (backup / "applied.json").write_text(json.dumps(metadata, indent=2))
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate policy sources offline")
    mode.add_argument("--verify", action="store_true", help="read effective SELinux permissions")
    mode.add_argument("--apply", action="store_true", help="install only missing FTDC permissions")
    args = parser.parse_args()
    validate_source()
    if args.check:
        print("Validated MongoDB FTDC policy sources.")
        return
    import selinux  # Provided by python3-libselinux on the target host.
    before = effective_permissions(selinux)
    if args.apply:
        print(json.dumps(install_policy(selinux, before)))
    else:
        if not all(before.values()):
            missing = ", ".join(key for key, allowed in before.items() if not allowed)
            raise RuntimeError("MongoDB FTDC permissions are missing: " + missing)
        print(json.dumps({"permissions": before, "enforcing": True}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"mongodb-selinux: {error}") from error

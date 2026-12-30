"""Unified SR2 command line. Dispatch directly to backwards compatible scripts."""
import argparse
import importlib
from pathlib import Path
import sys

COMMANDS = {
    "mesh": "mesh_craft", "info": "edit_craft", "diff": "edit_craft", "apply": "edit_craft",
    "audit": "audit_craft", "render": "render_craft", "geometry": "geometry_audit",
}


def main():
    parser = argparse.ArgumentParser(description="SR2 Building Tool | sr2.py COMMAND --help")
    parser.add_argument("--version", action="version", version="SR2 Building Tool 2.0.0")
    parser.add_argument("command", choices=[*COMMANDS, "doctor"])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "doctor":
        ok = sys.version_info >= (3, 10)
        print("Python", sys.version.split()[0], sys.executable, "(requires 3.10+)")
        for name in ("numpy", "PIL"):
            try:
                print(name, importlib.import_module(name).__version__)
            except ImportError as exc:
                print(exc, file=sys.stderr)
                ok = False
        return 0 if ok else 1
    sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
    module = COMMANDS[args.command]
    sys.argv = [sys.argv[0] + " " + args.command, *args.args]
    if module == "edit_craft":
        sys.argv[0] = "sr2.py"
        sys.argv.insert(1, args.command)
    try:
        return importlib.import_module(module).main()
    except ImportError as exc:
        parser.error(f"{exc}. Run python sr2.py doctor")


if __name__ == "__main__":
    sys.exit(main())

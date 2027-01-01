"""Link the bundled skill to one project without replacing other installations."""

import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("project", type=Path, help="existing project directory")
    args = parser.parse_args()
    project = args.project.expanduser().resolve(strict=True)
    source = Path(__file__).resolve().parents[1] / "skills" / "agent-watchdog"
    dest = project / ".agents" / "skills" / source.name
    if not project.is_dir() or not dest.parent.resolve().is_relative_to(project):
        parser.error("Expected a project with a local .agents/skills directory")
    if dest.is_symlink() and dest.resolve() == source:
        if args.action == "uninstall":
            dest.unlink()
            print("Removed project link. Supervisor state and services are unchanged.")
        else:
            print("Already installed")
        return
    if os.path.lexists(dest):
        parser.error("Refusing to replace or remove an unrelated skill")
    if args.action == "uninstall":
        print("No project link found")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(source, target_is_directory=True)
    print(f"Linked {dest}. Keep this checkout in place and exclude the link from Git.")


if __name__ == "__main__":
    main()

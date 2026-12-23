"""Run the final verification phase on an isolated checkout of the tested commit."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def require_clean(tree: Path) -> None:
    changes = subprocess.check_output(["git", "status", "--porcelain"], cwd=tree, text=True)
    if changes:
        raise RuntimeError(f"CI requires a clean checkout:\n{changes}")


def verify() -> None:
    root = Path.cwd()
    require_clean(root)
    with TemporaryDirectory() as temp:
        tree = Path(temp) / "verify"
        subprocess.run(
            ["git", "worktree", "add", "--quiet", "--detach", str(tree), "HEAD"], check=True
        )
        try:
            modules = tree / "node_modules"
            modules.symlink_to(root / "node_modules", target_is_directory=True)
            # Local hooks look for the venv relative to the current checkout.
            venv = tree / "venv"
            if (root / "venv/bin/python").is_file():
                venv.symlink_to(root / "venv", target_is_directory=True)
            subprocess.run(["make", "_verify-after-tests"], cwd=tree, check=True)
            modules.unlink()
            if venv.is_symlink():
                venv.unlink()
            require_clean(tree)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(tree)], check=True)


if __name__ == "__main__":
    verify()

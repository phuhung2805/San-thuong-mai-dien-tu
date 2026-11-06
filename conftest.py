"""Points every test at a throwaway database, because seed() drops all tables."""
import os
import tempfile
from pathlib import Path

# Must run before anything imports app.config, which reads this at import time.
_db_path = Path(tempfile.mkdtemp(prefix="escrow_test_")) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path.as_posix()}"

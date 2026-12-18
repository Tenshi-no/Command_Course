import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PCC_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
os.environ["PCC_FRONTEND"] = os.path.join(tempfile.mkdtemp(), "none")

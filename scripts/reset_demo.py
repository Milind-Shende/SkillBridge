"""Reset demo data from the command line (same effect as the moderator's Reset button).

    GITHUB_TOKEN=... GITHUB_REPO=you/skillbridge-data python scripts/reset_demo.py
    python scripts/reset_demo.py          # local file mode
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import seed
from backend.main import db

db.replace(seed.build_seed())
print("Demo data reset.")

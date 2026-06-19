"""Make ``ctef`` (from src/) and ``config`` importable in tests without requiring
an editable install. (An editable install also works; this is belt-and-suspenders
so ``pytest`` runs from a fresh checkout.)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for p in (ROOT, ROOT / "src"):
    sp = str(p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

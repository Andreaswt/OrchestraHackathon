import os
import sys
import tempfile
from pathlib import Path

# A throwaway DB and no real keys, set before the app modules are imported.
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["HF_HUB_OFFLINE"] = "1"   # the embedding model is loaded from the local cache
for name in ("OPENAI_API_KEY", "GROQ_API_KEY", "FIRECRAWL_API_KEY", "FAL_KEY", "BROX_API_KEY"):
    os.environ[name] = ""
sys.path.insert(0, str(Path(__file__).parent.parent))

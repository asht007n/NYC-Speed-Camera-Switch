"""Run the whole analysis: download, data checks, effect, forecast, charts."""

import subprocess
import sys
from pathlib import Path

for script in sorted((Path(__file__).parent / "scripts").glob("0*.py")):
    print(f"\n=== {script.name} ===", flush=True)
    subprocess.run([sys.executable, str(script)], check=True)

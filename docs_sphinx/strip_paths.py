"""Replace the home folder with '~' in tutorial notebooks, so that stored
outputs (e.g. tracebacks) do not show local paths. Run by 'make notebooks'."""
import sys
from pathlib import Path

home = str(Path.home())
for name in sys.argv[1:]:
    path = Path(name)
    text = path.read_text()
    if home in text:
        path.write_text(text.replace(home, '~'))
        print(f"{path.name}: replaced {text.count(home)} local path(s)")

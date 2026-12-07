"""Sphinx extension that builds the example pages from ``examples_new/*.py``.

For every script it writes ``examples/<name>.rst`` (title, description, code
and figure) and ``examples/_static/<name>.png``, and it renders the
Playground screenshot. Each script runs headless in its own Python process.
A script runs again only when it, the ``dendrify`` package or this extension
has changed since the last build, so a rebuild without changes runs nothing.

The generated files are not tracked by git. Every example must be listed in
exactly one category page (``compartmental.rst``, ``point.rst``,
``synapses.rst``, ``validation.rst``), which sets the order of the pages.
"""
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sphinx.errors import ExtensionError
from sphinx.util import logging

logger = logging.getLogger(__name__)

SOURCE = Path(__file__).resolve().parents[1]          # docs_sphinx/source
REPO = SOURCE.parents[1]
SCRIPTS = REPO / 'examples_new'
PACKAGE = REPO / 'dendrify'
PAGES = SOURCE / 'examples'
FIGURES = PAGES / '_static'
CACHE = PAGES / '.generated.json'
CATEGORIES = ('compartmental.rst', 'point.rst', 'synapses.rst', 'validation.rst')
PLAYGROUND = 'playground'
TIMEOUT = 600   # seconds per script
DPI = 300

# Runs one example: Agg makes show() a no-op, so the script's figure is still
# open when it ends, and it is saved then.
RUN_EXAMPLE = r'''
import runpy, sys, warnings
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
warnings.filterwarnings('ignore', message='.*non-interactive.*')
script, png, dpi = sys.argv[1], sys.argv[2], int(sys.argv[3])
runpy.run_path(script, run_name='__main__')
figures = plt.get_fignums()
if len(figures) != 1:
    sys.exit(f'expected one figure, found {len(figures)}')
plt.figure(figures[0]).savefig(png, dpi=dpi)
'''

RUN_PLAYGROUND = r'''
import sys, warnings
import matplotlib
matplotlib.use('Agg')
warnings.filterwarnings('ignore', message='.*non-interactive.*')
from dendrify import Playground
png = sys.argv[1]
playground = Playground()
playground.run()
playground.fig.savefig(png, dpi=100)
'''


# --------------------------------------------------------------------------- #
# Page text
# --------------------------------------------------------------------------- #
def parse_example(path: Path):
    """Return (title, description, code) of an example script.

    The script starts with a docstring of the form::

        Title
        -----
        <title>

        Description
        -----------
        <reStructuredText>
    """
    source = path.read_text()
    module = ast.parse(source)
    if not (module.body and isinstance(module.body[0], ast.Expr)
            and isinstance(module.body[0].value, ast.Constant)
            and isinstance(module.body[0].value.value, str)):
        raise ExtensionError(f"{path.name}: the script must start with a docstring.")
    doc = module.body[0].value.value.strip('\n').splitlines()
    try:
        title = doc[doc.index('Title') + 2].strip()
        start = doc.index('Description') + 2
    except (ValueError, IndexError):
        raise ExtensionError(
            f"{path.name}: the docstring needs a 'Title' and a 'Description' "
            "section, each underlined.") from None
    if not title:
        raise ExtensionError(f"{path.name}: the title is empty.")
    description = '\n'.join(doc[start:]).strip('\n')
    lines = source.splitlines()[module.body[0].end_lineno:]
    code = '\n'.join(lines).strip('\n')
    return title, description, code


def rst_page(name: str, title: str, description: str, code: str) -> str:
    indented = '\n'.join(f'    {line}' if line.strip() else ''
                         for line in code.splitlines())
    parts = [f"{title}\n{'=' * len(title)}",
             description,
             f".. code-block:: python\n\n{indented}",
             f".. image:: _static/{name}.png\n   :align: center"]
    return '\n\n\n'.join(parts) + '\n'


# --------------------------------------------------------------------------- #
# Running scripts
# --------------------------------------------------------------------------- #
def _hash_files(paths) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _env():
    env = dict(os.environ, MPLBACKEND='Agg')
    # Use the package of this repository, as autodoc does.
    env['PYTHONPATH'] = os.pathsep.join(
        [str(REPO)] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
    return env


def _run(args, label):
    """Run a Python snippet in a fresh process; return an error text or None."""
    with tempfile.TemporaryDirectory() as cwd:
        try:
            result = subprocess.run([sys.executable, '-c', *args], cwd=cwd,
                                    env=_env(), capture_output=True, text=True,
                                    timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"{label}: did not finish within {TIMEOUT} s"
    if result.returncode != 0:
        tail = '\n'.join((result.stderr or result.stdout).splitlines()[-25:])
        return f"{label} failed:\n{tail}"
    return None


def _category_entries():
    """Map each example listed in a category toctree to its category pages."""
    listed = {}
    for category in CATEGORIES:
        lines = (PAGES / category).read_text().splitlines()
        in_toctree = False
        for line in lines:
            if line.startswith('.. toctree::'):
                in_toctree = True
            elif in_toctree and line and not line.startswith(' '):
                in_toctree = False
            elif in_toctree and line.strip() and not line.strip().startswith(':'):
                listed.setdefault(line.strip(), []).append(category)
    return listed


def generate(app):
    scripts = sorted(SCRIPTS.glob('*.py'))
    if not scripts:
        raise ExtensionError(f"No example scripts found in {SCRIPTS}.")
    FIGURES.mkdir(exist_ok=True)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    package = sorted(PACKAGE.glob('*.py'))
    extension = [Path(__file__).resolve()]

    jobs = []           # (name, key, snippet args, label)
    new_cache = {}
    for script in scripts:
        name = script.stem
        title, description, code = parse_example(script)
        page = PAGES / f'{name}.rst'
        text = rst_page(name, title, description, code)
        if not page.exists() or page.read_text() != text:
            page.write_text(text)
        key = _hash_files([script, *package, *extension])
        new_cache[name] = key
        figure = FIGURES / f'{name}.png'
        if cache.get(name) != key or not figure.exists():
            jobs.append((name, key, [RUN_EXAMPLE, str(script), str(figure), str(DPI)],
                         script.name))

    key = _hash_files([PACKAGE / 'playground.py', *extension])
    new_cache[PLAYGROUND] = key
    figure = FIGURES / f'{PLAYGROUND}.png'
    if cache.get(PLAYGROUND) != key or not figure.exists():
        jobs.append((PLAYGROUND, key, [RUN_PLAYGROUND, str(figure)],
                     'Playground screenshot'))

    # Pages of examples whose script was removed.
    for name in set(cache) - set(new_cache):
        for stale in (PAGES / f'{name}.rst', FIGURES / f'{name}.png'):
            if stale.exists():
                stale.unlink()

    if jobs:
        logger.info(f"[examples] running {len(jobs)} of {len(scripts) + 1} "
                    "(the others are unchanged)")
        with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            errors = list(pool.map(lambda job: _run(job[2], job[3]), jobs))
        failed = {job[0] for job, error in zip(jobs, errors) if error}
        for name in failed:
            new_cache.pop(name)
        CACHE.write_text(json.dumps(new_cache, indent=1, sort_keys=True) + '\n')
        if failed:
            raise ExtensionError('\n\n'.join(e for e in errors if e))
    else:
        CACHE.write_text(json.dumps(new_cache, indent=1, sort_keys=True) + '\n')
        logger.info("[examples] all example figures are up to date")

    listed = _category_entries()
    for script in scripts:
        where = listed.get(script.stem, [])
        if len(where) != 1:
            logger.warning(
                f"Example '{script.stem}' must be listed in exactly one of "
                f"{', '.join(CATEGORIES)} (found in: {where or 'none'}).")


def setup(app):
    app.connect('builder-inited', generate)
    return {'version': '1.0', 'parallel_read_safe': True,
            'parallel_write_safe': True}

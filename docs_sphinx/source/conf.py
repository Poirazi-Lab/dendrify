# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Document the package of this repository, and load the local extensions.
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..')))
sys.path.insert(0, os.path.join(HERE, '_ext'))

from sphinx import addnodes

from dendrify.version import __version__ as release

# -- Project information -------------------------------------------------------
project = 'Dendrify'
copyright = '2023-2026, Michalis Pagkalos. Licensed under the GPL-3.0 License.'
author = 'Michalis Pagkalos'


# -- General configuration -----------------------------------------------------
extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.duration',
    'sphinx.ext.doctest',
    'sphinx.ext.autosummary',
    'sphinx.ext.mathjax',
    'sphinx.ext.viewcode',
    'sphinx.ext.intersphinx',
    'sphinx.ext.autosectionlabel',
    'nbsphinx',
    'autodocsumm',
    'sphinx_copybutton',
    'dendrify_examples',   # builds the example pages (see _ext/)
]

exclude_patterns = ['_build', '**.ipynb_checkpoints']
autosummary_generate = True
# section labels are '<document>:<title>', so equal titles on different pages
# do not clash
autosectionlabel_prefix_document = True
nbsphinx_input_prompt = "%.0s"
nbsphinx_output_prompt = "%.0s"
autodoc_default_options = {
    'show-inheritance': True,
    'members': True,
    'inherited-members': True}
autodoc_typehints = "none"
intersphinx_mapping = {
    "brian2": ("https://brian2.readthedocs.io/en/stable/", None),
    "networkx": ("https://networkx.org/documentation/stable", None),
    "brian2cuda": ("https://brian2cuda.readthedocs.io/en/latest/", None),
    "matplotlib": ("https://matplotlib.org/stable/", None)
}

# -- HTML settings -------------------------------------------------------------
mathjax3_config = {'chtml': {'displayAlign': 'left'}}
copybutton_prompt_text = r">>> (?!#)"
copybutton_prompt_is_regexp = True
copybutton_only_copy_prompt_lines = True
html_scaled_image_link = False
html_title = f"{project} {release}"
# The name in the top bar and the breadcrumbs: "Dendrify 3" (the major version), as plain text.
html_context = {'project': f"{project} {release.split('.')[0]}"}
html_theme = 'shibuya'
templates_path = ['_templates']
html_static_path = ['_static']
html_favicon = '_static/favicon.svg'   # the branched d of the logo, in the indigo accent
html_css_files = ['custom-nbsphinx.css', 'custom.css']
html_js_files = ['nav-pill.js', 'theme-toggle.js']
# The top-bar links are the sections of the sidebar (the toctree captions in
# index.rst), each opening the first page of its section.
html_theme_options = {
    'accent_color': 'indigo',
    'github_url': 'https://github.com/Poirazi-Lab/dendrify',
    'nav_links': [
        {'title': 'Getting started', 'url': 'installation'},
        {'title': 'Tutorials', 'url': 'tutorials/Dendrify_101'},
        {'title': 'Examples', 'url': 'examples/playground'},
        {'title': 'Reference', 'url': 'api/classes'},
        {'title': 'Resources', 'url': 'support'},
    ],
}


def _nav_sections(app):
    """Map every page to the caption of the index.rst toctree it belongs to,
    following nested toctrees (e.g. an example under its category page)."""
    env, root = app.env, app.config.root_doc
    sections = {}
    for toc in env.get_doctree(root).findall(addnodes.toctree):
        todo = [root if doc == 'self' else doc for _, doc in toc['entries']]
        while todo:
            doc = todo.pop()
            if doc in sections:
                continue
            sections[doc] = toc.get('caption')
            if doc != root:
                todo.extend(env.toctree_includes.get(doc, []))
    return sections


def _set_nav_section(app, pagename, templatename, context, doctree):
    """Give the templates the section of the page, so that
    _templates/components/nav-links.html marks its top-bar link as current."""
    if getattr(app, '_nav_sections', None) is None:
        app._nav_sections = _nav_sections(app)
    context['nav_section'] = app._nav_sections.get(pagename)


def _reset_nav_sections(app, env):
    app._nav_sections = None


def setup(app):
    app.connect('env-updated', _reset_nav_sections)
    app.connect('html-page-context', _set_nav_section)

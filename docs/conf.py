import os
import sys

sys.path.insert(0, os.path.abspath(".."))

from hidroweb_wrapper import __version__

project = "hidroweb-wrapper"
copyright = "2026, Fábio Augusto Mazzarino"
author = "Fábio Augusto Mazzarino"
release = __version__

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
]

html_theme = "sphinx_rtd_theme"
autodoc_member_order = "bysource"
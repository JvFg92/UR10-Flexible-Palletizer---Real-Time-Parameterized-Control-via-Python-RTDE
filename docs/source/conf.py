"""Sphinx configuration for UR10 Flexible Palletizer (RTDE)."""

import os
import sys

sys.path.insert(0, os.path.abspath("../../src"))

project = "UR10 Flexible Palletizer (RTDE)"
author = "Robotics Engineering Project"
release = "0.1.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.mathjax",
    "sphinx.ext.viewcode",
]

napoleon_use_ivar = True
templates_path = ["_templates"]
exclude_patterns = []

language = "en"
html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]

# Copy media/ (demo MP4 video and poster PNG) directly into the Sphinx HTML root
if os.path.isdir(os.path.abspath("../../media")):
    html_extra_path = ["../../media"]

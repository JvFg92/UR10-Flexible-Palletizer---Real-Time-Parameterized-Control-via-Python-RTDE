"""Configuração do Sphinx para o projeto ur10-palletizer-rtde."""

import os
import sys

sys.path.insert(0, os.path.abspath("../../src"))

project = "UR10 Flexible Palletizer (RTDE)"
author = "Projeto de Robótica"
release = "0.1.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.mathjax",
    "sphinx.ext.viewcode",
]

templates_path = ["_templates"]
exclude_patterns = []

language = "pt_BR"
html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]
autodoc_typehints = "description"

#!/usr/bin/env python3
"""Atalho: gera sitemap.xml, robots.txt e o SEO estático (ver gerar_seo.py). Rodar a cada casa nova."""
import runpy, pathlib
runpy.run_path(str(pathlib.Path(__file__).with_name("gerar_seo.py")), run_name="__main__")

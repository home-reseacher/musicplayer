# -*- coding: utf-8 -*-
"""Совместимость: то же, что ./allplayer / Compatibility: same as ./allplayer"""
import os
import runpy
import sys

here = os.path.dirname(os.path.realpath(__file__))
sys.argv[0] = os.path.join(here, "allplayer")
runpy.run_path(sys.argv[0], run_name="__main__")

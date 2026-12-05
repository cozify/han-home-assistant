"""Appliance learning (NILM) for the Cozify HAN integration.

Pure Python, no Home Assistant imports, so it can be tested and replayed
offline. Everything stays local: nothing here talks to the network.
"""
from .detector import Event, StepDetector
from .engine import NilmEngine
from .model import Model
from .signatures import Cycle, Library, Signature
from .store import Store

__all__ = ["Cycle", "Event", "Library", "Model", "NilmEngine", "Signature", "StepDetector", "Store"]

"""Importer of HULC projects (.ctehexml files) into OpenSimula project dictionaries.

Based on the HULC importer written by Emilio Argüeso Camacho for his final degree
project (TFG) at the Universidad de Sevilla.
"""

from .importer import read_ctehexml

__all__ = ["read_ctehexml"]

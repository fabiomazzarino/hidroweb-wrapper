# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Python wrapper for the ANA HidroWeb REST API."""

from .HidroWebConsts import HidroWebConsts
from .HidroWebWrapper import HidroWebWrapper

__version__ = "0.1.1"
__all__ = ["HidroWebWrapper", "HidroWebConsts", "__version__"]
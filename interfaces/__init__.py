# -*- coding: utf-8 -*-
"""Интерфейсы PDF Converter."""
from .base import (
    IOCREngine,
    ITextProcessor,
    ITranslator,
    IImageConverter,
    IOutputFormatter,
)

__all__ = [
    'IOCREngine',
    'ITextProcessor',
    'ITranslator',
    'IImageConverter',
    'IOutputFormatter',
]
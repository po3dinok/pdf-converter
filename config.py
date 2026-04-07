# -*- coding: utf-8 -*-
"""Конфигурация PDF Converter."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# API Keys
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# Global constants
STREAM_TIMEOUT = 600
OCR_RETRIES = 2
OCR_RESET_INTERVAL = 20
OCR_COOLDOWN_SECONDS = 15
CHUNK_MAX_TOKENS = 800
CHUNK_OVERLAP_LINES = 0
CHUNK_SEPARATOR = None
DEEPSEEK_RETRIES = 3
DEEPSEEK_RETRY_DELAY = 2

# Pandoc path
def get_pandoc_path() -> str:
    """Определяет путь к pandoc."""
    import subprocess
    from pathlib import Path
    
    try:
        subprocess.run(["where", "pandoc"], capture_output=True, check=True, shell=True)
        return "pandoc"
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    
    windows_paths = [
        Path.home() / "Desktop" / "pandoc" / "pandoc-3.9" / "pandoc.exe",
        Path("C:/Program Files/Pandoc/pandoc.exe"),
        Path("C:/Program Files (x86)/Pandoc/pandoc.exe"),
        Path.home() / "AppData/Local/Pandoc/pandoc.exe",
    ]
    
    for pandoc_path in windows_paths:
        if pandoc_path.exists():
            return str(pandoc_path)
    
    return "pandoc"

PANDOC_PATH = get_pandoc_path()

# Default output directory
DEFAULT_OUTPUT_DIR = Path.home() / "Desktop" / "pdf_converter_output"
DEFAULT_OUTPUT_DIR.mkdir(exist_ok=True)


@dataclass
class ConverterConfig:
    """Конфигурация конвертера PDF."""
    
    ocr_model: str = 'glm-ocr:latest'
    ocr_prompt: Optional[str] = None
    formula_mode: bool = False
    ocr_reset_interval: int = OCR_RESET_INTERVAL
    ocr_cooldown_seconds: int = OCR_COOLDOWN_SECONDS
    
    batch_size: int = 1
    split_mode: str = 'none'
    dpi: int = 150
    
    use_deepseek: bool = True
    deepseek_api_key: Optional[str] = None
    enable_translation: bool = True
    skip_postprocess: bool = False
    target_lang: str = 'Russian'
    
    output_format: str = 'md'
    output_dir: Path = field(default_factory=lambda: DEFAULT_OUTPUT_DIR)
    
    max_workers: int = 1
    chunk_size_tokens: int = CHUNK_MAX_TOKENS
    chunk_separator: Optional[str] = CHUNK_SEPARATOR
    
    stream_timeout: int = STREAM_TIMEOUT
    ocr_retries: int = OCR_RETRIES
    
    pandoc_path: str = PANDOC_PATH
    stream_output: bool = True
    
    def __post_init__(self):
        if self.deepseek_api_key is None:
            self.deepseek_api_key = DEEPSEEK_API_KEY
        
        if isinstance(self.output_dir, str):
            self.output_dir = Path(self.output_dir)
        
        self.output_dir.mkdir(exist_ok=True)
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ConverterConfig':
        if 'output_dir' in data and isinstance(data['output_dir'], str):
            data['output_dir'] = Path(data['output_dir'])
        return cls(**data)
    
    def to_dict(self) -> dict:
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Path):
                result[key] = str(value)
            else:
                result[key] = value
        return result


DEFAULT_CONFIG = ConverterConfig()

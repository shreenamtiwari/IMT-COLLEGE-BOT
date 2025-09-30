"""
Utility functions for file handling, validation, and common operations.
"""
import os
import logging
from typing import Optional, List, Tuple
from datetime import datetime
import json
import pypdf
import docx
import pandas as pd
from exceptions import FileProcessingError

logger = logging.getLogger(__name__)


def extract_text_from_file(file_path: str, file_extension: str) -> Optional[str]:
    """
    Extract text content from various file types.
    
    Args:
        file_path: Path to the file
        file_extension: File extension (e.g., '.pdf', '.docx')
    
    Returns:
        Extracted text or None if extraction fails
    
    Raises:
        FileProcessingError: If file processing fails
    """
    text = ""
    
    try:
        if not os.path.exists(file_path):
            raise FileProcessingError(f"File not found: {file_path}")
        
        if file_extension == '.pdf':
            with open(file_path, 'rb') as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text
        
        elif file_extension == '.docx':
            doc = docx.Document(file_path)
            for para in doc.paragraphs:
                text += para.text + "\n"
        
        elif file_extension in ['.csv', '.xlsx', '.xls']:
            if file_extension == '.csv':
                df = pd.read_csv(file_path)
            else:
                df = pd.read_excel(file_path)
            text = df.to_string()
        
        elif file_extension == '.json':
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                text = json.dumps(data, indent=2)
        
        else:
            # Try to read as plain text
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
        
        if not text or not text.strip():
            logger.warning(f"No text extracted from {file_path}")
            return None
        
        return text.strip()
    
    except Exception as e:
        logger.error(f"Error extracting text from {file_path}: {e}")
        raise FileProcessingError(f"Failed to extract text from file: {str(e)}")


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
    """
    Split text into overlapping chunks.
    
    Args:
        text: Text to chunk
        chunk_size: Size of each chunk
        overlap: Overlap between chunks
    
    Returns:
        List of text chunks
    """
    if not text:
        return []
    
    chunks = []
    start = 0
    text_length = len(text)
    
    while start < text_length:
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start += chunk_size - overlap
    
    return chunks


def safe_file_operation(operation, *args, **kwargs):
    """
    Safely execute a file operation with error handling.
    
    Args:
        operation: Function to execute
        *args, **kwargs: Arguments to pass to the operation
    
    Returns:
        Result of the operation or None on error
    """
    try:
        return operation(*args, **kwargs)
    except Exception as e:
        logger.error(f"File operation failed: {e}")
        return None


def cleanup_temp_file(file_path: str) -> bool:
    """
    Safely remove a temporary file.
    
    Args:
        file_path: Path to the file to remove
    
    Returns:
        True if successful, False otherwise
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Removed temporary file: {file_path}")
            return True
        return False
    except Exception as e:
        logger.error(f"Failed to remove temporary file {file_path}: {e}")
        return False


def ensure_directory_exists(directory: str) -> bool:
    """
    Ensure a directory exists, creating it if necessary.
    
    Args:
        directory: Path to the directory
    
    Returns:
        True if directory exists or was created, False otherwise
    """
    try:
        os.makedirs(directory, exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"Failed to create directory {directory}: {e}")
        return False


def format_file_size(size_bytes: int) -> str:
    """
    Format file size in human-readable format.
    
    Args:
        size_bytes: File size in bytes
    
    Returns:
        Formatted string (e.g., "1.5 MB")
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def get_file_info(file_path: str) -> Optional[dict]:
    """
    Get information about a file.
    
    Args:
        file_path: Path to the file
    
    Returns:
        Dictionary with file information or None if file doesn't exist
    """
    try:
        if not os.path.exists(file_path):
            return None
        
        stat = os.stat(file_path)
        return {
            'size': stat.st_size,
            'size_formatted': format_file_size(stat.st_size),
            'created': datetime.fromtimestamp(stat.st_ctime),
            'modified': datetime.fromtimestamp(stat.st_mtime),
            'extension': os.path.splitext(file_path)[1]
        }
    except Exception as e:
        logger.error(f"Failed to get file info for {file_path}: {e}")
        return None

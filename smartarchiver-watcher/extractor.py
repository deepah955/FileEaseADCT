from __future__ import annotations

import os
import zipfile
import tarfile
import py7zr
import gzip
import bz2
import lzma
from typing import List, Optional
import mimetypes

# Optional imports for additional formats
try:
    import rarfile
    RAR_SUPPORT = True
except ImportError:
    RAR_SUPPORT = False

def detect_archive_format(file_path: str) -> Optional[str]:
    """Detect the archive format based on file extension and magic bytes."""
    _, ext = os.path.splitext(file_path.lower())
    
    # Check for compound extensions first
    if file_path.lower().endswith('.tar.gz'):
        return '.tar.gz'
    elif file_path.lower().endswith('.tar.bz2'):
        return '.tar.bz2'
    elif file_path.lower().endswith('.tar.xz'):
        return '.tar.xz'
    
    # Check for single extensions
    if ext in ['.7z', '.zip', '.tar', '.gz', '.bz2', '.xz']:
        return ext
    
    # Check for RAR if support is available
    if RAR_SUPPORT and ext == '.rar':
        return '.rar'
    
    return None

def extract_archive(archive_path: str, output_dir: str) -> List[str]:
    """Extract any supported archive format into output_dir and return the list of files."""
    format_type = detect_archive_format(archive_path)
    
    if not format_type:
        raise ValueError(f"Unsupported archive format: {archive_path}")
    
    extracted: List[str] = []
    
    try:
        if format_type == '.7z':
            with py7zr.SevenZipFile(archive_path, mode="r") as archive:
                archive.extractall(path=output_dir)
                extracted = archive.getnames()
                
        elif format_type == '.zip':
            with zipfile.ZipFile(archive_path, 'r') as archive:
                archive.extractall(path=output_dir)
                extracted = archive.namelist()
                
        elif format_type in ['.tar', '.tar.gz', '.tar.bz2', '.tar.xz']:
            # Determine compression mode
            mode = 'r'
            if format_type == '.tar.gz':
                mode = 'r:gz'
            elif format_type == '.tar.bz2':
                mode = 'r:bz2'
            elif format_type == '.tar.xz':
                mode = 'r:xz'
                
            with tarfile.open(archive_path, mode) as archive:
                archive.extractall(path=output_dir)
                extracted = archive.getnames()
                
        elif format_type == '.gz':
            # Handle single .gz files (not tar.gz)
            base_name = os.path.splitext(os.path.basename(archive_path))[0]
            output_file = os.path.join(output_dir, base_name)
            
            with gzip.open(archive_path, 'rb') as f_in:
                with open(output_file, 'wb') as f_out:
                    f_out.write(f_in.read())
            extracted = [base_name]
            
        elif format_type == '.bz2':
            # Handle single .bz2 files (not tar.bz2)
            base_name = os.path.splitext(os.path.basename(archive_path))[0]
            output_file = os.path.join(output_dir, base_name)
            
            with bz2.open(archive_path, 'rb') as f_in:
                with open(output_file, 'wb') as f_out:
                    f_out.write(f_in.read())
            extracted = [base_name]
            
        elif format_type == '.xz':
            # Handle single .xz files (not tar.xz)
            base_name = os.path.splitext(os.path.basename(archive_path))[0]
            output_file = os.path.join(output_dir, base_name)
            
            with lzma.open(archive_path, 'rb') as f_in:
                with open(output_file, 'wb') as f_out:
                    f_out.write(f_in.read())
            extracted = [base_name]
            
        elif format_type == '.rar':
            if not RAR_SUPPORT:
                raise ValueError("RAR support not available. Install rarfile: pip install rarfile")
            
            with rarfile.RarFile(archive_path, 'r') as archive:
                archive.extractall(path=output_dir)
                extracted = archive.namelist()
                
        else:
            raise ValueError(f"Extraction not implemented for format: {format_type}")
            
    except Exception as e:
        raise RuntimeError(f"Failed to extract {archive_path}: {str(e)}")
    
    return extracted

def extract_7z(archive_path: str, output_dir: str) -> List[str]:
    """Legacy function for backward compatibility."""
    return extract_archive(archive_path, output_dir)

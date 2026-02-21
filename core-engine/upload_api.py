"""
Upload API Server
FastAPI backend for receiving chunked uploads
"""

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, List
import os
import hashlib
import json
import time
import logging
from pathlib import Path
import uvicorn

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="File Upload API", version="1.0.0")

# Configuration
UPLOAD_DIR = "uploads"
TEMP_CHUNKS_DIR = "temp_chunks"
SESSIONS_DIR = "upload_sessions"

# Create directories
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(TEMP_CHUNKS_DIR, exist_ok=True)
os.makedirs(SESSIONS_DIR, exist_ok=True)

# In-memory session storage (use database in production)
upload_sessions: Dict[str, Dict] = {}


class UploadStartRequest(BaseModel):
    """Request to start upload session"""
    file_name: str
    file_size: int
    total_chunks: int
    chunk_size: int


class UploadFinalizeRequest(BaseModel):
    """Request to finalize upload"""
    session_id: str
    file_name: str
    file_size: int
    total_chunks: int
    checksums: Dict[str, str]


class UploadStatusResponse(BaseModel):
    """Upload status response"""
    session_id: str
    status: str
    uploaded_chunks: List[int]
    total_chunks: int
    progress_percentage: float


@app.get("/")
async def root():
    """API root endpoint"""
    return {
        "service": "File Upload API",
        "version": "1.0.0",
        "status": "running"
    }


@app.post("/api/upload/start")
async def start_upload(request: UploadStartRequest):
    """
    Start a new upload session
    
    Returns session_id for subsequent chunk uploads
    """
    import uuid
    
    session_id = str(uuid.uuid4())
    
    session_data = {
        "session_id": session_id,
        "file_name": request.file_name,
        "file_size": request.file_size,
        "total_chunks": request.total_chunks,
        "chunk_size": request.chunk_size,
        "uploaded_chunks": [],
        "failed_chunks": [],
        "checksums": {},
        "status": "pending",
        "created_at": time.time(),
        "updated_at": time.time()
    }
    
    # Store session
    upload_sessions[session_id] = session_data
    
    # Save to disk
    session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
    with open(session_file, 'w') as f:
        json.dump(session_data, f, indent=2)
    
    logger.info(f"Upload session started: {session_id} for {request.file_name}")
    
    return {
        "success": True,
        "session_id": session_id,
        "message": "Upload session created"
    }


@app.post("/api/upload/chunk")
async def upload_chunk(
    session_id: str = Form(...),
    chunk_index: int = Form(...),
    total_chunks: int = Form(...),
    chunk_hash: str = Form(...),
    file_name: str = Form(...),
    chunk: UploadFile = File(...)
):
    """
    Upload a single chunk
    
    Validates chunk integrity and stores it
    """
    # Load session
    session = upload_sessions.get(session_id)
    if not session:
        # Try loading from disk
        session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
        if os.path.exists(session_file):
            with open(session_file, 'r') as f:
                session = json.load(f)
                upload_sessions[session_id] = session
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    
    # Update session status
    session['status'] = 'in_progress'
    session['updated_at'] = time.time()
    
    # Read chunk data
    chunk_data = await chunk.read()
    
    # Verify chunk hash
    calculated_hash = hashlib.md5(chunk_data).hexdigest()
    if calculated_hash != chunk_hash:
        logger.error(
            f"Chunk hash mismatch for session {session_id}, chunk {chunk_index}"
        )
        raise HTTPException(status_code=400, detail="Chunk hash mismatch")
    
    # Save chunk to temporary directory
    chunk_dir = os.path.join(TEMP_CHUNKS_DIR, session_id)
    os.makedirs(chunk_dir, exist_ok=True)
    
    chunk_file = os.path.join(chunk_dir, f"chunk_{chunk_index:06d}")
    with open(chunk_file, 'wb') as f:
        f.write(chunk_data)
    
    # Update session
    if chunk_index not in session['uploaded_chunks']:
        session['uploaded_chunks'].append(chunk_index)
    
    session['checksums'][str(chunk_index)] = chunk_hash
    
    # Save session
    session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
    with open(session_file, 'w') as f:
        json.dump(session, f, indent=2)
    
    progress = (len(session['uploaded_chunks']) / total_chunks) * 100
    
    logger.info(
        f"Chunk {chunk_index + 1}/{total_chunks} uploaded for session {session_id} "
        f"({progress:.1f}% complete)"
    )
    
    return {
        "success": True,
        "chunk_index": chunk_index,
        "uploaded_chunks": len(session['uploaded_chunks']),
        "total_chunks": total_chunks,
        "progress_percentage": progress
    }


@app.post("/api/upload/finalize")
async def finalize_upload(
    request: UploadFinalizeRequest,
    background_tasks: BackgroundTasks
):
    """
    Finalize upload by assembling chunks into final file
    """
    session = upload_sessions.get(request.session_id)
    if not session:
        # Try loading from disk
        session_file = os.path.join(SESSIONS_DIR, f"{request.session_id}.json")
        if os.path.exists(session_file):
            with open(session_file, 'r') as f:
                session = json.load(f)
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    
    # Verify all chunks are uploaded
    if len(session['uploaded_chunks']) != request.total_chunks:
        raise HTTPException(
            status_code=400,
            detail=f"Missing chunks: {len(session['uploaded_chunks'])}/{request.total_chunks}"
        )
    
    # Assemble file in background
    background_tasks.add_task(
        assemble_file,
        request.session_id,
        request.file_name,
        request.total_chunks
    )
    
    session['status'] = 'assembling'
    session['updated_at'] = time.time()
    
    # Save session
    session_file = os.path.join(SESSIONS_DIR, f"{request.session_id}.json")
    with open(session_file, 'w') as f:
        json.dump(session, f, indent=2)
    
    logger.info(f"Finalizing upload for session {request.session_id}")
    
    return {
        "success": True,
        "message": "File assembly started",
        "session_id": request.session_id
    }


def assemble_file(session_id: str, file_name: str, total_chunks: int):
    """
    Assemble chunks into final file (background task)
    """
    try:
        output_file = os.path.join(UPLOAD_DIR, file_name)
        chunk_dir = os.path.join(TEMP_CHUNKS_DIR, session_id)
        
        logger.info(f"Assembling file: {file_name}")
        
        with open(output_file, 'wb') as outfile:
            for chunk_index in range(total_chunks):
                chunk_file = os.path.join(chunk_dir, f"chunk_{chunk_index:06d}")
                
                if not os.path.exists(chunk_file):
                    logger.error(f"Missing chunk file: {chunk_file}")
                    raise FileNotFoundError(f"Chunk {chunk_index} not found")
                
                with open(chunk_file, 'rb') as infile:
                    outfile.write(infile.read())
        
        # Update session
        session = upload_sessions.get(session_id)
        if session:
            session['status'] = 'completed'
            session['output_file'] = output_file
            session['updated_at'] = time.time()
            
            session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
            with open(session_file, 'w') as f:
                json.dump(session, f, indent=2)
        
        # Cleanup chunks
        import shutil
        shutil.rmtree(chunk_dir, ignore_errors=True)
        
        logger.info(f"File assembled successfully: {output_file}")
        
    except Exception as e:
        logger.error(f"Error assembling file: {e}")
        
        # Update session status
        session = upload_sessions.get(session_id)
        if session:
            session['status'] = 'failed'
            session['error'] = str(e)
            session['updated_at'] = time.time()
            
            session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
            with open(session_file, 'w') as f:
                json.dump(session, f, indent=2)


@app.get("/api/upload/status/{session_id}")
async def get_upload_status(session_id: str):
    """
    Get upload status for a session
    """
    session = upload_sessions.get(session_id)
    if not session:
        # Try loading from disk
        session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
        if os.path.exists(session_file):
            with open(session_file, 'r') as f:
                session = json.load(f)
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    
    progress = 0
    if session['total_chunks'] > 0:
        progress = (len(session['uploaded_chunks']) / session['total_chunks']) * 100
    
    return UploadStatusResponse(
        session_id=session_id,
        status=session['status'],
        uploaded_chunks=session['uploaded_chunks'],
        total_chunks=session['total_chunks'],
        progress_percentage=progress
    )


@app.post("/api/upload/resume")
async def resume_upload(session_id: str):
    """
    Resume an interrupted upload
    
    Returns list of missing chunks
    """
    session = upload_sessions.get(session_id)
    if not session:
        # Try loading from disk
        session_file = os.path.join(SESSIONS_DIR, f"{session_id}.json")
        if os.path.exists(session_file):
            with open(session_file, 'r') as f:
                session = json.load(f)
                upload_sessions[session_id] = session
        else:
            raise HTTPException(status_code=404, detail="Session not found")
    
    # Calculate missing chunks
    all_chunks = set(range(session['total_chunks']))
    uploaded_chunks = set(session['uploaded_chunks'])
    missing_chunks = sorted(list(all_chunks - uploaded_chunks))
    
    logger.info(
        f"Resume requested for session {session_id}: "
        f"{len(missing_chunks)} chunks remaining"
    )
    
    return {
        "success": True,
        "session_id": session_id,
        "uploaded_chunks": session['uploaded_chunks'],
        "missing_chunks": missing_chunks,
        "total_chunks": session['total_chunks']
    }


@app.get("/api/stats")
async def get_statistics():
    """
    Get upload statistics
    """
    total_sessions = len(upload_sessions)
    completed = sum(1 for s in upload_sessions.values() if s['status'] == 'completed')
    in_progress = sum(1 for s in upload_sessions.values() if s['status'] == 'in_progress')
    failed = sum(1 for s in upload_sessions.values() if s['status'] == 'failed')
    
    # Calculate total uploaded size
    total_uploaded_bytes = 0
    for session in upload_sessions.values():
        if session['status'] == 'completed':
            total_uploaded_bytes += session.get('file_size', 0)
    
    return {
        "total_sessions": total_sessions,
        "completed": completed,
        "in_progress": in_progress,
        "failed": failed,
        "total_uploaded_mb": total_uploaded_bytes / (1024 * 1024),
        "uptime_seconds": time.time() - app.state.start_time if hasattr(app.state, 'start_time') else 0
    }


@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    app.state.start_time = time.time()
    logger.info("Upload API server started")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    logger.info("Upload API server shutting down")


if __name__ == "__main__":
    uvicorn.run(
        "upload_api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )

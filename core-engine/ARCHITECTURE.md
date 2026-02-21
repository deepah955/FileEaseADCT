# System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    EVENT-DRIVEN FILE PROCESSING SYSTEM                       │
│                         (Patent-Protected Core Engine)                       │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│  LAYER 1: FILE MONITORING (Event-Driven)                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐         ┌──────────────┐         ┌──────────────┐        │
│  │ Watch Folder │────────▶│  Watchdog    │────────▶│ File Created │        │
│  │  ./uploads   │         │   Observer   │         │    Event     │        │
│  └──────────────┘         └──────────────┘         └──────┬───────┘        │
│                                                            │                 │
│                                                            ▼                 │
└────────────────────────────────────────────────────────────┼────────────────┘
                                                             │
┌────────────────────────────────────────────────────────────┼────────────────┐
│  LAYER 2: COMPRESSION DECISION ENGINE (Adaptive AI)        │                │
├────────────────────────────────────────────────────────────┼────────────────┤
│                                                             ▼                │
│  ┌─────────────────────────────────────────────────────────────────┐        │
│  │  File Analysis                                                  │        │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐         │        │
│  │  │ File Type    │  │  File Size   │  │   Network    │         │        │
│  │  │  Detection   │  │   Analysis   │  │   Bandwidth  │         │        │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘         │        │
│  │         │                 │                 │                  │        │
│  │         └─────────────────┼─────────────────┘                  │        │
│  │                           ▼                                     │        │
│  │         ┌─────────────────────────────────┐                    │        │
│  │         │  Compression Decision Logic     │                    │        │
│  │         │  ┌──────────────────────────┐   │                    │        │
│  │         │  │ Already compressed?      │   │                    │        │
│  │         │  │   → SKIP                 │   │                    │        │
│  │         │  ├──────────────────────────┤   │                    │        │
│  │         │  │ Highly compressible?     │   │                    │        │
│  │         │  │   Small → 7z             │   │                    │        │
│  │         │  │   Medium → tar.gz        │   │                    │        │
│  │         │  │   Large → zip            │   │                    │        │
│  │         │  ├──────────────────────────┤   │                    │        │
│  │         │  │ Slow network?            │   │                    │        │
│  │         │  │   → zip (fast)           │   │                    │        │
│  │         │  └──────────────────────────┘   │                    │        │
│  │         └─────────────┬───────────────────┘                    │        │
│  └───────────────────────┼────────────────────────────────────────┘        │
│                          │                                                  │
│                          ▼                                                  │
│         ┌────────────────────────────────┐                                 │
│         │  Compression (if beneficial)   │                                 │
│         │  - 7z / tar.gz / zip / gz      │                                 │
│         └────────────────┬───────────────┘                                 │
└──────────────────────────┼──────────────────────────────────────────────────┘
                           │
┌──────────────────────────┼──────────────────────────────────────────────────┐
│  LAYER 3: NETWORK MONITORING & RECOVERY                    │                │
├──────────────────────────┼──────────────────────────────────┼───────────────┤
│                          │                                  │                │
│  ┌───────────────────────▼──────────────────┐              │                │
│  │  Network Monitor (Background Thread)     │              │                │
│  │  ┌────────────────────────────────────┐  │              │                │
│  │  │ Check Connectivity (every 5s)      │  │              │                │
│  │  │  - Socket test (8.8.8.8:53)        │  │              │                │
│  │  │  - HTTP test (google.com)          │  │              │                │
│  │  │  - Latency measurement             │  │              │                │
│  │  └────────────────┬───────────────────┘  │              │                │
│  │                   │                       │              │                │
│  │                   ▼                       │              │                │
│  │  ┌────────────────────────────────────┐  │              │                │
│  │  │ Status: CONNECTED / DISCONNECTED   │  │              │                │
│  │  └────────────────┬───────────────────┘  │              │                │
│  │                   │                       │              │                │
│  │                   ├──────▶ on_disconnected() → PAUSE    │                │
│  │                   └──────▶ on_connected() → RESUME      │                │
│  └──────────────────────────────────────────┘              │                │
│                                                             │                │
└─────────────────────────────────────────────────────────────┼────────────────┘
                                                              │
┌─────────────────────────────────────────────────────────────┼────────────────┐
│  LAYER 4: CHUNKED UPLOAD SYSTEM (Resilient Transfer)       │                │
├─────────────────────────────────────────────────────────────┼────────────────┤
│                                                              ▼                │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  File Segmentation                                               │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  File (100 MB)                                             │  │       │
│  │  │  ├─ Chunk 0 (5 MB) ─ MD5: abc123                          │  │       │
│  │  │  ├─ Chunk 1 (5 MB) ─ MD5: def456                          │  │       │
│  │  │  ├─ Chunk 2 (5 MB) ─ MD5: ghi789                          │  │       │
│  │  │  ├─ ...                                                    │  │       │
│  │  │  └─ Chunk 19 (5 MB) ─ MD5: xyz999                         │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
│                                     │                                        │
│                                     ▼                                        │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Upload Session                                                  │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  session_id: "abc-123-def-456"                             │  │       │
│  │  │  file_name: "document.zip"                                 │  │       │
│  │  │  total_chunks: 20                                          │  │       │
│  │  │  uploaded_chunks: [0, 1, 2, 3, 4, 5]  ✅                   │  │       │
│  │  │  failed_chunks: [6]  ❌                                    │  │       │
│  │  │  status: "in_progress"                                     │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
│                                     │                                        │
│                                     ▼                                        │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Checkpoint System                                               │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  .upload_checkpoints/abc-123-def-456.json                  │  │       │
│  │  │  {                                                          │  │       │
│  │  │    "uploaded_chunks": [0,1,2,3,4,5],                       │  │       │
│  │  │    "checksums": {"0": "abc", "1": "def", ...}              │  │       │
│  │  │  }                                                          │  │       │
│  │  │  ↓ Saved after EVERY chunk                                 │  │       │
│  │  │  ↓ Enables resume from exact position                      │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
│                                     │                                        │
│                                     ▼                                        │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Upload with Retry                                               │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  For each chunk:                                           │  │       │
│  │  │    Try upload (max 3 retries)                              │  │       │
│  │  │      Attempt 1: immediate                                  │  │       │
│  │  │      Attempt 2: wait 2s (exponential backoff)              │  │       │
│  │  │      Attempt 3: wait 4s                                    │  │       │
│  │  │    If success: mark uploaded, save checkpoint              │  │       │
│  │  │    If fail: mark failed, save checkpoint                   │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
└─────────────────────────────────────┼──────────────────────────────────────┘
                                      │
┌─────────────────────────────────────┼──────────────────────────────────────┐
│  LAYER 5: UPLOAD API SERVER (FastAPI)              │                        │
├─────────────────────────────────────┼──────────────┼───────────────────────┤
│                                     ▼              │                        │
│  ┌──────────────────────────────────────────────────────────────────┐      │
│  │  REST API Endpoints                                              │      │
│  │  ┌────────────────────────────────────────────────────────────┐  │      │
│  │  │  POST /api/upload/start                                    │  │      │
│  │  │    → Create session, return session_id                     │  │      │
│  │  ├────────────────────────────────────────────────────────────┤  │      │
│  │  │  POST /api/upload/chunk                                    │  │      │
│  │  │    → Receive chunk, verify MD5, save to temp               │  │      │
│  │  ├────────────────────────────────────────────────────────────┤  │      │
│  │  │  POST /api/upload/finalize                                 │  │      │
│  │  │    → Assemble chunks into final file                       │  │      │
│  │  ├────────────────────────────────────────────────────────────┤  │      │
│  │  │  GET /api/upload/status/:session_id                        │  │      │
│  │  │    → Return progress (uploaded/total chunks)               │  │      │
│  │  ├────────────────────────────────────────────────────────────┤  │      │
│  │  │  POST /api/upload/resume                                   │  │      │
│  │  │    → Return list of missing chunks                         │  │      │
│  │  ├────────────────────────────────────────────────────────────┤  │      │
│  │  │  GET /api/stats                                            │  │      │
│  │  │    → Return server statistics                              │  │      │
│  │  └────────────────────────────────────────────────────────────┘  │      │
│  └──────────────────────────────────┬───────────────────────────────┘      │
│                                     │                                       │
│                                     ▼                                       │
│  ┌──────────────────────────────────────────────────────────────────┐      │
│  │  File Assembly (Background Task)                                 │      │
│  │  ┌────────────────────────────────────────────────────────────┐  │      │
│  │  │  1. Read chunk_0, chunk_1, ..., chunk_19                   │  │      │
│  │  │  2. Concatenate into final file                            │  │      │
│  │  │  3. Save to uploads/document.zip                           │  │      │
│  │  │  4. Cleanup temp chunks                                    │  │      │
│  │  │  5. Update session status: "completed"                     │  │      │
│  │  └────────────────────────────────────────────────────────────┘  │      │
│  └──────────────────────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│  LAYER 6: PERFORMANCE MONITORING (Analytics)                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Metrics Collection (Background Thread)                          │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  CPU Usage:        5% (vs 20% polling)                     │  │       │
│  │  │  Memory Usage:     150 MB                                  │  │       │
│  │  │  Network Sent:     500 MB                                  │  │       │
│  │  │  Network Received: 50 MB                                   │  │       │
│  │  │  Latency:          25 ms                                   │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
│                                     │                                        │
│                                     ▼                                        │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Compression Metrics                                             │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  Total Compressions:     150                               │  │       │
│  │  │  Average Ratio:          0.35 (65% reduction)              │  │       │
│  │  │  Total Time:             375 seconds                       │  │       │
│  │  │  Bandwidth Saved:        3.2 GB                            │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────┬───────────────────────────────┘       │
│                                     │                                        │
│                                     ▼                                        │
│  ┌──────────────────────────────────────────────────────────────────┐       │
│  │  Upload Metrics                                                  │       │
│  │  ┌────────────────────────────────────────────────────────────┐  │       │
│  │  │  Total Uploads:          145                               │  │       │
│  │  │  Successful:             138 (95%)                         │  │       │
│  │  │  Failed:                 7 (5%)                            │  │       │
│  │  │  Average Speed:          15.5 Mbps                         │  │       │
│  │  │  Network Interruptions:  12                                │  │       │
│  │  │  Auto-Resumed:           12 (100%)                         │  │       │
│  │  └────────────────────────────────────────────────────────────┘  │       │
│  └──────────────────────────────────────────────────────────────────┘       │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│  DATA FLOW EXAMPLE                                                           │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  1. User drops "document.txt" (100 MB) into watch folder                    │
│     ↓                                                                        │
│  2. Watchdog detects file creation event (instant, no polling)              │
│     ↓                                                                        │
│  3. Compression Engine analyzes:                                            │
│     - File type: text (highly compressible)                                 │
│     - Size: 100 MB (medium)                                                 │
│     - Network: 10 Mbps (moderate)                                           │
│     - Decision: Compress with tar.gz                                        │
│     ↓                                                                        │
│  4. Compress: 100 MB → 25 MB (75% reduction) in 15 seconds                  │
│     ↓                                                                        │
│  5. Network Monitor checks: Connected ✅                                     │
│     ↓                                                                        │
│  6. Chunked Uploader:                                                       │
│     - Create session: abc-123                                               │
│     - Split into 5 chunks (5 MB each)                                       │
│     - Upload chunk 0 ✅ → save checkpoint                                    │
│     - Upload chunk 1 ✅ → save checkpoint                                    │
│     - Upload chunk 2 ✅ → save checkpoint                                    │
│     - Upload chunk 3 ❌ (network error)                                      │
│       → Retry 1: wait 2s → ✅                                                │
│       → save checkpoint                                                     │
│     - Upload chunk 4 ✅ → save checkpoint                                    │
│     ↓                                                                        │
│  7. Finalize upload → Server assembles chunks                               │
│     ↓                                                                        │
│  8. Performance Monitor records:                                            │
│     - Compression: 100 MB → 25 MB (75% saved)                               │
│     - Upload: 25 MB in 20 seconds (10 Mbps)                                 │
│     - Total time: 35 seconds                                                │
│     - Time saved: 45 seconds (vs direct upload)                             │
│     ↓                                                                        │
│  9. Cleanup: Delete compressed file                                         │
│     ↓                                                                        │
│  10. Done! ✅                                                                 │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Key Innovations

### 1. Zero-Scan Event-Driven Architecture
- Traditional: Poll directory every N seconds (CPU intensive)
- **Our System**: OS-level filesystem events (zero overhead)

### 2. Adaptive Compression Intelligence
- Traditional: Fixed compression or manual selection
- **Our System**: AI-based decision using file type + size + network

### 3. Chunk-Based Resilience
- Traditional: Upload fails → start over
- **Our System**: Resume from last successful chunk

### 4. Network-Aware Processing
- Traditional: Ignore network conditions
- **Our System**: Adjust compression based on bandwidth

### 5. Automatic Recovery
- Traditional: Manual intervention required
- **Our System**: Auto-pause, auto-resume, zero data loss

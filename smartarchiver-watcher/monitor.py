import os
import time
from typing import Callable, Optional
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class _CreatedHandler(FileSystemEventHandler):
    def __init__(self, on_created: Optional[Callable[[str], None]] = None) -> None:
        super().__init__()
        self._on_created = on_created

    def _trigger(self, path: str) -> None:
        if self._on_created:
            time.sleep(0.2)
            self._on_created(path)

    def on_created(self, event):  # type: ignore[override]
        if event.is_directory:
            return
        self._trigger(event.src_path)

    def on_modified(self, event):  # type: ignore[override]
        if event.is_directory:
            return
        self._trigger(event.src_path)

    def on_moved(self, event):  # type: ignore[override]
        if event.is_directory:
            return
        # When a browser finishes download, it often renames temp -> final
        self._trigger(getattr(event, "dest_path", event.src_path))


class DirectoryMonitor:
    def __init__(self, path: str, on_created: Optional[Callable[[str], None]] = None, recursive: bool = False) -> None:
        self.path = path
        self.recursive = recursive
        self._observer = Observer()
        self._handler = _CreatedHandler(on_created)

    def start(self) -> None:
        if not os.path.isdir(self.path):
            raise NotADirectoryError(self.path)
        self._observer.schedule(self._handler, self.path, recursive=self.recursive)
        self._observer.start()

    def stop(self) -> None:
        try:
            self._observer.stop()
        finally:
            self._observer.join(timeout=5)

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import threading
import os
import logging
from datetime import datetime

try:
    from .monitor import DirectoryMonitor  # type: ignore
    from .extractor import detect_archive_format  # type: ignore
except Exception:
    import os as _os
    import sys as _sys
    _sys.path.append(_os.path.dirname(__file__))
    from monitor import DirectoryMonitor  # type: ignore
    from extractor import detect_archive_format  # type: ignore


class LogHandler(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget
        
    def emit(self, record):
        msg = self.format(record)
        self.text_widget.insert(tk.END, f"{msg}\n")
        self.text_widget.see(tk.END)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Smart Archiver Watcher - Multi-Format")
        self.geometry("700x500")
        
        self.watch_path_var = tk.StringVar(value=os.path.expanduser("~"))
        self.output_path_var = tk.StringVar(value="")
        self.recursive_var = tk.BooleanVar(value=True)
        
        self._monitor: DirectoryMonitor | None = None
        self._setup_ui()
        self._setup_logging()
        
    def _setup_ui(self):
        # Watch directory selection
        tk.Label(self, text="Watch directory:").grid(row=0, column=0, sticky="w", padx=8, pady=8)
        tk.Entry(self, textvariable=self.watch_path_var, width=50).grid(row=0, column=1, padx=8)
        tk.Button(self, text="Browse", command=self._choose_watch_dir).grid(row=0, column=2, padx=4)
        
        # Output directory selection
        tk.Label(self, text="Output directory (optional):").grid(row=1, column=0, sticky="w", padx=8, pady=8)
        tk.Entry(self, textvariable=self.output_path_var, width=50).grid(row=1, column=1, padx=8)
        tk.Button(self, text="Browse", command=self._choose_output_dir).grid(row=1, column=2, padx=4)
        
        # Options
        tk.Checkbutton(self, text="Recursive", variable=self.recursive_var).grid(row=2, column=1, sticky="w", padx=8)
        
        # Control buttons
        self.start_button = tk.Button(self, text="Start Watching", command=self._toggle, bg="green", fg="white")
        self.start_button.grid(row=3, column=1, pady=16)
        
        # Status
        self.status_label = tk.Label(self, text="Status: Ready", fg="blue")
        self.status_label.grid(row=4, column=0, columnspan=3, pady=8)
        
        # Log display
        tk.Label(self, text="Activity Log:").grid(row=5, column=0, sticky="w", padx=8, pady=8)
        self.log_text = scrolledtext.ScrolledText(self, height=15, width=80)
        self.log_text.grid(row=6, column=0, columnspan=3, padx=8, pady=8)
        
    def _setup_logging(self):
        # Configure logging to use our custom handler
        logger = logging.getLogger()
        logger.setLevel(logging.INFO)
        
        # Remove existing handlers
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            
        # Add our custom handler
        log_handler = LogHandler(self.log_text)
        log_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        logger.addHandler(log_handler)
        
    def _choose_watch_dir(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.watch_path_var.set(path)
            
    def _choose_output_dir(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.output_path_var.set(path)
            
    def _toggle(self) -> None:
        if self._monitor is None:
            path = self.watch_path_var.get()
            if not os.path.isdir(path):
                messagebox.showerror("Error", "Please choose a valid directory to watch.")
                return
                
            def on_created(file_path: str) -> None:
                if os.path.isfile(file_path):
                    # Check if it's an archive
                    if detect_archive_format(file_path):
                        threading.Thread(
                            target=self._extract_archive, 
                            args=(file_path,), 
                            daemon=True
                        ).start()
                    else:
                        logging.info(f"Ignoring non-archive file: {os.path.basename(file_path)}")
                        
            self._monitor = DirectoryMonitor(path, on_created=on_created, recursive=self.recursive_var.get())
            self._monitor.start()
            
            self.start_button.configure(text="Stop Watching", bg="red")
            self.status_label.configure(text=f"Status: Watching {path}", fg="green")
            logging.info(f"Started watching {path} for archive files")
            
        else:
            self._monitor.stop()
            self._monitor = None
            self.start_button.configure(text="Start Watching", bg="green")
            self.status_label.configure(text="Status: Ready", fg="blue")
            logging.info("Stopped watching directory")
            
    def _extract_archive(self, file_path: str) -> None:
        """Extract an archive file in a background thread."""
        try:
            from .extractor import extract_archive
        except Exception:
            import os as _os
            import sys as _sys
            _sys.path.append(_os.path.dirname(__file__))
            from extractor import extract_archive
            
        archive_name = os.path.basename(file_path)
        output_dir = self.output_path_var.get()
        
        if output_dir:
            extract_to = os.path.join(output_dir, f"extract_{os.path.splitext(archive_name)[0]}")
        else:
            extract_to = os.path.join(os.path.dirname(file_path), f"extract_{os.path.splitext(archive_name)[0]}")
            
        os.makedirs(extract_to, exist_ok=True)
        
        try:
            extracted = extract_archive(file_path, extract_to)
            logging.info(f"Successfully extracted {archive_name} to {extract_to} ({len(extracted)} files)")
        except Exception as exc:
            logging.error(f"Failed to extract {archive_name}: {exc}")


def run_ui() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    run_ui()

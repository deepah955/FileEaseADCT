import os, time, zipfile, tarfile, gzip, threading, traceback
import uiautomation as auto
import pythoncom
from tkinter import Tk, Toplevel, StringVar, BooleanVar, Label, Button, Radiobutton, Checkbutton, filedialog, messagebox, Frame
import keyboard
def compress(src_path, fmt="zip", keep=True, add_ts=False):
    if not os.path.exists(src_path):
        raise FileNotFoundError(src_path)

    parent = os.path.dirname(src_path)
    base = os.path.basename(src_path)

    def with_ts(name):
        if not add_ts: return name
        import datetime as dt
        return f"{name}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"

    if fmt == "zip":
        
        out = os.path.join(parent, with_ts(base) + ".zip")
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            if os.path.isdir(src_path):
                for r, _, files in os.walk(src_path):
                    for f in files:
                        fp = os.path.join(r, f)
                        z.write(fp, os.path.relpath(fp, parent))
            else:
                z.write(src_path, arcname=os.path.basename(src_path))
        if not keep: os.remove(src_path)
        return out

    if fmt == "tar.gz":
        out = os.path.join(parent, with_ts(base) + ".tar.gz")
        with tarfile.open(out, "w:gz") as tar:
            tar.add(src_path, arcname=os.path.basename(src_path))
        if not keep: os.remove(src_path)
        return out

    if fmt == "gz":
        if os.path.isdir(src_path):
            raise ValueError(".gz can only be used for a single file")
        out = os.path.join(parent, with_ts(base) + ".gz")
        with open(src_path, "rb") as fin, gzip.open(out, "wb") as fout:
            fout.write(fin.read())
        if not keep: os.remove(src_path)
        return out

    if fmt == "7z":
        import py7zr
        out = os.path.join(parent, with_ts(base) + ".7z")
        with py7zr.SevenZipFile(out, "w") as z:
            if os.path.isdir(src_path):
                z.writeall(src_path, arcname=os.path.basename(src_path))
            else:
                z.write(src_path, arcname=os.path.basename(src_path))
        if not keep: os.remove(src_path)
        return out

    raise ValueError(f"Unsupported format: {fmt}")


def find_dialog_and_edit():
    """Find the foreground file dialog and its 'File name' edit control. We only WRITE to it."""
    try:
        # Get all windows and look for file dialogs
        windows = auto.GetRootControl().GetChildren()
        for window in windows:
            try:
                window_name = window.Name.lower()
                # Look for common file dialog patterns
                if any(keyword in window_name for keyword in ['open', 'upload', 'choose', 'select', 'browse']):
                    print(f"DEBUG: Found potential dialog: {window.Name}")
                    # Look for edit controls in this window
                    edit = find_edit_control(window)
                    if edit:
                        print(f"DEBUG: Found edit control in dialog: {window.Name}")
                        return window, edit
            except Exception as e:
                continue
        
        # Fallback: try foreground control method
        fg = auto.GetForegroundControl()
        dlg = fg
        while dlg and dlg.ControlTypeName not in ("WindowControl", "PaneControl"):
            dlg = dlg.GetParentControl()
        if not dlg:
            return None, None
        
        edit = find_edit_control(dlg)
        if edit:
            return dlg, edit
            
    except Exception as e:
        print(f"DEBUG: Error in find_dialog_and_edit: {e}")
        pass
    return None, None

def find_edit_control(parent):
    """Find edit control within a parent control"""
    try:
        # Try common automation IDs first
        for automation_id in ["1148", "1001", "1002"]:
            try:
                edit = parent.EditControl(AutomationId=automation_id)
                if edit.Exists(0.2):
                    return edit
            except Exception:
                continue
        
        # Search through all children
        stack = [parent]
        while stack:
            control = stack.pop()
            try:
                if control.ControlTypeName == "EditControl":
                    return control
                stack.extend(control.GetChildren())
            except Exception:
                continue
    except Exception:
        pass
    return None

def set_path_and_accept(dlg, edit, full_path):
    """Write only the archive filename into the 'File name' box and press Open/Enter."""
    filename = os.path.basename(full_path)
    folder = os.path.dirname(full_path)
    print("DEBUG: set_path_and_accept with full path =", full_path)
    print("DEBUG: filename =", filename)
    print("DEBUG: folder =", folder)

    try:
        vp = edit.GetValuePattern()
        vp.SetValue(filename)  # Only put the file name
        print("DEBUG: SetValue with filename worked")
    except Exception as e:
        print("DEBUG: SetValue failed:", e)
        try:
            edit.SetFocus()
            auto.SendKeys("^a"); time.sleep(0.1)
            auto.SendKeys(filename)
            print("DEBUG: Sent filename directly")
        except Exception as e2:
            print("DEBUG: SendKeys failed:", e2)

    try:
        for name in ("Open", "Upload", "Choose", "OK", "&Open", "&Upload"):
            btn = dlg.ButtonControl(Name=name)
            if btn.Exists(0.5):
                print("DEBUG: Found button", name)
                btn.Click()
                return
        auto.SendKeys("{Enter}")
        print("DEBUG: Pressed Enter")
    except Exception as e:
        print("DEBUG: Clicking button failed:", e)
        auto.SendKeys("{Enter}")

class DirectCompressionDialog:
    def __init__(self):
        self.root = Tk()
        self.root.title("AutoZip - Direct Upload")
        self.root.attributes("-topmost", True)
        self.root.geometry("700x600")
        
        # Center the window
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (700 // 2)
        y = (self.root.winfo_screenheight() // 2) - (600 // 2)
        self.root.geometry(f"700x700+{x}+{y}")
        
        self.path = StringVar(value="")
        self.fmt = StringVar(value="zip")
        self.keep = BooleanVar(value=True)
        self.ts = BooleanVar(value=False)

        # Title
        Label(self.root, text="AutoZip - Direct Upload", font=("Arial", 16, "bold"), 
              pady=15).pack()

        # File selection section
        file_frame = Label(self.root, text="Select file or folder to compress:", 
                          font=("Arial", 12, "bold"), pady=15)
        file_frame.pack()

        # Selected path display
        path_frame = Label(self.root, textvariable=self.path, wraplength=650, 
                          anchor="w", justify="left", bg="lightgray", relief="sunken", 
                          padx=15, pady=8, height=3, font=("Arial", 10))
        path_frame.pack(fill="x", padx=25, pady=15)

        # Browse buttons
        button_frame = Frame(self.root)
        button_frame.pack(pady=10)
        
        Button(button_frame, text="Browse File", width=18, height=2, command=self.pick_file, 
               bg="lightblue", font=("Arial", 10, "bold")).pack(side="left", padx=8)
        Button(button_frame, text="Browse Folder", width=18, height=2, command=self.pick_folder, 
               bg="lightgreen", font=("Arial", 10, "bold")).pack(side="left", padx=8)

        # Compression options section
        options_frame = Label(self.root, text="Compression Options:", 
                             font=("Arial", 12, "bold"), pady=25)
        options_frame.pack()

        # Format selection
        format_frame = Frame(self.root)
        format_frame.pack(pady=10)
        
        Label(format_frame, text="Format:", font=("Arial", 11, "bold")).pack(side="left", padx=(25, 15))
        for opt in ("zip", "7z", "tar.gz", "gz"):
            Radiobutton(format_frame, text=opt, value=opt, variable=self.fmt, 
                       font=("Arial", 10)).pack(side="left", padx=8)

        # Checkboxes
        checkbox_frame = Frame(self.root)
        checkbox_frame.pack(pady=15)
        
        Checkbutton(checkbox_frame, text="Keep original file", variable=self.keep, 
                   font=("Arial", 10)).pack(side="left", padx=25)
        Checkbutton(checkbox_frame, text="Add timestamp", variable=self.ts, 
                   font=("Arial", 10)).pack(side="left", padx=25)

        # Action buttons
        action_frame = Frame(self.root)
        action_frame.pack(pady=40)
        
        Button(action_frame, text="Create Archive & Upload", width=22, height=3, command=self.create_archive, 
               bg="green", fg="white", font=("Arial", 12, "bold")).pack(side="left", padx=20)
        Button(action_frame, text="Cancel", width=18, height=3, command=self.cancel, 
               bg="red", fg="white", font=("Arial", 12, "bold")).pack(side="left", padx=20)

        self.result = None

    def pick_file(self):
        p = filedialog.askopenfilename(title="Choose a file")
        if p: 
            self.path.set(p)

    def pick_folder(self):
        p = filedialog.askdirectory(title="Choose a folder")
        if p: 
            self.path.set(p)

    def create_archive(self):
        p = self.path.get().strip()
        print("DEBUG: create_archive() called with path =", p)
        
        if not p or not os.path.exists(p):
            messagebox.showinfo("AutoZip", "Please choose a valid file or folder.")
            print("DEBUG: invalid path")
            return
            
        if self.fmt.get() == "gz" and os.path.isdir(p):
            messagebox.showinfo("AutoZip", ".gz can only be used for a single file.")
            print("DEBUG: invalid format for folder with .gz")
            return

        try:
            out_path = compress(p, fmt=self.fmt.get(), keep=self.keep.get(), add_ts=self.ts.get())
            print("DEBUG: compress() returned", out_path)
            
            if out_path and os.path.exists(out_path):
                print("DEBUG: Archive created at", out_path)
                
                # Try to find and fill upload dialog
                self.try_fill_upload_dialog(out_path)
            else:
                messagebox.showerror("AutoZip", f"❌ Failed to create archive:\n{out_path}")
                print("DEBUG: Archive creation failed")
                
        except Exception as e:
            messagebox.showerror("AutoZip", f"Compression failed:\n{e}\n\n{traceback.format_exc(limit=1)}")
            print("DEBUG: compress() failed", e)

    def try_fill_upload_dialog(self, archive_path):
        """Try to find and fill an upload dialog with the created archive"""
        try:
            print("DEBUG: Searching for upload dialogs...")
            dlg, edit = find_dialog_and_edit()
            if dlg and edit:
                print(f"DEBUG: Found upload dialog: {dlg.Name}")
                set_path_and_accept(dlg, edit, archive_path)
                messagebox.showinfo("AutoZip", f"Archive created and uploaded successfully!\n\n{archive_path}")
                self.root.destroy()  # Close the dialog after successful upload
            else:
                print("DEBUG: No upload dialog found")
                # Try to copy the path to clipboard as fallback
                try:
                    import pyperclip
                    pyperclip.copy(archive_path)
                    messagebox.showinfo("AutoZip", f"Archive created!\n\n{archive_path}\n\nPath copied to clipboard for easy pasting.")
                except (ImportError, Exception):
                    # Fallback: use Windows clipboard via subprocess
                    try:
                        import subprocess
                        subprocess.run(['clip'], input=archive_path, text=True, check=True)
                        messagebox.showinfo("AutoZip", f"Archive created!\n\n{archive_path}\n\nPath copied to clipboard for easy pasting.")
                    except Exception:
                        messagebox.showinfo("AutoZip", f"Archive created!\n\n{archive_path}\n\nNo upload dialog detected - you can manually select this file.")
        except Exception as e:
            print("DEBUG: Error filling upload dialog:", e)
            messagebox.showinfo("AutoZip", f"Archive created!\n\n{archive_path}\n\nError filling upload dialog - you can manually select this file.")

    def cancel(self):
        self.result = None
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return self.result

# ---------- Hotkey Handler ----------
def handle_hotkey():
    print("DEBUG: Hotkey pressed - showing direct compression dialog")
    try:
        dialog = DirectCompressionDialog()
        result = dialog.run()
        
        if result:
            print("DEBUG: Dialog completed successfully")
        else:
            print("DEBUG: Dialog cancelled")
    except Exception as e:
        print("DEBUG: Error in hotkey handler:", e)
        # Use a simple print instead of messagebox to avoid threading issues
        print(f"ERROR: {e}")

def main():
    print("AutoZip Direct Uploader running.")
    print("Usage: Press Ctrl + Alt + Z to open compression dialog directly")
    keyboard.add_hotkey("ctrl+alt+z", handle_hotkey)
    try:
        while True: 
            time.sleep(1)
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()

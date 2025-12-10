import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import threading
import os
import re
import queue
from pm3_wrapper import PM3Wrapper
from storage import StorageManager

class ProxmarkGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Proxmark3 Pro Tool")
        self.root.geometry("800x600")
        
        self.pm3 = PM3Wrapper()
        self.storage = StorageManager()
        self.log_queue = queue.Queue()
        self.log_flush_pending = False
        
        # Styles
        self.style = ttk.Style()
        self.style.configure('TButton', padding=5)
        self.style.configure('TLabel', padding=5)
        
        # Variables
        self.selected_port = tk.StringVar()
        self.uid_var = tk.StringVar()
        self.write_mode = tk.StringVar(value="gen2") # gen1a or gen2
        self.card_memory = tk.StringVar(value="1k")
        
        self.create_widgets()
        self.refresh_ports()
        self.refresh_library()

    def create_widgets(self):
        # --- Top Bar: Connection ---
        port_frame = ttk.LabelFrame(self.root, text="Connection", padding=10)
        port_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(port_frame, text="Port:").pack(side="left")
        self.port_combo = ttk.Combobox(port_frame, textvariable=self.selected_port, width=30)
        self.port_combo.pack(side="left", padx=5)
        
        ttk.Button(port_frame, text="Refresh", command=self.refresh_ports).pack(side="left")

        # --- Tabs ---
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Tab 1: Quick Tools
        self.tab_quick = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_quick, text="Quick Tools (UID)")
        self.setup_quick_tab()
        
        # Tab 2: Library & Dumps
        self.tab_library = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_library, text="Library & Dumps")
        self.setup_library_tab()

        # --- Log Section ---
        log_frame = ttk.LabelFrame(self.root, text="Output Log", padding=10)
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.log_text = tk.Text(log_frame, height=10, width=50)
        self.log_text.pack(fill="both", expand=True, side="left")
        
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        scrollbar.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=scrollbar.set)

    def setup_quick_tab(self):
        # Read
        read_frame = ttk.LabelFrame(self.tab_quick, text="Read Tag", padding=10)
        read_frame.pack(fill="x", padx=10, pady=5)
        ttk.Button(read_frame, text="Scan & Read UID", command=self.scan_tag).pack(side="left", padx=5)
        ttk.Button(read_frame, text="Check UID Rewrite", command=self.check_uid_rewrite).pack(side="left", padx=5)
        
        # Write
        write_frame = ttk.LabelFrame(self.tab_quick, text="Write Gen 2 (CUID)", padding=10)
        write_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(write_frame, text="UID (Hex):").pack(side="left")
        ttk.Entry(write_frame, textvariable=self.uid_var, width=20).pack(side="left", padx=5)
        ttk.Button(write_frame, text="Write UID", command=self.write_uid).pack(side="left", padx=5)
        ttk.Button(write_frame, text="Copy Read UID", command=self.copy_read_uid).pack(side="left", padx=5)

    def setup_library_tab(self):
        # Left: Actions
        action_frame = ttk.Frame(self.tab_library, padding=10)
        action_frame.pack(side="left", fill="y")
        
        ttk.Button(action_frame, text="Read & Save Dump", command=self.read_and_save_dump).pack(fill="x", pady=5)
        
        ttk.Separator(action_frame, orient="horizontal").pack(fill="x", pady=10)
        
        ttk.Label(action_frame, text="Write Mode:").pack(anchor="w")
        ttk.Radiobutton(action_frame, text="Gen 2 (CUID)", variable=self.write_mode, value="gen2").pack(anchor="w")
        ttk.Radiobutton(action_frame, text="Gen 1a (Magic)", variable=self.write_mode, value="gen1a").pack(anchor="w")
        
        ttk.Label(action_frame, text="Card Memory:").pack(anchor="w", pady=(10, 0))
        memory_values = ("mini", "1k", "2k", "4k")
        ttk.Combobox(action_frame, textvariable=self.card_memory, values=memory_values, state="readonly").pack(fill="x", pady=5)
        
        ttk.Button(action_frame, text="Write Selected to Card", command=self.write_dump).pack(fill="x", pady=10)
        ttk.Button(action_frame, text="Verify Selected", command=self.verify_dump).pack(fill="x", pady=5)
        ttk.Button(action_frame, text="Compare Selected (2)", command=self.compare_dumps).pack(fill="x", pady=5)
        ttk.Button(action_frame, text="Delete Selected", command=self.delete_dump).pack(fill="x", pady=5)

        # Right: Treeview
        list_frame = ttk.LabelFrame(self.tab_library, text="Saved Cards", padding=10)
        list_frame.pack(side="right", fill="both", expand=True)
        
        columns = ("timestamp", "label", "uid")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", selectmode="extended")
        self.tree.heading("timestamp", text="Date")
        self.tree.heading("label", text="Label")
        self.tree.heading("uid", text="UID")
        
        self.tree.column("timestamp", width=120)
        self.tree.column("label", width=150)
        self.tree.column("uid", width=100)
        
        self.tree.pack(fill="both", expand=True, side="left")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.config(yscrollcommand=scrollbar.set)

    def log(self, message):
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")

    def log_safe(self, message):
        self.log_queue.put(message)
        if not self.log_flush_pending:
            self.log_flush_pending = True
            self.root.after(0, self._flush_log_queue)

    def _flush_log_queue(self):
        batch = []
        try:
            while True:
                batch.append(self.log_queue.get_nowait())
        except queue.Empty:
            pass

        for msg in batch:
            self.log(msg)

        if not self.log_queue.empty():
            self.root.after(30, self._flush_log_queue)
        else:
            self.log_flush_pending = False

    def refresh_ports(self):
        ports = self.pm3.get_available_ports()
        self.port_combo['values'] = ports
        if ports:
            self.port_combo.current(0)

    def refresh_library(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        dumps = self.storage.list_dumps()
        for d in dumps:
            self.tree.insert("", "end", values=(d.get('timestamp'), d.get('label'), d.get('uid')), tags=(d['meta_path'],))

    def run_async(self, func):
        threading.Thread(target=func, daemon=True).start()

    def _dispatch_to_ui(self, func, *args, **kwargs):
        self.root.after(0, lambda: func(*args, **kwargs))

    def _strip_ansi(self, text):
        return re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', text)

    def _summarize_magic_output(self, output):
        if not output:
            return "No response from proxmark3. Ensure the device is connected."

        lines = [self._strip_ansi(line).strip() for line in output.splitlines()]
        lines = [line for line in lines if line]
        capabilities = []
        generic_hits = []
        for line in lines:
            if "Magic capabilities" in line:
                parts = line.split("Magic capabilities...")
                capabilities.append(parts[-1].strip(" ."))
            if "Chinese magic backdoor" in line or "CUID" in line or "Magic tag" in line:
                generic_hits.append(line)

        errors = [line for line in lines if line.lower().startswith("error")]
        hints = [line for line in lines if "hint" in line.lower() and "magic" in line.lower()]

        rewritable = [cap for cap in capabilities if any(tag in cap for tag in ("Gen 1", "Gen 2", "CUID", "Super card"))]

        summary = ""
        if rewritable:
            summary = "✓ Card reports UID-changeable capabilities:\n- " + "\n- ".join(rewritable)
        elif capabilities:
            summary = "Card exposes magic features:\n- " + "\n- ".join(capabilities)
        elif generic_hits:
            summary = "✓ Card supports UID rewrite:\n- " + "\n- ".join(generic_hits)
        else:
            summary = "✗ Magic capabilities not detected. Card is likely UID-locked."

        if errors:
            summary += "\n\nErrors:\n" + "\n".join(errors[:3])
        if hints:
            summary += "\n\n" + "\n".join(hints[:2])
        return summary

    def _show_magic_result(self, raw_output, summary):
        self.log(raw_output)
        messagebox.showinfo("UID Rewrite Check", summary)

    # --- Actions ---

    def scan_tag(self):
        port = self.selected_port.get()
        if not port: return
        self.log("Scanning...")
        def task():
            output = self.pm3.scan_tag(port)
            self.log_safe(output)
            uid = self.pm3.extract_uid(output)
            if uid:
                self.log_safe(f"FOUND UID: {uid}")
                self.last_read_uid = uid
        self.run_async(task)

    def write_uid(self):
        port = self.selected_port.get()
        uid = self.uid_var.get().strip()
        if not port or not uid: return
        self.log(f"Writing UID {uid}...")
        def task():
            output = self.pm3.write_gen2_uid(port, uid)
            self.log_safe(output)
        self.run_async(task)

    def copy_read_uid(self):
        if hasattr(self, 'last_read_uid') and self.last_read_uid:
            self.uid_var.set(self.last_read_uid)

    def check_uid_rewrite(self):
        port = self.selected_port.get()
        if not port:
            messagebox.showwarning("Warning", "Please select a port first.")
            return

        self.log("Checking UID rewrite capability (hf 14a info)...")

        def task():
            output = self.pm3.check_magic_capability(port)
            summary = self._summarize_magic_output(output)
            self._dispatch_to_ui(self._show_magic_result, output, summary)

        self.run_async(task)

    def read_and_save_dump(self):
        port = self.selected_port.get()
        if not port: return
        
        label = simpledialog.askstring("Input", "Enter a label for this card (e.g., 'Office Key'):")
        if not label: return

        self.log("Dumping card...")
        def task():
            # 1. Scan to get UID
            scan_out = self.pm3.scan_tag(port)
            uid = self.pm3.extract_uid(scan_out)
            if not uid:
                self.log_safe("Could not read UID. Aborting dump.")
                return
            
            # 2. Dump
            bin_file, dump_out = self.pm3.dump_tag(port)
            self.log_safe(dump_out)
            
            if bin_file and os.path.exists(bin_file):
                # 3. Save to storage
                base_name, ext = os.path.splitext(bin_file)
                json_file = f"{base_name}.json"

                key_file = None
                if ext.lower() == '.bin':
                    candidates = []
                    replaced = bin_file.replace('-dump.bin', '-key.bin')
                    if replaced != bin_file:
                        candidates.append(replaced)
                    candidates.append(f"{base_name}-key.bin")
                    for candidate in candidates:
                        if os.path.exists(candidate):
                            key_file = candidate
                            break
                try:
                    self.storage.save_dump(bin_file, json_file, uid, label, key_file)
                except Exception as exc:
                    self.log_safe(f"Failed to save dump: {exc}")
                else:
                    self.root.after(0, self.refresh_library)
                    self.log_safe(f"Saved dump '{label}' successfully.")
            else:
                self.log_safe("Dump failed or file not found.")
        
        self.run_async(task)

    def _validate_dump_for_mode(self, data, mode, card_memory):
        allowed_memory = {"mini", "1k", "2k", "4k"}
        normalized_memory = (card_memory or "1k").lower()
        if normalized_memory not in allowed_memory:
            normalized_memory = "1k"

        errors = []
        warnings = []
        bin_path = data.get('bin_full_path')
        eml_path = data.get('eml_full_path')
        key_path = data.get('key_full_path')
        target_path = None
        file_size = None

        if mode == 'gen2':
            target_path = bin_path
            if not target_path:
                errors.append("This dump does not include a .bin file. Re-dump the card with 'Read & Save Dump'.")
        elif mode == 'gen1a':
            target_path = eml_path
            if not target_path:
                errors.append("This dump does not include an .eml file. Use Gen 2 mode or dump with 'hf mf csave'.")
        else:
            errors.append(f"Unknown write mode '{mode}'.")
            return errors, warnings, None, key_path, normalized_memory

        if not target_path:
            return errors, warnings, None, key_path, normalized_memory

        if not os.path.exists(target_path):
            errors.append(f"Dump file not found: {target_path}")
            return errors, warnings, target_path, key_path, normalized_memory

        try:
            with open(target_path, 'rb'):
                pass
        except OSError as exc:
            errors.append(f"Cannot read dump file: {exc}")

        ext = os.path.splitext(target_path)[1].lower()

        if mode == 'gen2':
            if ext != '.bin':
                errors.append("Gen 2 restore requires a .bin dump (created via 'hf mf dump').")
            if key_path:
                if os.path.exists(key_path):
                    try:
                        with open(key_path, 'rb'):
                            pass
                    except OSError as exc:
                        errors.append(f"Cannot read key file: {exc}")
                else:
                    errors.append(f"Stored key file not found: {key_path}")
            else:
                warnings.append("No key file stored; restore will fall back to default keys.")
        elif mode == 'gen1a':
            if ext != '.eml':
                errors.append("Gen 1a (magic) cards require an .eml dump (created via 'hf mf csave').")
            if normalized_memory != '1k':
                warnings.append("hf mf cload targets 1K magic cards. Selected memory differs.")

        size_probe = target_path
        if mode == 'gen1a' and bin_path and os.path.exists(bin_path):
            size_probe = bin_path

        if size_probe and os.path.splitext(size_probe)[1].lower() == '.bin':
            try:
                file_size = os.path.getsize(size_probe)
            except OSError:
                file_size = None

        expected_bytes = {'mini': 320, '1k': 1024, '2k': 2048, '4k': 4096}
        tolerance = 32
        if file_size is not None:
            expected = expected_bytes.get(normalized_memory)
            if expected:
                if file_size > expected + tolerance:
                    warnings.append(f"Dump ({file_size} bytes) is larger than selected memory ({normalized_memory}).")
                elif file_size < expected - tolerance:
                    warnings.append(f"Dump ({file_size} bytes) is smaller than selected memory ({normalized_memory}).")

        return errors, warnings, target_path, key_path, normalized_memory

    def write_dump(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Warning", "Please select a dump from the library.")
            return
        
        item = self.tree.item(selected[0])
        meta_path = item['tags'][0] # We stored meta_path in tags
        
        try:
            data = self.storage.load_metadata(meta_path)
        except Exception as exc:
            messagebox.showerror("Error", f"Could not load dump metadata:\n{exc}")
            return
        
        port = self.selected_port.get()
        mode = self.write_mode.get()
        card_memory = self.card_memory.get()
        
        errors, warnings, dump_path, key_path, normalized_memory = self._validate_dump_for_mode(
            data, mode, card_memory
        )

        if errors:
            messagebox.showerror("Cannot write dump", "\n".join(errors))
            return

        if warnings:
            warn_text = "Warnings:\n" + "\n".join(warnings) + "\n\nProceed with writing?"
            if not messagebox.askyesno("Warnings", warn_text):
                return
        
        if not port: return
        
        if not messagebox.askyesno("Confirm", f"Write '{data['label']}' to card using {mode} mode? This will overwrite the card."):
            return

        self.log(f"Restoring dump to card ({mode}, {normalized_memory})...")
        def task():
            output = self.pm3.restore_tag(port, dump_path, mode, normalized_memory, key_path)
            self.log_safe(output)
            self.log_safe("Restore complete.")
        
        self.run_async(task)

    def delete_dump(self):
        selected = self.tree.selection()
        if not selected: return
        
        item = self.tree.item(selected[0])
        meta_path = item['tags'][0]
        
        if messagebox.askyesno("Confirm", "Delete this dump?"):
            self.storage.delete_dump(meta_path)
            self.refresh_library()

    def compare_dumps(self):
        selected = self.tree.selection()
        if len(selected) != 2:
            messagebox.showwarning("Warning", "Please select exactly two dumps to compare.")
            return

        meta_paths = [self.tree.item(item)['tags'][0] for item in selected]

        try:
            result = self.storage.compare_dumps(meta_paths[0], meta_paths[1])
        except FileNotFoundError as exc:
            messagebox.showerror("Error", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("Error", f"Failed to compare dumps: {exc}")
            return

        label_a = result.get('label_a') or "Card A"
        label_b = result.get('label_b') or "Card B"
        uid_a = result.get('uid_a') or "Unknown UID"
        uid_b = result.get('uid_b') or "Unknown UID"

        similarity_msg = (
            f"{label_a} (UID: {uid_a}, {result['len_a']} bytes)\n"
            f"{label_b} (UID: {uid_b}, {result['len_b']} bytes)\n"
            f"Similarity: {result['similarity']:.2f}%"
        )

        messagebox.showinfo("Comparison Result", similarity_msg)
        self.log(f"Comparison result:\n{similarity_msg}")

    def verify_dump(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Warning", "Please select a dump from the library.")
            return

        item = self.tree.item(selected[0])
        meta_path = item['tags'][0]

        try:
            data = self.storage.load_metadata(meta_path)
        except Exception as exc:
            messagebox.showerror("Error", f"Could not load dump metadata:\n{exc}")
            return

        mode = self.write_mode.get()
        errors, warnings, _, _, normalized_memory = self._validate_dump_for_mode(
            data, mode, self.card_memory.get()
        )

        if errors:
            msg = "\n".join(errors)
            messagebox.showerror("Verification failed", msg)
            self.log(f"Verification failed:\n{msg}")
            return

        mode_label = (mode or "unknown").upper()
        info = f"Dump is ready for writing in {mode_label} mode (memory: {normalized_memory})."
        if warnings:
            info += "\n\nWarnings:\n" + "\n".join(warnings)

        messagebox.showinfo("Verification", info)
        self.log(f"Verification result:\n{info}")

if __name__ == "__main__":
    root = tk.Tk()
    app = ProxmarkGUI(root)
    root.mainloop()

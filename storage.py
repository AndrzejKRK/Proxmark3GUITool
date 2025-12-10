import os
import json
import shutil
from datetime import datetime

class StorageManager:
    def __init__(self, base_dir=None):
        if base_dir is None:
            # Default to the dumps directory that sits next to this module,
            # so launching the GUI from any working directory still works.
            base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dumps")
        self.base_dir = os.path.abspath(base_dir)
        if not os.path.exists(self.base_dir):
            os.makedirs(self.base_dir)

    def save_dump(self, source_bin_path, source_json_path, uid, label, source_key_path=None):
        """Moves generated dump files to storage and creates a metadata entry."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_label = "".join([c for c in label if c.isalnum() or c in (' ', '-', '_')]).strip().replace(' ', '_')
        filename_base = f"{timestamp}_{safe_label}"
        
        # Determine extension (.bin or .eml)
        _, ext = os.path.splitext(source_bin_path)
        dest_original = os.path.join(self.base_dir, f"{filename_base}{ext}")
        dest_bin = dest_original
        eml_file = None
        
        # JSON might not exist (e.g. for csave)
        dest_json = os.path.join(self.base_dir, f"{filename_base}.json")
        meta_json = os.path.join(self.base_dir, f"{filename_base}.meta")  # Our metadata
        dest_key = None

        # Move/Copy files
        if os.path.exists(source_bin_path):
            shutil.move(source_bin_path, dest_original)
        
        if ext.lower() == '.eml':
            eml_file = os.path.basename(dest_original)
            dest_bin = os.path.join(self.base_dir, f"{filename_base}.bin")
            self._convert_eml_to_bin(dest_original, dest_bin)
        else:
            dest_bin = dest_original

        if source_json_path and os.path.exists(source_json_path):
            shutil.move(source_json_path, dest_json)
        else:
            # Create dummy json if missing, just to keep structure consistent
            with open(dest_json, 'w') as f:
                json.dump({"Created": "By Proxmark Tool (csave)", "UID": uid}, f)

        if source_key_path and os.path.exists(source_key_path):
            key_ext = os.path.splitext(source_key_path)[1] or ".bin"
            dest_key = os.path.join(self.base_dir, f"{filename_base}-key{key_ext}")
            shutil.move(source_key_path, dest_key)

        # Create metadata
        metadata = {
            "uid": uid,
            "label": label,
            "timestamp": datetime.now().isoformat(),
            "bin_file": os.path.basename(dest_bin),
            "json_file": os.path.basename(dest_json),
            "key_file": os.path.basename(dest_key) if dest_key else None,
            "eml_file": eml_file
        }

        with open(meta_json, 'w') as f:
            json.dump(metadata, f, indent=4)

        return metadata

    def load_metadata(self, meta_path):
        with open(meta_path, 'r') as f:
            data = json.load(f)
        data['meta_path'] = meta_path
        bin_file = data.get('bin_file')
        json_file = data.get('json_file')
        data['bin_full_path'] = self._resolve_path(bin_file) if bin_file else None
        data['json_full_path'] = self._resolve_path(json_file) if json_file else None
        key_file = data.get('key_file')
        data['key_full_path'] = self._resolve_path(key_file) if key_file else None
        eml_file = data.get('eml_file')
        data['eml_full_path'] = self._resolve_path(eml_file) if eml_file else None
        if not eml_file and bin_file and bin_file.lower().endswith('.eml'):
            data['eml_full_path'] = data['bin_full_path']
        return data

    def _resolve_path(self, filename):
        if os.path.isabs(filename):
            return filename
        return os.path.join(self.base_dir, filename)

    def _read_dump_bytes(self, file_path):
        if not os.path.exists(file_path):
            return None

        _, ext = os.path.splitext(file_path)
        with open(file_path, 'rb') as f:
            raw = f.read()

        if ext.lower() == '.eml':
            try:
                text = raw.decode('ascii', errors='ignore')
                hex_data = ''.join(text.split())
                return bytes.fromhex(hex_data)
            except ValueError:
                # Fall back to raw contents if the file is malformed.
                return raw
        return raw

    def compare_dumps(self, meta_path_a, meta_path_b):
        """Returns a similarity report between two stored dumps."""
        meta_a = self.load_metadata(meta_path_a)
        meta_b = self.load_metadata(meta_path_b)

        dump_a = self._read_dump_bytes(meta_a['bin_full_path'])
        dump_b = self._read_dump_bytes(meta_b['bin_full_path'])

        if dump_a is None:
            raise FileNotFoundError(f"Dump file '{meta_a['bin_full_path']}' not found.")
        if dump_b is None:
            raise FileNotFoundError(f"Dump file '{meta_b['bin_full_path']}' not found.")

        result = self._calculate_similarity(dump_a, dump_b)
        return {
            "similarity": round(result, 2),
            "len_a": len(dump_a),
            "len_b": len(dump_b),
            "uid_a": meta_a.get('uid'),
            "uid_b": meta_b.get('uid'),
            "label_a": meta_a.get('label'),
            "label_b": meta_b.get('label'),
            "bin_a": meta_a['bin_full_path'],
            "bin_b": meta_b['bin_full_path']
        }

    def _calculate_similarity(self, dump_a, dump_b):
        max_len = max(len(dump_a), len(dump_b))
        if max_len == 0:
            return 100.0

        matches = sum(1 for i in range(min(len(dump_a), len(dump_b))) if dump_a[i] == dump_b[i])
        # Bytes that only exist in the longer dump are treated as mismatches.
        return (matches / max_len) * 100

    def list_dumps(self):
        """Returns a list of all saved dumps (metadata)."""
        dumps = []
        for filename in os.listdir(self.base_dir):
            if filename.endswith(".meta"):
                try:
                    data = self.load_metadata(os.path.join(self.base_dir, filename))
                    dumps.append(data)
                except Exception:
                    continue
        # Sort by timestamp desc
        dumps.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        return dumps

    def delete_dump(self, meta_path):
        """Deletes a dump and its associated files."""
        try:
            data = self.load_metadata(meta_path)

            bin_path = data.get('bin_full_path')
            json_path = data.get('json_full_path')
            key_path = data.get('key_full_path')
            eml_path = data.get('eml_full_path')

            if bin_path and os.path.exists(bin_path):
                os.remove(bin_path)
            if json_path and os.path.exists(json_path):
                os.remove(json_path)
            if key_path and os.path.exists(key_path):
                os.remove(key_path)
            if eml_path and os.path.exists(eml_path):
                os.remove(eml_path)
            if os.path.exists(meta_path):
                os.remove(meta_path)
            return True
        except Exception as e:
            print(f"Error deleting: {e}")
            return False

    def _convert_eml_to_bin(self, eml_path, bin_path):
        data = self._read_dump_bytes(eml_path)
        if data is None:
            raise FileNotFoundError(f"Cannot convert missing file {eml_path}")
        with open(bin_path, 'wb') as f:
            f.write(data)

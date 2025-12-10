import subprocess
import glob
import re
import sys
import os
import shlex

class PM3Wrapper:
    def __init__(self, pm3_path="proxmark3"):
        self.pm3_path = pm3_path

    def get_available_ports(self):
        """Finds available serial ports on macOS."""
        if sys.platform.startswith('darwin'):
            ports = glob.glob('/dev/tty.usbmodem*')
        elif sys.platform.startswith('linux'):
            ports = glob.glob('/dev/ttyACM*')
        else:
            ports = []
        return ports

    def run_command(self, port, command, timeout=10):
        """Runs a proxmark3 command on a specific port."""
        if not port:
            return "Error: No port selected."
        
        # Debug logging
        debug_info = f"DEBUG: Executing '{command}'\n"
        debug_info += f"DEBUG: CWD: {os.getcwd()}\n"
        
        if 'dump' in command or 'chk' in command:
            keys_path = os.path.join(os.getcwd(), 'dumpkeys.bin')
            if os.path.exists(keys_path):
                debug_info += f"DEBUG: dumpkeys.bin found at {keys_path}\n"
                debug_info += f"DEBUG: Size: {os.path.getsize(keys_path)} bytes\n"
                debug_info += f"DEBUG: Permissions: {oct(os.stat(keys_path).st_mode)[-3:]}\n"
            else:
                debug_info += f"DEBUG: dumpkeys.bin NOT FOUND at {keys_path}\n"

        # Construct the command
        full_cmd = [self.pm3_path, port, '-c', command]

        try:
            result = subprocess.run(
                full_cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return debug_info + "\n" + result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            return debug_info + "\nError: Command timed out."
        except FileNotFoundError:
            return "Error: proxmark3 executable not found. Please ensure it is in your PATH."
        except Exception as e:
            return f"Error: {str(e)}"

    def scan_tag(self, port):
        """Scans for a 13.56MHz tag."""
        output = self.run_command(port, 'hf search')
        return output

    def extract_uid(self, output):
        """Extracts UID from the output of hf search or hf 14a info."""
        # Look for "UID : XX XX XX XX"
        match = re.search(r'UID\s*:\s*([0-9A-Fa-f ]+)', output)
        if match:
            uid_str = match.group(1).strip()
            # Remove spaces
            return uid_str.replace(' ', '')
        return None

    def write_gen2_uid(self, port, uid):
        """Writes a UID to a Gen 2 (CUID) card using hf mf csetuid."""
        # Validate UID length (4 bytes = 8 hex chars, 7 bytes = 14 hex chars)
        uid = uid.replace(' ', '')
        if len(uid) not in [8, 14]:
            return "Error: Invalid UID length. Must be 4 or 7 bytes (8 or 14 hex characters)."
        
        command = f'hf mf csetuid {uid}'
        return self.run_command(port, command)

    def dump_tag(self, port):
        """Dumps a Mifare Classic tag to a file."""
        # Try Gen 1a (Magic) dump first
        # hf mf csave
        output_csave = self.run_command(port, 'hf mf csave', timeout=20)
        
        match_csave = re.search(r'Saved to file:\s*([^\s]+)', output_csave)
        if match_csave:
            filename = match_csave.group(1)
            # csave saves as .eml (emulator dump). It's usually 4KB for 1k card.
            # We can treat it as the bin file.
            return filename, output_csave

        # If not magic, try standard dump
        # hf mf dump
        output_dump = self.run_command(port, 'hf mf dump', timeout=60)
        
        # Parse filename from output
        # "Dumped to file: hf-mf-B34FC0A1-dump.bin"
        match_dump = re.search(r'Dumped to file:\s*([^\s]+)', output_dump)
        if match_dump:
            return match_dump.group(1), output_dump
            
        return None, output_csave + "\n" + output_dump

    def restore_tag(self, port, filename, card_type, card_memory='1k', key_path=None):
        """Restores a dump to a card."""
        if not os.path.exists(filename):
            return f"Error: File {filename} not found."

        quoted_file = shlex.quote(filename)
        if card_type == 'gen1a':
            # Magic Chinese Card (Gen 1a)
            command = f'hf mf cload -f {quoted_file}'
        elif card_type == 'gen2':
            # CUID / Gen 2
            memory_flag = self._format_card_memory(card_memory)
            command = f'hf mf restore {memory_flag} -f {quoted_file}'
            if key_path and os.path.exists(key_path):
                command += f' -k {shlex.quote(key_path)}'
        else:
            return "Error: Unknown card type."

        return self.run_command(port, command)

    def _format_card_memory(self, selection):
        """Translate UI selection into proxmark hf mf restore argument."""
        mapping = {
            'mini': '0',
            '1k': '1',
            '2k': '2',
            '4k': '4'
        }
        if not selection:
            return '1'
        return mapping.get(selection.lower(), '1')

    def check_magic_capability(self, port):
        """Runs hf 14a info to detect magic/CUID capabilities."""
        return self.run_command(port, 'hf 14a info', timeout=20)

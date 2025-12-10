# Proxmark3 GUI Tool

A Tkinter front-end for Proxmark3 Easy to read, clone, and manage 13.56 MHz Mifare Classic cards. The app wraps common `hf` commands, keeps dumps organized, and lets you compare or verify them before writing.

## Requirements
- Python 3.10+ with Tkinter (macOS ships with it; on Debian/Ubuntu install `python3-tk`).
- Proxmark3 client (`proxmark3`) available in `PATH`.
- USB access to the Proxmark3 serial device (`/dev/tty.usbmodem*` on macOS, `/dev/ttyACM*` on Linux).

## Quick start
1. Connect the Proxmark3 to your computer.
2. (Optional) Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. Launch the GUI:
   ```bash
   python3 gui.py
   ```
4. Choose the detected port in the Connection bar and use the tabs to read/write cards.

## Features
- Auto-detect serial port on macOS/Linux.
- Scan and extract UID for 13.56 MHz tags.
- Write Gen 2 / CUID UIDs via `hf mf csetuid`.
- Dump cards and store metadata; key-aware restore (adds `-k` when a key file exists).
- Verify dumps before writing with size/mode hints.
- Compare two dumps with byte-level similarity.
- Check UID rewrite support via `hf 14a info` with a human-friendly summary.

## Storage layout
- All generated files live in `dumps/` next to the scripts.
- Each saved entry is named `YYYYMMDD_HHMMSS_label` and can include:
  - `.bin` (or `.eml` for magic cards)
  - `.json` (dump info; created if missing)
  - `.meta` (app metadata)
  - optional `-key.bin` when discovered
- The `dumps/` directory is gitignored so personal card data stays out of version control.

## Typical workflows
- **Read & save**: select a port → click **Read & Save Dump** → enter a label → the dump and metadata are stored and the library refreshes.
- **Write to card**: pick a saved dump → choose mode (Gen2 or Gen1a) and card memory → **Verify Selected** if desired → **Write Selected to Card** and confirm.
- **Quick UID write**: enter a UID in Quick Tools (Gen2/CUID) → **Write UID**. Use **Copy Read UID** after a scan to reuse a read UID.
- **Compare**: select exactly two rows in **Saved Cards** → **Compare Selected (2)** to see similarity.
- **UID rewrite check**: click **Check UID Rewrite** to summarize magic/CUID capabilities from `hf 14a info`.

## Troubleshooting
- **No ports found**: reconnect the Proxmark3; on Linux ensure you are in the `dialout` group and udev rules are present.
- **`proxmark3` not found**: install the client and ensure it is in `PATH` (`proxmark3 -h` should work).
- **Command timeout**: verify the tag is on the antenna and matches the expected card type; retry closer to the antenna.
- **Missing key file warning**: restore will fall back to default keys unless a key file (e.g., `dumpkeys.bin`) is available alongside the app.

## Project structure
- `gui.py` — Tkinter interface and user flows.
- `pm3_wrapper.py` — wrappers around proxmark3 CLI commands and parsing.
- `storage.py` — dump management, metadata, and comparison helpers.
- `dumps/` — generated card data (ignored by git).

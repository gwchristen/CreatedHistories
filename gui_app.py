import sqlite3
import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
import tkinter as tk
from functools import partial
import os
from datetime import datetime
import shutil

# --- Database & Folders ---
BASE_DIR = r'C:\Users\Pirate\Documents\CH Inventory'
DATABASE = os.path.join(BASE_DIR, 'inventory.db')
EXPORT_DIR = os.path.join(BASE_DIR, 'exports')
BACKUP_DIR = os.path.join(BASE_DIR, 'backups')

os.makedirs(BASE_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

# --- REAL LIMITS ---
MAX_TRANSFORMER = 96
MAX_METER = 5060
MAX_VT040_SERIALS = 540
MAX_VT090_SERIALS = 180


class OOSSerialDialog(ctk.CTkToplevel):
    def __init__(self, title, initial_text=""):
        super().__init__()
        self.title(title)
        self.geometry("400x350")
        self.resizable(False, False)
        self.grid_columnconfigure(0, weight=1)
        self._state = None
        self.result_text = None
        self.transient(self.master)
        self.protocol("WM_DELETE_WINDOW", self._cancel_event)

        ctk.CTkLabel(self, text="Enter Non-Sequential Serials (One per line):").grid(
            row=0, column=0, padx=20, pady=(20, 10), sticky="w"
        )
        self.entry = ctk.CTkTextbox(self, height=200, width=300)
        self.entry.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
        self.entry.insert("1.0", initial_text)

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="e")
        ctk.CTkButton(button_frame, text="OK", width=100, command=self._ok_event).grid(row=0, column=0, padx=(0, 10))
        ctk.CTkButton(button_frame, text="Cancel", width=100, command=self._cancel_event, fg_color="gray").grid(row=0, column=1)
        self.grab_set()

    def get_input(self):
        self.master.wait_window(self)
        return self.result_text if self._state == "ok" else None

    def _ok_event(self):
        self.result_text = self.entry.get("1.0", "end-1c").strip()
        self._state = "ok"
        self.destroy()

    def _cancel_event(self):
        self._state = "cancel"
        self.destroy()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("CH Inventory Record Logger")
        self.geometry("1500x800")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.list_trees = {}
        self.detail_entries = {}
        self.action_button_frames = {}
        self.export_buttons = {}
        self.tab_metadata = {}
        self.current_tab_context = {'opco': None, 'asset_type': None, 'record_id': None}
        self.mfg_codes = self._fetch_mfg_codes()
        self.new_record_buttons = {}
        self.search_vars = {}

        self.splitter_vars = {
            'start_serial': tk.StringVar(),
            'end_serial': tk.StringVar(),
            'num_chunks': tk.StringVar(value="6"),
        }
        self.device_mode = tk.StringVar(value="Standard")
        self.range_labels = []

        self._create_main_layout()
        self._ensure_db_schema()

    def _ensure_db_schema(self):
        db = self.get_db()
        if not db: return
        try:
            cursor = db.cursor()
            cursor.execute("PRAGMA table_info(InventoryBatches)")
            cols = [row[1] for row in cursor.fetchall()]

            if 'oos_serials' not in cols:
                cursor.execute("ALTER TABLE InventoryBatches ADD COLUMN oos_serials TEXT")

            cursor.execute("PRAGMA table_info(InventoryBatches)")
            col_types = {row[1]: row[2] for row in cursor.fetchall()}
            for col in ['cid', 'me_number']:
                if col in col_types and 'TEXT' not in col_types[col].upper():
                    temp_table = "InventoryBatches_temp"
                    cursor.execute(f"CREATE TABLE {temp_table} AS SELECT * FROM InventoryBatches")
                    cursor.execute("DROP TABLE InventoryBatches")
                    cursor.execute("""CREATE TABLE InventoryBatches (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        opco TEXT, asset_type TEXT, device_code TEXT, quantity TEXT,
                        po_number TEXT, receive_date TEXT, cid TEXT, serial_begin TEXT,
                        serial_end TEXT, mfg_code TEXT, status TEXT, po_date TEXT,
                        unit_cost TEXT, me_number TEXT, purchase_code TEXT, use_notes TEXT,
                        oos_serials TEXT
                    )""")
                    cursor.execute(f"""
                        INSERT INTO InventoryBatches 
                        SELECT id, opco, asset_type, device_code, quantity, po_number, receive_date,
                               CAST(cid AS TEXT), serial_begin, serial_end, mfg_code, status, po_date,
                               unit_cost, CAST(me_number AS TEXT), purchase_code, use_notes, oos_serials
                        FROM {temp_table}
                    """)
                    cursor.execute(f"DROP TABLE {temp_table}")

            db.commit()
        except sqlite3.Error as e:
            messagebox.showerror("DB Error", f"Schema fix failed:\n{e}")
        finally:
            db.close()

    def get_db(self):
        try:
            conn = sqlite3.connect(DATABASE)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error as e:
            messagebox.showerror("DB Error", f"Failed to connect:\n{e}")
            return None

    def _backup_database(self):
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            backup_path = os.path.join(BACKUP_DIR, f"inventory_backup_{timestamp}.db")
            shutil.copy2(DATABASE, backup_path)
        except Exception as e:
            print(f"Backup failed: {e}")

    def _fetch_mfg_codes(self):
        db = self.get_db()
        if not db: return ["-- Select --"]
        try:
            cursor = db.cursor()
            cursor.execute("SELECT DISTINCT mfg_code FROM Manufacturers ORDER BY mfg_code")
            codes = [row['mfg_code'] for row in cursor.fetchall() if row['mfg_code']]
            return ["-- Select --"] + codes
        except sqlite3.Error:
            return ["-- Select --"]
        finally:
            db.close()

    def _create_main_layout(self):
        self.tab_view = ctk.CTkTabview(self, anchor="w", command=self._on_tab_change)
        self.tab_view.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.tab_view.grid_columnconfigure(0, weight=1)

        tabs = [
            ("OH Meters", 'OH', 'Meter'),
            ("IM Meters", 'IM', 'Meter'),
            ("OH Transformers", 'OH', 'Transformer'),
            ("IM Transformers", 'IM', 'Transformer')
        ]
        for name, opco, asset in tabs:
            frame = self.tab_view.add(name)
            self.tab_metadata[name] = {'opco': opco, 'asset_type': asset}
            self._setup_tab_content(frame, opco, asset)

        splitter_frame = self.tab_view.add("Range Splitter")
        self._setup_range_splitter_tab(splitter_frame)
        self.tab_view.set("OH Meters")

    def _on_tab_change(self, name=None):
        if name == "Range Splitter": return
        meta = self.tab_metadata.get(name or self.tab_view.get())
        if meta:
            tree = self.list_trees[f"{meta['opco']}_{meta['asset_type']}"]
            sel = tree.selection()
            rid = tree.item(sel[0], 'values')[0] if sel else None
            self._load_details_pane(rid, meta['opco'], meta['asset_type'])

    def _setup_tab_content(self, tab_frame, opco, asset_type):
        tab_frame.grid_columnconfigure(0, weight=3, minsize=500)
        tab_frame.grid_columnconfigure(1, weight=5)
        tab_frame.grid_rowconfigure(0, weight=1)

        list_frame = ctk.CTkFrame(tab_frame, corner_radius=0)
        list_frame.grid(row=0, column=0, padx=(10, 5), pady=10, sticky="nsew")
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=0)
        list_frame.grid_rowconfigure(1, weight=1)

        search_frame = ctk.CTkFrame(list_frame, fg_color="transparent")
        search_frame.grid(row=0, column=0, padx=5, pady=(5, 5), sticky="ew")
        search_var = tk.StringVar()
        self.search_vars[f"{opco}_{asset_type}"] = search_var
        ctk.CTkEntry(search_frame, textvariable=search_var, placeholder_text="Search...").grid(row=0, column=0, sticky="ew")
        search_var.trace_add('write', partial(self._dynamic_search, opco, asset_type))

        tree_frame = ctk.CTkFrame(list_frame, fg_color="transparent")
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=0)
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        cols = ['Key', 'Dev Code', 'Qty', 'PO #', 'Recv Date', 'CID']
        tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        tree.grid(row=0, column=0, sticky="nsew")
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, width=100, anchor=tk.CENTER)
        tree.column('Key', width=0, stretch=tk.NO)
        scrollbar = ctk.CTkScrollbar(tree_frame, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=0, column=1, sticky='ns')
        tree.bind('<<TreeviewSelect>>', partial(self._on_list_select, opco, asset_type))
        self.list_trees[f"{opco}_{asset_type}"] = tree
        self._populate_list_view(tree, opco, asset_type)

        detail_frame = ctk.CTkFrame(tab_frame, corner_radius=0)
        detail_frame.grid(row=0, column=1, padx=(5, 10), pady=10, sticky="nsew")
        detail_frame.grid_columnconfigure(0, weight=1)
        detail_frame.grid_rowconfigure(0, weight=0)
        detail_frame.grid_rowconfigure(1, weight=1)

        btn_frame = ctk.CTkFrame(detail_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=0, padx=10, pady=(5, 8), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)

        new_btn = ctk.CTkButton(btn_frame, text="+ New Record", fg_color="green",
                                command=partial(self._new_record, opco, asset_type))
        new_btn.grid(row=0, column=1, padx=(10, 0))
        self.new_record_buttons[f"{opco}_{asset_type}"] = new_btn

        export_btn = ctk.CTkButton(btn_frame, text="Export to CSV", fg_color="purple",
                                   command=partial(self._export_to_csv, opco, asset_type))
        export_btn.grid(row=0, column=2, padx=(10, 0))
        self.export_buttons[f"{opco}_{asset_type}"] = export_btn

        action_frame = ctk.CTkFrame(btn_frame, fg_color="transparent")
        action_frame.grid(row=0, column=3, padx=(10, 0))
        self.action_button_frames[f"{opco}_{asset_type}"] = action_frame

        self._build_detail_form(detail_frame, opco, asset_type)
        self._new_record(opco, asset_type)

    def _export_to_csv(self, opco, asset_type):
        try:
            db = self.get_db()
            if not db: return

            cursor = db.cursor()
            cursor.execute("""
                SELECT opco, asset_type, device_code, quantity, po_number, receive_date, cid,
                       serial_begin, serial_end, mfg_code, status, po_date, unit_cost, me_number,
                       purchase_code, use_notes, oos_serials
                FROM InventoryBatches WHERE opco=? AND asset_type=?
                ORDER BY id DESC
            """, (opco, asset_type))
            rows = cursor.fetchall()
            db.close()

            if not rows:
                messagebox.showinfo("Export", "No records to export.")
                return

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            filename = f"CH_Inventory_{opco}_{asset_type}_{timestamp}.csv"
            filepath = os.path.join(EXPORT_DIR, filename)

            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                import csv
                writer = csv.writer(f)
                headers = [
                    "OpCo", "Asset Type", "Device Code", "Quantity", "PO #", "Recv Date",
                    "CID", "Serial Begin", "Serial End", "Mfg Code", "Status", "PO Date",
                    "Unit Cost", "M.E. #", "Purchase Code", "Use Notes", "OOS Serials"
                ]
                writer.writerow(headers)

                for row in rows:
                    row = dict(row)
                    recv_date = self._format_date_for_display(row['receive_date'])
                    po_date = self._format_date_for_display(row['po_date'])
                    unit_cost = self._format_currency(row['unit_cost'])
                    cid = self._clean_cid_me(row['cid'])
                    me_number = self._clean_cid_me(row['me_number'])
                    oos = row['oos_serials'].replace('\n', '; ') if row['oos_serials'] else ''

                    writer.writerow([
                        row['opco'], row['asset_type'], row['device_code'], row['quantity'],
                        row['po_number'], recv_date, cid, row['serial_begin'], row['serial_end'],
                        row['mfg_code'], row['status'], po_date, unit_cost, me_number,
                        row['purchase_code'], row['use_notes'], oos
                    ])

            messagebox.showinfo("Export Success", f"Exported to:\n{filepath}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Error:\n{e}")

    def _new_record(self, opco, asset_type):
        self.current_tab_context.update({'opco': opco, 'asset_type': asset_type, 'record_id': None})
        self._clear_detail_form(opco, asset_type)
        self._toggle_edit_mode('normal')

    def _clear_detail_form(self, opco, asset_type):
        key = f"{opco}_{asset_type}"
        entries = self.detail_entries.get(key, {})
        for k, (w, v) in entries.items():
            if k in ('oos_button', 'calc_end_button'): continue
            if v == 'TEXTBOX':
                w.delete("1.0", "end")
            elif v:
                v.set('')
        if 'opco' in entries:
            entries['opco'][1].set(opco)
        if 'asset_type' in entries:
            entries['asset_type'][1].set(asset_type)

    def _setup_range_splitter_tab(self, tab_frame):
        # [Same as before — unchanged]
        tab_frame.grid_columnconfigure(0, weight=1)
        tab_frame.grid_rowconfigure(1, weight=1)

        input_frame = ctk.CTkFrame(tab_frame)
        input_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        input_frame.grid_columnconfigure(1, weight=1)
        input_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(input_frame, text="Start Serial:").grid(row=0, column=0, padx=(10, 5), pady=10, sticky="w")
        ctk.CTkEntry(input_frame, textvariable=self.splitter_vars['start_serial'], placeholder_text="07021285").grid(row=0, column=1, padx=(0, 20), pady=10, sticky="ew")
        ctk.CTkLabel(input_frame, text="End Serial:").grid(row=0, column=2, padx=(10, 5), pady=10, sticky="w")
        ctk.CTkEntry(input_frame, textvariable=self.splitter_vars['end_serial'], placeholder_text="07021420").grid(row=0, column=3, padx=(0, 20), pady=10, sticky="ew")

        ctk.CTkLabel(input_frame, text="Split into:").grid(row=1, column=0, padx=(10, 5), pady=(0, 10), sticky="w")
        chunk_entry = ctk.CTkEntry(input_frame, textvariable=self.splitter_vars['num_chunks'], width=60)
        chunk_entry.grid(row=1, column=1, padx=(0, 20), pady=(0, 10), sticky="w")
        ctk.CTkLabel(input_frame, text="even chunks").grid(row=1, column=1, padx=(70, 0), pady=(0, 10), sticky="w")

        radio_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        radio_frame.grid(row=1, column=2, columnspan=2, padx=10, pady=(0, 10), sticky="w")

        ctk.CTkRadioButton(radio_frame, text="Standard Transformer", variable=self.device_mode, value="Standard",
                           command=self._calculate_range_splits).pack(side="left", padx=(0, 10))
        ctk.CTkRadioButton(radio_frame, text="Meter", variable=self.device_mode, value="Meter",
                           command=self._calculate_range_splits).pack(side="left", padx=(0, 10))
        ctk.CTkRadioButton(radio_frame, text="VT040 (3-Serial)", variable=self.device_mode, value="VT040",
                           command=self._calculate_range_splits).pack(side="left", padx=(0, 10))
        ctk.CTkRadioButton(radio_frame, text="VT090 (2-Serial)", variable=self.device_mode, value="VT090",
                           command=self._calculate_range_splits).pack(side="left")

        for var in self.splitter_vars.values():
            var.trace_add("write", lambda *args: self.after(100, self._calculate_range_splits))
        chunk_entry.bind("<Return>", lambda e: self._calculate_range_splits())

        output_frame = ctk.CTkFrame(tab_frame)
        output_frame.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        output_frame.grid_columnconfigure(0, weight=1)

        self.range_labels = []
        for i in range(6):
            row_frame = ctk.CTkFrame(output_frame)
            row_frame.grid(row=i, column=0, sticky="w", padx=25, pady=4)

            lbl_prefix = ctk.CTkLabel(row_frame, text=f"Range {i+1}:", font=("Consolas", 14), width=80, anchor="w")
            lbl_prefix.grid(row=0, column=0, padx=(0, 5))

            btn_first = ctk.CTkButton(row_frame, text="--", width=130, font=("Consolas", 14),
                                      fg_color="transparent", hover_color="#e0e0e0",
                                      command=lambda s=None: self._copy_to_clipboard(s))
            btn_first.grid(row=0, column=1, padx=(0, 5))

            btn_last = ctk.CTkButton(row_frame, text="--", width=130, font=("Consolas", 14),
                                     fg_color="transparent", hover_color="#e0e0e0",
                                     command=lambda s=None: self._copy_to_clipboard(s))
            btn_last.grid(row=0, column=2, padx=(0, 5))

            lbl_qty = ctk.CTkLabel(row_frame, text="(Qty: --)", font=("Consolas", 14), width=80)
            lbl_qty.grid(row=0, column=3, padx=(10, 0))

            self.range_labels.append((lbl_prefix, btn_first, btn_last, lbl_qty))

        self.after(200, self._calculate_range_splits)

    def _copy_to_clipboard(self, text):
        if text and text != "--":
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("Copied", f"Copied: {text}")

    def _calculate_range_splits(self):
        # [Same as before — unchanged]
        start_str = self.splitter_vars['start_serial'].get().strip()
        end_str = self.splitter_vars['end_serial'].get().strip()
        chunks_str = self.splitter_vars['num_chunks'].get().strip()
        mode = self.device_mode.get()

        for prefix, first, last, qty in self.range_labels:
            prefix.configure(text=f"Range {self.range_labels.index((prefix, first, last, qty))+1}:")
            first.configure(text="--", command=lambda: None)
            last.configure(text="--", command=lambda: None)
            qty.configure(text="(Qty: --)")

        if not all([start_str, end_str, chunks_str]):
            return

        try:
            start = int(start_str)
            end = int(end_str)
            num_chunks = int(chunks_str)
            if start > end or num_chunks < 1 or num_chunks > 6:
                raise ValueError()
        except:
            self.range_labels[0][0].configure(text="Error: Invalid input")
            return

        total_devices = end - start + 1

        if mode == "Standard":
            if total_devices > MAX_TRANSFORMER * 6:
                self.range_labels[0][0].configure(text=f"Error: Max {MAX_TRANSFORMER*6} devices")
                return
            qty_per = total_devices // num_chunks
            extra = total_devices % num_chunks
            current = start
            for i in range(num_chunks):
                size = qty_per + (1 if i < extra else 0)
                if size == 0: break
                chunk_end = current + size - 1
                s_disp = str(current).zfill(len(start_str))
                e_disp = str(chunk_end).zfill(len(end_str))
                self.range_labels[i][1].configure(text=s_disp, command=lambda s=s_disp: self._copy_to_clipboard(s))
                self.range_labels[i][2].configure(text=e_disp, command=lambda s=e_disp: self._copy_to_clipboard(s))
                self.range_labels[i][3].configure(text=f"(Qty: {size})")
                current = chunk_end + 1
            return

        if mode == "Meter":
            if total_devices > MAX_METER * 6:
                self.range_labels[0][0].configure(text=f"Error: Max {MAX_METER*6} meters")
                return
            qty_per = total_devices // num_chunks
            extra = total_devices % num_chunks
            current = start
            for i in range(num_chunks):
                size = qty_per + (1 if i < extra else 0)
                if size == 0: break
                chunk_end = current + size - 1
                s_disp = str(current).zfill(len(start_str))
                e_disp = str(chunk_end).zfill(len(end_str))
                self.range_labels[i][1].configure(text=s_disp, command=lambda s=s_disp: self._copy_to_clipboard(s))
                self.range_labels[i][2].configure(text=e_disp, command=lambda s=e_disp: self._copy_to_clipboard(s))
                self.range_labels[i][3].configure(text=f"(Qty: {size})")
                current = chunk_end + 1
            return

        serials_per_device = 3 if mode == "VT040" else 2
        prefixes = [1, 2, 3] if mode == "VT040" else [1, 3]
        total_serials = total_devices * serials_per_device
        max_serials = MAX_VT040_SERIALS if mode == "VT040" else MAX_VT090_SERIALS

        if total_serials > max_serials:
            self.range_labels[0][0].configure(text=f"Error: Max {max_serials} serials")
            return

        devices_per_chunk = total_devices // num_chunks
        extra_devices = total_devices % num_chunks
        current_device = 0
        chunk_idx = 0

        for chunk in range(num_chunks):
            devices_in_chunk = devices_per_chunk + (1 if chunk < extra_devices else 0)
            if devices_in_chunk == 0: break

            first_base = start + current_device
            last_base = first_base + devices_in_chunk - 1

            for prefix in prefixes:
                if chunk_idx >= 6: break
                first_serial = f"{prefix}{str(first_base).zfill(8)}"
                last_serial = f"{prefix}{str(last_base).zfill(8)}"
                self.range_labels[chunk_idx][1].configure(
                    text=first_serial,
                    command=lambda s=first_serial: self._copy_to_clipboard(s)
                )
                self.range_labels[chunk_idx][2].configure(
                    text=last_serial,
                    command=lambda s=last_serial: self._copy_to_clipboard(s)
                )
                self.range_labels[chunk_idx][3].configure(text=f"(Qty: {devices_in_chunk})")
                chunk_idx += 1

            current_device += devices_in_chunk

    def _dynamic_search(self, opco, asset_type, *args):
        term = self.search_vars[f"{opco}_{asset_type}"].get().strip()
        self._populate_list_view(self.list_trees[f"{opco}_{asset_type}"], opco, asset_type, search_term=term)

    def _populate_list_view(self, tree, opco, asset_type, id_to_select=None, search_term=""):
        for item in tree.get_children(): tree.delete(item)
        db = self.get_db()
        if not db:
            tree.insert('', 'end', values=('', 'DB Connection Failed', '', '', '', ''))
            return
        try:
            sql = "SELECT id, device_code, quantity, po_number, receive_date, cid FROM InventoryBatches WHERE opco=? AND asset_type=?"
            params = [opco, asset_type]
            if search_term:
                for t in [x for x in search_term.split() if x]:
                    sql += " AND (device_code LIKE ? OR po_number LIKE ? OR receive_date LIKE ? OR cid LIKE ?)"
                    params.extend([f"%{t}%"] * 4)
            sql += " ORDER BY id DESC"
            cursor = db.execute(sql, params)
            rows = cursor.fetchall()
            if not rows:
                tree.insert('', 'end', values=('', 'No records found', '', '', '', ''))
            else:
                for row in rows:
                    row = dict(row)
                    cid_val = row['cid']
                    if cid_val is not None:
                        cid_display = str(cid_val).strip()
                        if cid_display.endswith('.0'):
                            cid_display = cid_display[:-2]
                    else:
                        cid_display = ''
                    if cid_display in ['-', '']:
                        cid_display = ''

                    recv_date = row['receive_date']
                    if recv_date and len(recv_date) >= 10:
                        try:
                            recv_date = datetime.strptime(recv_date[:10], "%Y-%m-%d").strftime("%m-%d-%Y")
                        except:
                            recv_date = recv_date[:10]
                    else:
                        recv_date = recv_date or ''

                    values = [
                        row['id'],
                        row['device_code'] or '',
                        row['quantity'] or '',
                        row['po_number'] or '',
                        recv_date,
                        cid_display
                    ]
                    iid = tree.insert('', 'end', values=values)
                    if id_to_select and row['id'] == id_to_select:
                        tree.selection_set(iid)
                        tree.see(iid)
        except sqlite3.Error as e:
            messagebox.showerror("DB Error", f"Failed to load data:\n{e}")
        finally:
            db.close()

    def _on_list_select(self, opco, asset_type, event):
        tree = self.list_trees[f"{opco}_{asset_type}"]
        sel = tree.selection()
        if sel:
            rid = tree.item(sel[0], 'values')[0]
            self._load_details_pane(int(rid), opco, asset_type)

    def _format_date_for_display(self, date_str):
        if not date_str or len(date_str) < 10:
            return date_str
        try:
            return datetime.strptime(date_str[:10], "%Y-%m-%d").strftime("%m-%d-%Y")
        except:
            return date_str[:10]

    def _format_date_for_save(self, date_str):
        if not date_str:
            return ''
        try:
            return datetime.strptime(date_str.strip(), "%m-%d-%Y").strftime("%Y-%m-%d")
        except:
            return date_str

    def _format_currency(self, value):
        try:
            num = float(value)
            return f"${num:,.2f}"
        except:
            return value

    def _clean_cid_me(self, val):
        if val is None:
            return ''
        s = str(val).strip()
        if '.' in s and s.endswith('.0'):
            s = s[:-2]
        return s

    def _load_details_pane(self, record_id, opco, asset_type):
        self.current_tab_context.update({'opco': opco, 'asset_type': asset_type, 'record_id': record_id})
        entries = self.detail_entries[f"{opco}_{asset_type}"]
        data = {}
        if record_id:
            db = self.get_db()
            if db:
                row = db.execute("SELECT * FROM InventoryBatches WHERE id=?", (record_id,)).fetchone()
                data = dict(row) if row else {}
                db.close()

        for k, (w, v) in entries.items():
            if k in ('oos_button', 'calc_end_button'): continue
            val = data.get(k, '')

            if k in ('receive_date', 'po_date'):
                val = self._format_date_for_display(val)
            elif k == 'unit_cost':
                val = self._format_currency(val)
            elif k in ('cid', 'me_number'):
                val = self._clean_cid_me(val)

            if v == 'TEXTBOX':
                w.delete("1.0", "end")
                w.insert("1.0", str(val) if val is not None else "")
            elif v:
                v.set(str(val) if val is not None else "")

        self._toggle_edit_mode('disabled' if record_id else 'normal')

    def _toggle_edit_mode(self, state):
        ctx = self.current_tab_context
        key = f"{ctx['opco']}_{ctx['asset_type']}"
        entries = self.detail_entries.get(key, {})
        frame = self.action_button_frames.get(key)
        if not frame: return
        for w in frame.winfo_children(): w.destroy()

        for k, (w, v) in entries.items():
            if k in ('opco', 'asset_type'):
                w.configure(state='disabled')
            elif k in ('oos_button', 'calc_end_button'):
                w.configure(state='normal' if state == 'normal' else 'disabled')
            elif v == 'TEXTBOX':
                w.configure(state=state)
            elif isinstance(w, (ctk.CTkEntry, ctk.CTkOptionMenu)):
                w.configure(state=state)
            else:
                w.configure(state=state)

        if ctx['record_id'] and state == 'disabled':
            ctk.CTkButton(frame, text="Edit", command=partial(self._toggle_edit_mode, 'normal')).grid(row=0, column=0, padx=5)
            ctk.CTkButton(frame, text="Delete", fg_color="red", command=self._delete_record).grid(row=0, column=1, padx=5)
        elif state == 'normal':
            ctk.CTkButton(frame, text="Save", fg_color="blue", command=self._save_record).grid(row=0, column=0, padx=5)
            ctk.CTkButton(frame, text="Cancel", fg_color="gray", command=partial(self._cancel_edit, ctx['opco'], ctx['asset_type'])).grid(row=0, column=1, padx=5)

    def _cancel_edit(self, opco, asset_type):
        tree = self.list_trees[f"{opco}_{asset_type}"]
        sel = tree.selection()
        rid = tree.item(sel[0], 'values')[0] if sel else None
        self._load_details_pane(rid, opco, asset_type)

    def _build_detail_form(self, frame, opco, asset_type):
        # [Same as before — unchanged]
        form = ctk.CTkScrollableFrame(frame)
        form.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=10)
        inner.grid_columnconfigure(1, weight=1)

        def add(r, label, key, type='text', opts=None):
            ctk.CTkLabel(inner, text=label).grid(row=r, column=0, padx=5, pady=2, sticky="w")
            w = v = None
            if type == 'text':
                v = tk.StringVar()
                w = ctk.CTkEntry(inner, textvariable=v)
            elif type == 'dropdown':
                v = tk.StringVar(value=opts[0])
                w = ctk.CTkOptionMenu(inner, values=opts, variable=v)
            elif type == 'notes':
                w = ctk.CTkTextbox(inner, height=80)
                v = 'TEXTBOX'
            w.grid(row=r, column=1, padx=5, pady=2, sticky="ew")
            k = f"{opco}_{asset_type}"
            if k not in self.detail_entries: self.detail_entries[k] = {}
            self.detail_entries[k][key] = (w, v)
            return r + 1

        r = 0
        r = add(r, "OpCo:", 'opco')
        r = add(r, "Asset Type:", 'asset_type')
        r = add(r, "Status:", 'status')
        r = add(r, "Mfg Code:", 'mfg_code', 'dropdown', self.mfg_codes)
        r = add(r, "Device Code:", 'device_code')
        r = add(r, "Serial Begin:", 'serial_begin')
        ctk.CTkLabel(inner, text="Serial End:").grid(row=r, column=0, padx=5, pady=2, sticky="w")
        endf = ctk.CTkFrame(inner, fg_color="transparent")
        endf.grid(row=r, column=1, padx=5, pady=2, sticky="ew")
        endf.grid_columnconfigure(0, weight=1)
        ev = tk.StringVar()
        ew = ctk.CTkEntry(endf, textvariable=ev)
        ew.grid(row=0, column=0, sticky="ew")
        self.detail_entries[f"{opco}_{asset_type}"]['serial_end'] = (ew, ev)
        calc = ctk.CTkButton(endf, text="Calc End", width=90, command=self._calculate_serial_end, state="normal")
        calc.grid(row=0, column=1, padx=2)
        self.detail_entries[f"{opco}_{asset_type}"]['calc_end_button'] = (calc, None)
        if asset_type == 'Transformer':
            oos = ctk.CTkButton(endf, text="+", width=30, command=self._open_oos_dialog, state="normal")
            oos.grid(row=0, column=2, padx=2)
            self.detail_entries[f"{opco}_{asset_type}"]['oos_button'] = (oos, None)
        r += 1
        r = add(r, "Quantity:", 'quantity')
        r = add(r, "PO Date:", 'po_date')
        r = add(r, "PO #:", 'po_number')
        r = add(r, "Recv Date:", 'receive_date')
        r = add(r, "Unit Cost:", 'unit_cost')
        r = add(r, "CID:", 'cid')
        r = add(r, "M.E. #:", 'me_number')
        r = add(r, "Purchase Code:", 'purchase_code')
        if asset_type == 'Meter':
            r = add(r, "Est.:", 'est')
        r = add(r, "Use Notes:", 'use_notes', 'notes')
        if asset_type == 'Transformer':
            ctk.CTkLabel(inner, text="OOS Serials:").grid(row=r, column=0, padx=5, pady=2, sticky="w")
            oos_box = ctk.CTkTextbox(inner, height=60)
            oos_box.grid(row=r, column=1, padx=5, pady=2, sticky="ew")
            self.detail_entries[f"{opco}_{asset_type}"]['oos_serials'] = (oos_box, 'TEXTBOX')

    def _calculate_serial_end(self):
        ctx = self.current_tab_context
        key = f"{ctx['opco']}_{ctx['asset_type']}"
        entries = self.detail_entries.get(key)
        if not entries: return

        begin_v = entries['serial_begin'][1]
        qty_v = entries['quantity'][1]
        end_v = entries['serial_end'][1]

        begin = begin_v.get().strip()
        qty_str = qty_v.get().strip()

        if not begin or not qty_str:
            return
        try:
            qty = int(qty_str)
            if qty <= 0: return
            start_num = int(begin)
            end_num = start_num + qty - 1
            end_str = str(end_num).zfill(len(begin))
            end_v.set(end_str)
        except:
            pass

    def _open_oos_dialog(self):
        ctx = self.current_tab_context
        key = f"{ctx['opco']}_{ctx['asset_type']}"
        entries = self.detail_entries.get(key)
        if not entries: return

        oos_box = entries.get('oos_serials', [None])[0]
        current = oos_box.get("1.0", "end-1c") if oos_box else ""
        dialog = OOSSerialDialog("Out of Sequence Serials", current)
        result = dialog.get_input()
        if result is not None and oos_box:
            lines = [line.strip() for line in result.splitlines() if line.strip()]
            qty = len(lines)

            entries['quantity'][1].set(str(qty))
            entries['serial_begin'][1].set("None")
            entries['serial_end'][1].set("OOS")

            oos_box.delete("1.0", "end")
            oos_box.insert("1.0", "\n".join(lines))

    def _save_record(self):
        ctx = self.current_tab_context
        key = f"{ctx['opco']}_{ctx['asset_type']}"
        entries = self.detail_entries.get(key)
        if not entries: return

        data = {}
        for k, (w, v) in entries.items():
            if k in ('oos_button', 'calc_end_button'): continue
            if v == 'TEXTBOX':
                val = w.get("1.0", "end-1c").strip()
            elif v:
                val = v.get().strip()
            else:
                val = ''

            if k in ('receive_date', 'po_date'):
                val = self._format_date_for_save(val)
            elif k == 'unit_cost':
                try:
                    val = str(round(float(val.replace('$', '').replace(',', '')), 2))
                except:
                    val = ''
            elif k in ('cid', 'me_number'):
                val = w.get("1.0", "end-1c").strip() if v == 'TEXTBOX' else v.get().strip()
                if not val:
                    val = ''

            data[k] = val

        required = ['device_code', 'quantity', 'po_number', 'receive_date']
        missing = [f for f in required if not data.get(f)]
        if missing:
            messagebox.showerror("Error", f"Missing: {', '.join(missing)}")
            return
        try:
            int(data['quantity'])
        except:
            messagebox.showerror("Error", "Quantity must be a number")
            return

        db = self.get_db()
        if not db: return

        try:
            cursor = db.cursor()
            if ctx['record_id']:
                sql = """UPDATE InventoryBatches SET device_code=?, quantity=?, po_number=?, receive_date=?, cid=?, 
                         serial_begin=?, serial_end=?, mfg_code=?, status=?, po_date=?, unit_cost=?, me_number=?, 
                         purchase_code=?, use_notes=?, oos_serials=? WHERE id=?"""
                params = [data['device_code'], data['quantity'], data['po_number'], data['receive_date'], data['cid'],
                          data['serial_begin'], data['serial_end'], data['mfg_code'], data['status'], data['po_date'],
                          data['unit_cost'], data['me_number'], data['purchase_code'], data['use_notes'],
                          data.get('oos_serials', ''), ctx['record_id']]
            else:
                sql = """INSERT INTO InventoryBatches (opco, asset_type, device_code, quantity, po_number, receive_date, cid,
                         serial_begin, serial_end, mfg_code, status, po_date, unit_cost, me_number, purchase_code, use_notes, oos_serials)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
                params = [ctx['opco'], ctx['asset_type'], data['device_code'], data['quantity'], data['po_number'],
                          data['receive_date'], data['cid'], data['serial_begin'], data['serial_end'], data['mfg_code'],
                          data['status'], data['po_date'], data['unit_cost'], data['me_number'], data['purchase_code'],
                          data['use_notes'], data.get('oos_serials', '')]

            cursor.execute(sql, params)
            db.commit()
            new_id = ctx['record_id'] or cursor.lastrowid

            # AUTO-BACKUP ON SAVE
            self._backup_database()

            messagebox.showinfo("Success", "Record saved!\nBackup created.")
            self._populate_list_view(self.list_trees[key], ctx['opco'], ctx['asset_type'], id_to_select=new_id)
            self.current_tab_context['record_id'] = new_id
            self._toggle_edit_mode('disabled')
        except sqlite3.Error as e:
            messagebox.showerror("DB Error", f"Save failed:\n{e}")
        finally:
            db.close()

    def _delete_record(self):
        if not messagebox.askyesno("Delete", "Delete this record?"):
            return
        ctx = self.current_tab_context
        db = self.get_db()
        if not db: return
        try:
            db.execute("DELETE FROM InventoryBatches WHERE id=?", (ctx['record_id'],))
            db.commit()
            self._backup_database()
            messagebox.showinfo("Deleted", "Record deleted.\nBackup created.")
            self._new_record(ctx['opco'], ctx['asset_type'])
            self._populate_list_view(self.list_trees[f"{ctx['opco']}_{ctx['asset_type']}"], ctx['opco'], ctx['asset_type'])
        except sqlite3.Error as e:
            messagebox.showerror("Error", f"Delete failed:\n{e}")
        finally:
            db.close()


if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    app = App()
    app.mainloop()
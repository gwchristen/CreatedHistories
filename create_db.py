import sqlite3
import os

# --- IMPORTANT: SET THIS TO YOUR SHARED DRIVE ---
# Make sure all users have read/write permission to this folder
DB_FILE_PATH = r'C:\Users\Pirate\Documents\CH Inventory\inventory.db' 

# Ensure the directory exists
try:
    os.makedirs(os.path.dirname(DB_FILE_PATH), exist_ok=True)
    print(f"Directory {os.path.dirname(DB_FILE_PATH)} ensured.")
except OSError as e:
    print(f"Error: Could not create directory. {e}")
    print("Please create the directory manually and re-run.")
    exit()

conn = sqlite3.connect(DB_FILE_PATH)
cursor = conn.cursor()

print("Creating database at:", DB_FILE_PATH)

# --- 1. Create the Manufacturers table ---
# Uses a COMPOSITE (two-part) Primary Key
cursor.execute('''
CREATE TABLE IF NOT EXISTS Manufacturers (
    mfg_code TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    mfg_name TEXT,
    PRIMARY KEY (mfg_code, asset_type)
);
''')

# --- 2. Create the InventoryBatches table ---
cursor.execute('''
CREATE TABLE IF NOT EXISTS InventoryBatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_type TEXT NOT NULL,
    opco TEXT,
    status TEXT,
    mfg_code TEXT,
    device_code TEXT,
    serial_begin TEXT,
    serial_end TEXT,
    quantity INTEGER,
    po_date DATE,
    po_number TEXT,
    receive_date DATE,
    unit_cost REAL,
    cid TEXT,
    me_number TEXT,
    purchase_code TEXT,
    est TEXT,
    use_notes TEXT,
    FOREIGN KEY (mfg_code, asset_type) 
        REFERENCES Manufacturers (mfg_code, asset_type)
);
''')

print("Database and tables created successfully.")

# --- 3. Pre-populate Manufacturers ---
# You must specify the asset_type for each mfg
# Add ALL manufacturers from your files here
manufacturers = [
    # Meter Manufacturers (from OH-Meters.csv, I&M-Meters.csv)
    ('04', 'Meter', 'GE'),
    ('07', 'Meter', 'ABB'),
    ('14', 'Meter', 'Astra'),
    ('11', 'Meter', 'Arteche'),
    ('36', 'Meter', 'TSTM'),
    
    # Transformer Manufacturers (from OH-Transformers.csv, I&M-Transformers.csv)
    ('04', 'Transformer', 'GE'), 
    ('07', 'Transformer', 'ABB'),
    ('14', 'Transformer', 'Astra'),
    ('11', 'Transformer', 'Arteche'),
    ('36', 'Transformer', 'TSTM')
    # Add all other mfg code/asset type combos from your files
]

try:
    cursor.executemany("INSERT OR IGNORE INTO Manufacturers (mfg_code, asset_type, mfg_name) VALUES (?, ?, ?)", manufacturers)
    print(f"Inserted/Ignored {len(manufacturers)} manufacturer records.")
except sqlite3.IntegrityError:
    print("Manufacturers already populated.")

conn.commit()
conn.close()

print("Database creation complete.")
import pandas as pd
import sqlite3

# --- IMPORTANT: SET THIS TO YOUR SHARED DRIVE ---
DB_FILE_PATH = r'C:\Users\Pirate\Documents\CH Inventory\inventory.db' 
EXCEL_FILE_PATH = 'Created Histories.xlsx' # The actual Excel file name

conn = sqlite3.connect(DB_FILE_PATH)

# A helper function to process and load a specific sheet from the Excel file
def load_batch_file(sheet_name, opco_name, asset_type_name):
    print(f"Processing sheet '{sheet_name}'...")
    try:
        # --- THE FIX: Use pd.read_excel with the sheet_name ---
        df = pd.read_excel(EXCEL_FILE_PATH, sheet_name=sheet_name)
        
        # Add the new required columns
        df['asset_type'] = asset_type_name
        
        # Manually fix OpCo just in case (like 'O8' in I&M Meters)
        df['OpCo2'] = opco_name 

        # Rename columns to match our DB schema
        df.rename(columns={
            'OpCo2': 'opco',
            'Status': 'status',
            'MFR': 'mfg_code',
            'Dev Code': 'device_code',
            'Beg Ser': 'serial_begin',
            'End Ser': 'serial_end',
            'Qty': 'quantity',
            'PO Date': 'po_date',
            'PO Number': 'po_number',
            'Recv Date': 'receive_date',
            'Unit Cost': 'unit_cost',
            'CID': 'cid',
            'M.E. #': 'me_number',
            'Pur. Code': 'purchase_code',
            'Est.': 'est',
            'Use': 'use_notes'
        }, inplace=True)
        
        # Format MFR code to match the database's two-digit zero-fill
        if 'mfg_code' in df.columns:
            # Drop NaN rows and format to two-digit zero-fill
            # Note: pd.read_excel can sometimes read MFR as float if it's all numbers, which is then handled by astype(str).
            df['mfg_code'] = df['mfg_code'].astype(str).str.split('.').str[0].str.zfill(2)

        # Select all columns for the database
        final_columns = [
            'asset_type', 'opco', 'status', 'mfg_code', 'device_code', 
            'serial_begin', 'serial_end', 'quantity', 'po_date', 
            'po_number', 'receive_date', 'unit_cost', 'cid', 
            'me_number', 'purchase_code', 'est', 'use_notes'
        ]
        
        # Filter DataFrame to only these columns, ignoring ones that don't exist
        cols_to_load = [col for col in final_columns if col in df.columns]
        final_df = df[cols_to_load]
        
        # Append to the database (and commit!)
        final_df.to_sql('InventoryBatches', conn, if_exists='append', index=False)
        print(f"Successfully loaded {len(final_df)} records from sheet '{sheet_name}'.")
        
    except Exception as e:
        print(f"Error processing sheet '{sheet_name}': {e}")

# --- Run the import for all 4 sheets ---
load_batch_file('OH - Meters', 'OH', 'Meter')
load_batch_file('I&M - Meters', 'IM', 'Meter')
load_batch_file('OH - Transformers', 'OH', 'Transformer')
load_batch_file('I&M - Transformers', 'IM', 'Transformer')

# --- COMMIT AND CLOSE ---
conn.commit()
conn.close()

print("\nData import complete. All changes saved to inventory.db")
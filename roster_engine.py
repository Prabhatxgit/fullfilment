import streamlit as st
import pandas as pd
import datetime
import calendar
import re
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows

# --- CONFIGURATION ---
COLOR_WO = "FF0000"       # Red
COLOR_DAY = "FFFF00"      # Yellow
COLOR_NIGHT = "4682B4"    # Steel Blue
COLOR_HEADER = "D3D3D3"   # Light Grey

# --- 1. DATA TRANSLATOR (The Fix for your File) ---
def parse_and_learn_from_roster(df):
    """
    Reads the 'Inbound Rooster' file, maps 'Employee ID' -> 'Employee_ID',
    and calculates 'Fixed_Shift' by looking at historical date columns.
    """
    # 1. Clean Column Names (Remove extra spaces)
    df.columns = [str(c).strip() for c in df.columns]
    
    # 2. Identify Date Columns (Columns that look like 2025-01-25)
    # This regex looks for YYYY-MM-DD pattern which is in your file
    date_cols = []
    for col in df.columns:
        if re.search(r'\d{4}-\d{2}-\d{2}', col):
            date_cols.append(col)
            
    # 3. Build the Standardized List
    staff_profiles = []
    
    for idx, row in df.iterrows():
        # Map your specific headers to the engine's required headers
        # We use .get() so it doesn't crash if a specific column name changes slightly
        emp_id = row.get('Employee ID', row.get('User ID', f'UNK_{idx}'))
        name = row.get('NAME', 'Unknown')
        role = row.get('Department', 'Staff')
        
        # 4. Infer 'Fixed_Shift' from history
        # We look at all date columns for this row to see what they usually work
        history_values = []
        for d_col in date_cols:
            val = str(row[d_col]).lower()
            history_values.append(val)
        
        history_str = " ".join(history_values)
        
        # Logic to determine shift type
        has_day = 'day' in history_str
        has_night = 'night' in history_str
        
        if has_day and has_night:
            pref_shift = 'Rotate'
        elif has_night:
            pref_shift = 'Night'
        else:
            # Default to Day if they only have 'Day' or just 'WO' in history
            pref_shift = 'Day'
            
        staff_profiles.append({
            'Employee_ID': emp_id,
            'Name': name,
            'Role': role,
            'Fixed_Shift': pref_shift
        })
        
    return pd.DataFrame(staff_profiles)

# --- 2. ROSTER ENGINE (The Scheduling Logic) ---
class RosterEngine:
    def __init__(self, staff_data):
        self.staff_data = staff_data.copy()
        
    def generate_roster(self, year, month):
        num_days = calendar.monthrange(year, month)[1]
        dates = [datetime.date(year, month, day) for day in range(1, num_days + 1)]
        
        # Balance WOs: Randomize and assign a group 0-6 to every employee
        # This ensures exactly 1/7th of staff is off on any given day
        shuffled_staff = self.staff_data.sample(frac=1, random_state=42).reset_index(drop=True)
        shuffled_staff['WO_Group_ID'] = shuffled_staff.index % 7
        
        roster_rows = []

        # WO Pattern: 0=(Sun,Mon), 1=(Mon,Tue)... 6=(Sat,Sun)
        # Weekday Codes: Mon=0, Tue=1 ... Sun=6
        wo_pairs = {
            0: [6, 0], # Sun, Mon
            1: [0, 1], # Mon, Tue
            2: [1, 2], # Tue, Wed
            3: [2, 3], # Wed, Thu
            4: [3, 4], # Thu, Fri
            5: [4, 5], # Fri, Sat
            6: [5, 6]  # Sat, Sun
        }

        for _, employee in shuffled_staff.iterrows():
            row_data = {
                'Employee ID': employee['Employee_ID'], 
                'NAME': employee['Name'],
                'Shift Pattern': employee['Fixed_Shift']
            }
            
            wo_group = employee['WO_Group_ID']
            shift_type = employee['Fixed_Shift']
            
            for d in dates:
                current_weekday = d.weekday() # Mon=0, Sun=6
                
                # ROTATION CALCULATION (Sunday to Saturday Basis)
                # Standard ISO week starts Monday. To make Sunday the start of the new block,
                # we add 1 day to the date before checking the week number.
                # This groups Sunday with the *following* Mon-Sat.
                adjusted_date = d + datetime.timedelta(days=1)
                week_number = adjusted_date.isocalendar()[1]
                
                # Check WO
                if current_weekday in wo_pairs[wo_group]:
                    row_data[str(d)] = 'WO'
                else:
                    # Assign Shift
                    if shift_type == 'Day':
                        row_data[str(d)] = 'Day'
                    elif shift_type == 'Night':
                        row_data[str(d)] = 'Night'
                    else:
                        # Rotation Logic for 'Rotate' staff
                        # Use numeric part of ID to split cohorts so not everyone rotates same way
                        try:
                            # Extract digits from ID
                            digits = ''.join(filter(str.isdigit, str(employee['Employee_ID'])))
                            cohort = int(digits) % 2 if digits else 0
                        except:
                            cohort = 0
                            
                        # Toggle shift based on Week Number
                        if (week_number + cohort) % 2 == 0:
                            row_data[str(d)] = 'Day'
                        else:
                            row_data[str(d)] = 'Night'
            
            roster_rows.append(row_data)

        return pd.DataFrame(roster_rows)

# --- 3. EXCEL EXPORT (Formatting & Formulas) ---
def to_excel_bytes(df):
    output = BytesIO()
    wb = Workbook()
    ws = wb.active
    
    # Write Data to Sheet
    for r_idx, row in enumerate(dataframe_to_rows(df, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            
            # Header Style
            if r_idx == 1:
                cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
                cell.font = Font(bold=True)
            else:
                # Content Coloring
                if value == 'WO':
                    cell.fill = PatternFill(start_color=COLOR_WO, end_color=COLOR_WO, fill_type="solid")
                    cell.font = Font(color="FFFFFF", bold=True)
                elif value == 'Day':
                    cell.fill = PatternFill(start_color=COLOR_DAY, end_color=COLOR_DAY, fill_type="solid")
                elif value == 'Night':
                    cell.fill = PatternFill(start_color=COLOR_NIGHT, end_color=COLOR_NIGHT, fill_type="solid")
                    cell.font = Font(color="FFFFFF") # White text for contrast on blue
            
            # Grid Borders
            cell.border = Border(left=Side(style='thin'), right=Side(style='thin'), 
                                 top=Side(style='thin'), bottom=Side(style='thin'))

    # Add Checks & Balances (Bottom Summary)
    last_row = ws.max_row
    last_col = ws.max_column
    
    # Summary Labels
    ws.cell(row=last_row + 2, column=1, value="CHECKS & BALANCES").font = Font(bold=True, size=12)
    ws.cell(row=last_row + 3, column=1, value="TOTAL DAY").font = Font(bold=True)
    ws.cell(row=last_row + 4, column=1, value="TOTAL NIGHT").font = Font(bold=True)
    ws.cell(row=last_row + 5, column=1, value="TOTAL WO").font = Font(bold=True)
    
    # Inject Excel Formulas (CountIF)
    # Starts from column 4 (D) because cols A,B,C are ID, Name, Pattern
    for col in range(4, last_col + 1):
        col_letter = ws.cell(row=1, column=col).column_letter
        ws.cell(row=last_row + 3, column=col).value = f'=COUNTIF({col_letter}2:{col_letter}{last_row}, "Day")'
        ws.cell(row=last_row + 4, column=col).value = f'=COUNTIF({col_letter}2:{col_letter}{last_row}, "Night")'
        ws.cell(row=last_row + 5, column=col).value = f'=COUNTIF({col_letter}2:{col_letter}{last_row}, "WO")'

    wb.save(output)
    output.seek(0)
    return output

# --- 4. STREAMLIT APP UI ---
st.set_page_config(page_title="Roster Automator", layout="wide")

st.title("📦 Inbound Roster Automator")
st.markdown("""
**System Logic:**
1.  **Auto-Detect:** Scans your uploaded history to find Day/Night/Rotate staff.
2.  **Scheduling:** Applies Sunday-to-Saturday rotation.
3.  **Balancing:** Distributes 'WO' evenly across all days.
""")

# Sidebar Controls
st.sidebar.header("Configuration")
# Default to next month
today = datetime.date.today()
next_month_calc = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
target_date = st.sidebar.date_input("Select Target Month", next_month_calc)
target_year = target_date.year
target_month = target_date.month

# File Uploader
uploaded_file = st.sidebar.file_uploader("Upload Roster File (xlsx/csv)", type=['xlsx', 'csv'])

if uploaded_file:
    try:
        # Load File (Robust Load for both Excel and CSV)
        if uploaded_file.name.endswith('.csv'):
            df_raw = pd.read_csv(uploaded_file)
        else:
            df_raw = pd.read_excel(uploaded_file)
            
        st.sidebar.success(f"File Loaded: {len(df_raw)} rows")
        
        # --- EXECUTE PARSER ---
        with st.spinner('Analyzing file format and staff history...'):
            df_staff = parse_and_learn_from_roster(df_raw)
            
        # Display Detected Info
        st.info(f"Analysis Complete. Found {len(df_staff)} staff members.")
        
        c1, c2, c3 = st.columns(3)
        c1.metric("Day Staff", len(df_staff[df_staff['Fixed_Shift'] == 'Day']))
        c2.metric("Night Staff", len(df_staff[df_staff['Fixed_Shift'] == 'Night']))
        c3.metric("Rotating Staff", len(df_staff[df_staff['Fixed_Shift'] == 'Rotate']))
        
        with st.expander("View Detected Staff details"):
            st.dataframe(df_staff)
            
        # Generate Button
        if st.button(f"Generate Roster for {calendar.month_name[target_month]} {target_year}"):
            engine = RosterEngine(df_staff)
            df_roster = engine.generate_roster(target_year, target_month)
            
            # Preview
            st.subheader("Roster Preview")
            st.dataframe(df_roster.head())
            
            # Download
            excel_data = to_excel_bytes(df_roster)
            st.download_button(
                label="📥 Download Final Roster (.xlsx)",
                data=excel_data,
                file_name=f"Inbound_Roster_{target_year}_{target_month}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    except Exception as e:
        st.error(f"An error occurred: {e}")

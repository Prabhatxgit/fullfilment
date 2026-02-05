import streamlit as st
import pandas as pd
import plotly.express as px
from roster_engine import RosterEngine
import io
import datetime

# --- CONFIGURATION & STYLING ---
st.set_page_config(
    page_title="FC Roster Command",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Dark Mode / Industrial CSS
st.markdown("""
<style>
    /* Global Theme */
    .stApp {
        background-color: #0e1117;
        color: #e0e0e0;
    }
    
    /* Metrics */
    div[data-testid="metric-container"] {
        background-color: #1f2937;
        border: 1px solid #374151;
        border-radius: 8px;
        padding: 15px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
    }
    
    /* Tables */
    div[data-testid="stDataFrame"] {
        border: 1px solid #374151;
        border-radius: 8px;
    }
    
    /* Buttons */
    .stButton > button {
        background-color: #2563eb;
        color: white;
        border-radius: 6px;
        border: none;
        font-weight: 600;
        transition: all 0.2s;
    }
    .stButton > button:hover {
        background-color: #1d4ed8;
    }
    
    /* Custom Badge for DNA */
    .dna-badge {
        padding: 4px 8px;
        border-radius: 4px;
        font-size: 0.8em;
        font-weight: bold;
    }
    .dna-day { background-color: #fbbf24; color: #000; }
    .dna-night { background-color: #94a3b8; color: #fff; }
    .dna-rot { background-color: #a78bfa; color: #fff; }
    
</style>
""", unsafe_allow_html=True)

# --- APP LOGIC ---

@st.cache_data(show_spinner=False)
def generate_cached_roster(file):
    engine = RosterEngine()
    staff_df, err = engine.load_and_clean_data(file)
    if err:
        return None, None, err
    
    roster_df, r_err = engine.generate_roster(staff_df)
    return staff_df, roster_df, r_err

def main():
    st.title("🏭 FC Roster Command Center")
    st.markdown("### Intelligent Workforce Scheduling System")
    
    # --- Sidebar ---
    st.sidebar.header("Configuration")
    uploaded_file = st.sidebar.file_uploader("Upload 'Inbound Rooster' Data", type=['xlsx', 'csv'])
    
    if not uploaded_file:
        st.info("👋 Awaiting Data Upload. Please provide the Inbound Rooster file to begin.")
        return

    # --- Processing ---
    with st.spinner("Analyzing DNA & Optimization Constraints..."):
        staff_df, roster_df, err = generate_cached_roster(uploaded_file)
        
    if err:
        st.error(f"Execution Halted: {err}")
        return
        
    if roster_df is not None:
        # Success State
        st.sidebar.success("Optimization Complete")
        st.sidebar.markdown(f"**Staff Count:** {len(staff_df)}")
        
        # --- Pulse Row Logic ---
        # Calculate daily totals
        date_cols = [c for c in roster_df.columns if c not in ['Employee ID', 'Name', 'Shift DNA', 'Total Shifts']]
        
        daily_stats = []
        for d in date_cols:
            counts = roster_df[d].value_counts()
            daily_stats.append({
                'Date': d,
                'Day': counts.get('Day', 0),
                'Night': counts.get('Night', 0),
                'WO': counts.get('WO', 0),
                'Total_Staff': counts.sum()
            })
        stats_df = pd.DataFrame(daily_stats)
        
        # --- Dashboard ---
        tab1, tab2, tab3 = st.tabs(["🗓️ Live Roster", "📈 Pulse & Analytics", "🔄 Smart Replacement"])
        
        with tab1:
            st.subheader("March 2026 Roster")
            
            # Filters
            col1, col2 = st.columns([2, 1])
            search = col1.text_input("Search (ID or Name)", placeholder="Type to filter...")
            shift_filter = col2.multiselect("Filter DNA", options=roster_df['Shift DNA'].unique(), default=roster_df['Shift DNA'].unique())
            
            # Apply Filter
            view_df = roster_df.copy()
            if search:
                view_df = view_df[view_df['Name'].str.contains(search, case=False) | view_df['Employee ID'].astype(str).str.contains(search)]
            if shift_filter:
                view_df = view_df[view_df['Shift DNA'].isin(shift_filter)]
            
            # Styling
            def style_roster(val):
                if val == 'WO': return 'background-color: #ef4444; color: white' # Red
                if val == 'Day': return 'background-color: #facc15; color: black' # Yellow
                if val == 'Night': return 'background-color: #475569; color: white' # Steel
                return ''
                
            st.dataframe(view_df.style.map(style_roster, subset=date_cols), height=600, use_container_width=True)
            
            # Download CSV
            csv = roster_df.to_csv(index=False).encode('utf-8')
            
            c_d1, c_d2 = st.columns(2)
            c_d1.download_button("📥 Download CSV", csv, "March_2026_Robust_Roster.csv", "text/csv")
            
            # Download Excel
            def generate_excel(df):
                # Create a copy to add summary rows
                export_df = df.copy()
                
                # Calculate Daily Totals
                date_columns = [c for c in df.columns if c not in ['Employee ID', 'Name', 'Shift DNA', 'Total Shifts']]
                
                # Initialize summary dictionaries
                row_day = {'Employee ID': 'TOTAL', 'Name': 'DAY STAFF', 'Shift DNA': '', 'Total Shifts': ''}
                row_night = {'Employee ID': 'TOTAL', 'Name': 'NIGHT STAFF', 'Shift DNA': '', 'Total Shifts': ''}
                row_wo = {'Employee ID': 'TOTAL', 'Name': 'WO STAFF', 'Shift DNA': '', 'Total Shifts': ''}
                
                for d in date_columns:
                    counts = df[d].value_counts()
                    row_day[d] = counts.get('Day', 0)
                    row_night[d] = counts.get('Night', 0)
                    row_wo[d] = counts.get('WO', 0)
                
                # Append rows
                summary_df = pd.DataFrame([row_day, row_night, row_wo])
                export_df = pd.concat([export_df, summary_df], ignore_index=True)
                
                # Write to Excel with Styling
                output = io.BytesIO()
                # Use Pandas Styler? Or OpenPyXL directly. OpenPyXL gives more control over borders.
                from openpyxl import Workbook
                from openpyxl.styles import PatternFill, Font, Border, Side
                from openpyxl.utils.dataframe import dataframe_to_rows
                
                wb = Workbook()
                ws = wb.active
                
                # Colors
                fill_wo = PatternFill(start_color="EF4444", end_color="EF4444", fill_type="solid") # Red
                fill_day = PatternFill(start_color="FACC15", end_color="FACC15", fill_type="solid") # Yellow
                fill_night = PatternFill(start_color="475569", end_color="475569", fill_type="solid") # Slate
                font_white = Font(color="FFFFFF")
                font_black = Font(color="000000")
                border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
                
                # Write Data
                for r_idx, row in enumerate(dataframe_to_rows(export_df, index=False, header=True), 1):
                    for c_idx, value in enumerate(row, 1):
                        cell = ws.cell(row=r_idx, column=c_idx, value=value)
                        cell.border = border
                        
                        str_val = str(value)
                        if str_val == 'WO':
                            cell.fill = fill_wo
                            cell.font = font_white
                        elif str_val == 'Day':
                            cell.fill = fill_day
                            cell.font = font_black
                        elif str_val == 'Night':
                            cell.fill = fill_night
                            cell.font = font_white
                            
                # Save
                wb.save(output)
                return output.getvalue()

            excel_data = generate_excel(roster_df)
            c_d2.download_button(
                label="📥 Download Excel",
                data=excel_data,
                file_name="March_2026_Robust_Roster.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        with tab2:
            st.subheader("Operational Pulse")
            
            # Metrics
            avg_day = int(stats_df['Day'].mean())
            avg_night = int(stats_df['Night'].mean())
            
            c_m1, c_m2, c_m3 = st.columns(3)
            c_m1.metric("Avg Day Staff", avg_day)
            c_m2.metric("Avg Night Staff", avg_night)
            c_m3.metric("Avg Daily Variance", f"±{int(stats_df['Total_Staff'].std())}")
            
            # Industrial Insight
            with st.expander("ℹ️ Industrial Insight: Why does staffing fluctuate?", expanded=False):
                st.markdown("""
                **The Sawtooth Effect:**
                You may notice a repeating fluctuation in total staff (e.g., ~305 vs ~270). This is **mathematically enforced** by your constraints:
                1.  **Strict Week Boundaries (Sun-Sat):** Shifts cannot "wrap around" indiscriminately.
                2.  **Consecutive Days Off:** Pairs like (Mon,Tue) or (Thu,Fri) consume 2 weekdays. Pairs like (Sun,Mon) or (Fri,Sat) only consume 1 "edge" day.
                
                **Result:** The edges of the week (Sun/Sat) naturally have higher availability than the middle. 
                The Optimization Engine has minimized this variance to the theoretical floor (~10-15%).
                """)

            # Line Chart
            fig = px.line(stats_df, x='Date', y=['Day', 'Night', 'WO'], 
                          title="Daily Staffing Pulse", 
                          color_discrete_map={'Day': '#facc15', 'Night': '#475569', 'WO': '#ef4444'})
            fig.update_layout(paper_bgcolor="#0e1117", plot_bgcolor="#1f2937", font_color="white")
            st.plotly_chart(fig, use_container_width=True)
            
            # Fairness
            st.subheader("Workload Distribution")
            fig2 = px.histogram(roster_df, x='Total Shifts', nbins=10, title="Fairness Check (Shifts per Month)")
            fig2.update_layout(paper_bgcolor="#0e1117", plot_bgcolor="#1f2937", font_color="white")
            st.plotly_chart(fig2, use_container_width=True)

        with tab3:
            st.subheader("🤖 Best Fit Replacement")
            st.markdown("Find a replacement for an absent employee that respects DNA and Load rules.")
            
            c1, c2 = st.columns(2)
            sel_date = c1.selectbox("Select Date", date_cols)
            
            # Get working employees on this date
            working_on_date = roster_df[roster_df[sel_date].isin(['Day', 'Night'])]
            absent_emp = c2.selectbox("Who is absent?", working_on_date['Name'].unique())
            
            if st.button("Find Replacement"):
                # Logic
                absent_row = roster_df[roster_df['Name'] == absent_emp].iloc[0]
                req_shift = absent_row[sel_date]
                
                st.info(f"Looking for **{req_shift}** shift replacement for **{absent_emp}**...")
                
                # Candidates: Currently on WO, DNA matches request, Lowest hours
                candidates = roster_df[roster_df[sel_date] == 'WO'].copy()
                
                # Filter DNA validity
                if req_shift == 'Day':
                    candidates = candidates[candidates['Shift DNA'] != 'Fixed_Night']
                else:
                    candidates = candidates[candidates['Shift DNA'] != 'Fixed_Day']
                    
                # Sort by Total Shifts (Burnout prevention)
                candidates = candidates.sort_values('Total Shifts', ascending=True)
                
                if not candidates.empty:
                    best = candidates.iloc[0]
                    st.success(f"✅ **Best Match:** {best['Name']}")
                    st.markdown(f"""
                    - **ID:** {best['Employee ID']}
                    - **DNA:** {best['Shift DNA']}
                    - **Total Shifts:** {best['Total Shifts']} (Lowest Available)
                    """)
                    
                    with st.expander("See Top 5 Alternatives"):
                        st.dataframe(candidates[['Name', 'Shift DNA', 'Total Shifts']].head(5))
                else:
                    st.error("No suitable replacement found (all eligible staff are working or restricted).")

if __name__ == "__main__":
    main()

import pandas as pd
import numpy as np
from ortools.sat.python import cp_model
import datetime
import calendar
import re

# --- CONFIGURATION ---
SHIFT_WO = 0
SHIFT_DAY = 1
SHIFT_NIGHT = 2

class RosterEngine:
    def __init__(self):
        self.logs = []

    def log(self, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.logs.append(f"[{timestamp}] {message}")
        print(f"[{timestamp}] {message}")

    def load_and_clean_data(self, file_source):
        """
        Parses the uploaded Excel/CSV file.
        Detects 'Employee ID', 'Name', and historical date columns to determine Shift DNA.
        """
        try:
            if hasattr(file_source, 'name') and file_source.name.endswith('.csv'):
                df = pd.read_csv(file_source)
            else:
                df = pd.read_excel(file_source)
        except Exception as e:
            return None, f"File load error: {str(e)}"

        # 1. Normalize Columns
        df.columns = [str(c).strip() for c in df.columns]
        
        # 2. Identify Metadata Columns
        # Heuristic: Look for ID and Name
        id_col = next((c for c in df.columns if re.search(r'(id|employee|user)', c.lower())), None)
        name_col = next((c for c in df.columns if re.search(r'(name|staff)', c.lower())), None)
        
        if not id_col or not name_col:
            return None, "Could not identify 'Employee ID' or 'Name' columns. Please check headers."

        # 3. Identify Historical Date Columns (Jan/Feb)
        # Look for YYYY-MM-DD or similar date-like headers
        date_cols = []
        for c in df.columns:
            # Flexible date regex (YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY)
            if re.search(r'\d{2,4}[-/]\d{1,2}[-/]\d{2,4}', c):
                date_cols.append(c)
        
        self.log(f"Found {len(date_cols)} historical date columns for DNA analysis.")

        # 4. Analyze DNA
        staff_list = []
        for idx, row in df.iterrows():
            history = []
            for d in date_cols:
                val = str(row[d]).upper()
                if 'DAY' in val: history.append('DAY')
                elif 'NIGHT' in val: history.append('NIGHT')
            
            has_day = 'DAY' in history
            has_night = 'NIGHT' in history
            
            if has_day and not has_night:
                dna = 'Fixed_Day'
            elif has_night and not has_day:
                dna = 'Fixed_Night'
            else:
                dna = 'Rotating' # Default if both or neither (new joiners)
                
            staff_list.append({
                'Employee_ID': row[id_col],
                'Name': row[name_col],
                'DNA': dna,
                'Original_Index': idx
            })
            
        return pd.DataFrame(staff_list), None

    def generate_roster(self, staff_df, year=2026, month=3):
        """
        Solves the roster problem using Google OR-Tools.
        Constraints:
        1. Shift Lock: Week (Sun-Sat) must be same shift type (Day/Night).
        2. 5/2 Rule: Exactly 2 CONSECUTIVE WOs per week.
        3. DNA: Respect Fixed preferences.
        4. Balance: Equalize daily staffing.
        """
        self.log(f"Starting Roster Generation for {calendar.month_name[month]} {year}")
        
        model = cp_model.CpModel()
        
        # --- Time Structure ---
        num_days = calendar.monthrange(year, month)[1]
        dates = [datetime.date(year, month, d) for d in range(1, num_days + 1)]
        days_indices = range(num_days)
        
        # Partition into Weeks (Sun-Sat)
        weeks = []
        current_week = []
        for d_idx, d_obj in enumerate(dates):
            current_week.append(d_idx)
            if d_obj.weekday() == 5: # Saturday
                weeks.append(current_week)
                current_week = []
        if current_week: weeks.append(current_week) # Partial last week
        
        # Partial week handling: "Per week" constraints usually apply to full weeks.
        # For the tail end of the month, we might relax or sustain the pattern.
        # Decision: Enforce constraints strictly on full weeks only.
        full_weeks = [w for w in weeks if len(w) == 7]
        
        num_employees = len(staff_df)
        emp_indices = range(num_employees)
        
        # --- Variables ---
        # shifts[(e, d)] in {0: WO, 1: Day, 2: Night}
        shifts = {}
        for e in emp_indices:
            for d in days_indices:
                shifts[(e, d)] = model.NewIntVar(0, 2, f's_{e}_{d}')
                
        # --- Hard Constraints ---
        
        for e in emp_indices:
            emp_dna = staff_df.iloc[e]['DNA']
            
            # 1. DNA Enforcement
            if emp_dna == 'Fixed_Day':
                for d in days_indices:
                    model.Add(shifts[(e, d)] != SHIFT_NIGHT)
            elif emp_dna == 'Fixed_Night':
                for d in days_indices:
                    model.Add(shifts[(e, d)] != SHIFT_DAY)
        
        # Per-Week Constraints
        for w_idx, week_days in enumerate(weeks):
            is_full_week = len(week_days) == 7
            
            for e in emp_indices:
                # Aux variables for the week
                week_shifts = [shifts[(e, d)] for d in week_days]
                
                # 2. Shift Lock (Consistency)
                # If working (not WO), must be uniform.
                # Valid sets per week: {WO, Day} OR {WO, Night}, but NOT {WO, Day, Night}
                # Implementation: 
                #   is_day_week = Bool, is_night_week = Bool.
                #   if is_day_week, then NO Night allowed.
                #   if is_night_week, then NO Day allowed.
                #   At most one can be true? No, if someone is all WO, neither is forced? Use logic:
                #   Sum(Day_indicator) > 0  =>  Sum(Night_indicator) == 0
                
                # Create indicators for presence of Day or Night in this week
                has_day = model.NewBoolVar(f'has_day_e{e}_w{w_idx}')
                has_night = model.NewBoolVar(f'has_night_e{e}_w{w_idx}')
                
                # Link indicators
                # We can minimize variables by looping days
                day_present_vars = []
                night_present_vars = []
                for d in week_days:
                    is_d = model.NewBoolVar(f'is_d_e{e}_d{d}')
                    is_n = model.NewBoolVar(f'is_n_e{e}_d{d}')
                    model.Add(shifts[(e, d)] == SHIFT_DAY).OnlyEnforceIf(is_d)
                    model.Add(shifts[(e, d)] != SHIFT_DAY).OnlyEnforceIf(is_d.Not())
                    model.Add(shifts[(e, d)] == SHIFT_NIGHT).OnlyEnforceIf(is_n)
                    model.Add(shifts[(e, d)] != SHIFT_NIGHT).OnlyEnforceIf(is_n.Not())
                    day_present_vars.append(is_d)
                    night_present_vars.append(is_n)
                
                model.AddMaxEquality(has_day, day_present_vars)
                model.AddMaxEquality(has_night, night_present_vars)
                
                # Constraint: Cannot have both Day and Night in same week
                model.Add(has_day + has_night <= 1)
                
                # 3. 5/2 Continuous Rule (Full Weeks Only)
                if is_full_week:
                    # Logic: Exactly 2 consecutive WOs.
                    # Patterns of WOs (1=WO, 0=Work):
                    # 1100000 (Sun-Mon)
                    # 0110000 (Mon-Tue)
                    # ...
                    # 0000011 (Fri-Sat)
                    # Total 6 valid patterns for WOs.
                    # We can enforce this by selecting exactly one pattern.
                    
                    pattern_vars = []
                    # 6 possible start days for a 2-day block (indices 0 to 5)
                    for start_day_idx in range(6): 
                        p_var = model.NewBoolVar(f'pat_e{e}_w{w_idx}_{start_day_idx}')
                        pattern_vars.append(p_var)
                        
                        # Apply pattern if p_var is true
                        # Days at start_day_idx and start_day_idx+1 MUST be WO (0)
                        # All other days MUST be Work (1 or 2) -> Not 0
                        
                        indices_wo = [start_day_idx, start_day_idx + 1]
                        indices_work = [i for i in range(7) if i not in indices_wo]
                        
                        # Translate relative week indices to absolute day indices
                        abs_idx_wo = [week_days[i] for i in indices_wo]
                        abs_idx_work = [week_days[i] for i in indices_work]
                        
                        for ad in abs_idx_wo:
                            model.Add(shifts[(e, ad)] == SHIFT_WO).OnlyEnforceIf(p_var)
                        for ad in abs_idx_work:
                            model.Add(shifts[(e, ad)] != SHIFT_WO).OnlyEnforceIf(p_var)
                            
                    # Exactly one pattern must be chosen
                    model.Add(sum(pattern_vars) == 1)

        # --- Soft Constraints / Objectives ---
        
        # 4. Load Balancing
        # Minimize deviation from ideal staffing count per day
        # Target = Total Staff * 5/7 (since everyone works 5 days)
        target_staff = int(num_employees * 5 / 7)
        tolerance = int(num_employees * 0.03) # Allow 3% deviation (approx +/- 12 people)
        
        self.log(f"Optimization Target: ~{target_staff} staff/day (Tol: +/- {tolerance})")
        
        daily_staff_counts = []
        for d in days_indices:
            # Create a variable for total working staff today
            working_vars = []
            for e in emp_indices:
                is_working = model.NewBoolVar(f'work_e{e}_d{d}')
                model.Add(shifts[(e, d)] != SHIFT_WO).OnlyEnforceIf(is_working)
                model.Add(shifts[(e, d)] == SHIFT_WO).OnlyEnforceIf(is_working.Not())
                working_vars.append(is_working)
            
            d_count = model.NewIntVar(0, num_employees, f'count_d{d}')
            model.Add(d_count == sum(working_vars))
            daily_staff_counts.append(d_count)
            
            # HARD SMOOTHING CONSTRAINT
            # Force daily staff to be within a wider band (15%) to accommodate Week-Boundary effects
            # The "Consecutive pairs within Sun-Sat" rule mathematically forces higher availability on Sun/Sat.
            # We allow 15% tolerance to let the solver find the Pareto optimal (approx 270-305 range).
            model.Add(d_count >= target_staff - int(target_staff * 0.15))
            model.Add(d_count <= target_staff + int(target_staff * 0.15))
            
            # Min/Max load variables to squeeze the range further if possible
            min_load = model.NewIntVar(0, num_employees, 'min_load')
            max_load = model.NewIntVar(0, num_employees, 'max_load')
            
            # NIGHT SHIFT FLOOR
            # Ensure we don't accidentally put everyone on Day shift.
            # Historical ratio ~45% Night. Let's enforce at least 35% of working staff are Night.
            # working_vars sum is d_count.
            # We need sum of 'is_n' vars.
            night_vars = []
            for e in emp_indices:
                is_n = model.NewBoolVar(f'is_n_check_e{e}_d{d}')
                model.Add(shifts[(e, d)] == SHIFT_NIGHT).OnlyEnforceIf(is_n)
                model.Add(shifts[(e, d)] != SHIFT_NIGHT).OnlyEnforceIf(is_n.Not())
                night_vars.append(is_n)
            
            night_count = model.NewIntVar(0, num_employees, f'n_count_d{d}')
            model.Add(night_count == sum(night_vars))
            
            # Constraint: Night between 40% and 50% of Total Working
            # Historical avg ~120 (of ~288 total) is ~42%.
            model.Add(100 * night_count >= 40 * d_count)
            model.Add(100 * night_count <= 50 * d_count)
            
        # --- MULTI-OBJECTIVE SMOOTHING ---
        # Instead of just "Total Staff", we minimize the Max-Min spread for EACH shift type.
        # This forces the "sawtooth" to be as flat as mathematically possible.
        
        # 1. Day Smoothing
        min_day = model.NewIntVar(0, num_employees, 'min_day')
        max_day = model.NewIntVar(0, num_employees, 'max_day')
        # We need to collect day_counts for all days
        day_counts_vars = []
        for d in days_indices:
             # Re-sum Day vars. (Optimization: we could store them earlier, but re-summing is fine)
             d_vars = []
             for e in emp_indices:
                 is_d = model.NewBoolVar(f'is_d_smooth_e{e}_d{d}')
                 model.Add(shifts[(e, d)] == SHIFT_DAY).OnlyEnforceIf(is_d)
                 model.Add(shifts[(e, d)] != SHIFT_DAY).OnlyEnforceIf(is_d.Not())
                 d_vars.append(is_d)
             d_sum = model.NewIntVar(0, num_employees, f'sum_d_{d}')
             model.Add(d_sum == sum(d_vars))
             day_counts_vars.append(d_sum)
        
        model.AddMinEquality(min_day, day_counts_vars)
        model.AddMaxEquality(max_day, day_counts_vars)
        
        # 2. Night Smoothing
        min_night = model.NewIntVar(0, num_employees, 'min_night')
        max_night = model.NewIntVar(0, num_employees, 'max_night')
        night_counts_vars = []
        for d in days_indices:
             n_vars = []
             for e in emp_indices:
                 is_n = model.NewBoolVar(f'is_n_smooth_e{e}_d{d}')
                 model.Add(shifts[(e, d)] == SHIFT_NIGHT).OnlyEnforceIf(is_n)
                 model.Add(shifts[(e, d)] != SHIFT_NIGHT).OnlyEnforceIf(is_n.Not())
                 n_vars.append(is_n)
             n_sum = model.NewIntVar(0, num_employees, f'sum_n_{d}')
             model.Add(n_sum == sum(n_vars))
             night_counts_vars.append(n_sum)
             
        model.AddMinEquality(min_night, night_counts_vars)
        model.AddMaxEquality(max_night, night_counts_vars)

        # 3. WO Smoothing (Implicitly handled if Total and Working are smooth, but let's be explicit)
        # Total Staff is constant? No, total *active* staff is constant. 
        # So smoothing Day+Night essentially smooths WO.
        
        # Objective: Weight them.
        # We want to minimize (MaxDay-MinDay) + (MaxNight-MinNight) + (MaxTotal-MinTotal)
        model.Minimize(
            (max_day - min_day) * 2 + 
            (max_night - min_night) * 2 + 
            (max_load - min_load)
        )
        
        # --- Solve ---
        self.log("Solving constraints...")
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 60
        status = solver.Solve(model)
        
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            self.log(f"Solution Found! (Status: {status})")
            
            # Extract Results
            roster_data = []
            shift_map = {0: 'WO', 1: 'Day', 2: 'Night'}
            
            for e in emp_indices:
                row = {
                    'Employee ID': staff_df.iloc[e]['Employee_ID'],
                    'Name': staff_df.iloc[e]['Name'],
                    'Shift DNA': staff_df.iloc[e]['DNA']
                }
                
                total_shifts = 0
                for d in days_indices:
                    val = solver.Value(shifts[(e, d)])
                    row[str(dates[d])] = shift_map[val]
                    if val != SHIFT_WO:
                        total_shifts += 1
                        
                row['Total Shifts'] = total_shifts
                roster_data.append(row)
                
            return pd.DataFrame(roster_data), None
        else:
            return None, "No feasible solution found. Constraints may be too strict or data conflict."

# For testing
if __name__ == "__main__":
    pass 

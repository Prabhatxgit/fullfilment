from roster_engine import RosterEngine
import pandas as pd
import datetime

def test_engine():
    print("Initializing Engine...")
    engine = RosterEngine()
    
    file_path = "Inbound Rooster copy.csv" # Using the copy as source
    print(f"Loading data from {file_path}...")
    
    staff_df, err = engine.load_and_clean_data(file_path)
    if err:
        print(f"FATAL: {err}")
        return
    
    print(f"Loaded {len(staff_df)} employees.")
    print("Sample DNA:", staff_df[['Name', 'DNA']].head(3).to_dict('records'))
    
    print("Generating Roster...")
    roster, err = engine.generate_roster(staff_df)
    
    if err:
        print(f"GENERATION FAILED: {err}")
        return
        
    print("Roster Generated. running constraints check...")
    
    # Validation
    date_cols = [c for c in roster.columns if c.startswith('2026-')]
    
    # 1. Check 5/2 & Continuity (Full weeks)
    # Week 1: Mar 1-7 (Sun-Sat)
    # Week 2: Mar 8-14
    # Week 3: Mar 15-21
    # Week 4: Mar 22-28
    
    weeks = [date_cols[0:7], date_cols[7:14], date_cols[14:21], date_cols[21:28]]
    
    violations = 0
    for idx, row in roster.iterrows():
        for w_cols in weeks:
            shifts = [row[d] for d in w_cols]
            wo_indices = [i for i, s in enumerate(shifts) if s == 'WO']
            
            # Count check
            if len(wo_indices) != 2:
                violations += 1
                # print(f"Count Violation: {row['Name']} - {wo_indices}")
            else:
                # Continuity check
                if wo_indices[1] - wo_indices[0] != 1:
                    violations += 1
                    print(f"Continuity Violation: {row['Name']} - {wo_indices}")
                    
    print(f"5/2 Rule Violations: {violations}")

    # 2. Shift Lock Check
    lock_violations = 0
    for idx, row in roster.iterrows():
        for w_cols in weeks:
            shifts = [row[d] for d in w_cols if row[d] != 'WO']
            unique_shifts = set(shifts)
            if len(unique_shifts) > 1:
                lock_violations += 1
                print(f"Shift Lock Broken: {row['Name']} - {unique_shifts}")
                
    print(f"Shift Lock Violations: {lock_violations}")
    
    # 3. Load Balance
    print("Daily Staff Counts:")
    for d in date_cols:
        count = roster[roster[d] != 'WO'].shape[0]
        print(f"{d}: {count}")

if __name__ == "__main__":
    test_engine()

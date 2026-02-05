from roster_engine import RosterEngine
import pandas as pd
import numpy as np
import datetime

def deep_analyze():
    print("--- INITIATING DEEP INSPECTION ---")
    engine = RosterEngine()
    
    file_path = "Inbound Rooster copy.csv"
    staff_df, err = engine.load_and_clean_data(file_path)
    if err:
        print(f"FATAL: {err}")
        return
    
    print(f"Total Staff: {len(staff_df)}")
    
    roster, err = engine.generate_roster(staff_df)
    if err:
        print(f"GENERATION FAILED: {err}")
        return
        
    date_cols = [c for c in roster.columns if c.startswith('2026-')]
    
    stats = []
    
    print(f"\n{'DATE':<12} | {'DAY':<5} | {'NIGHT':<5} | {'TOTAL':<5} | {'WO':<5}")
    print("-" * 50)
    
    day_counts = []
    night_counts = []
    total_counts = []
    
    for d in date_cols:
        c_day = roster[roster[d] == 'Day'].shape[0]
        c_night = roster[roster[d] == 'Night'].shape[0]
        c_wo = roster[roster[d] == 'WO'].shape[0]
        c_total = c_day + c_night
        
        day_counts.append(c_day)
        night_counts.append(c_night)
        total_counts.append(c_total)
        
        print(f"{d:<12} | {c_day:<5} | {c_night:<5} | {c_total:<5} | {c_wo:<5}")
        
    # Statistical Analysis
    print("\n--- STATISTICAL REPORT ---")
    
    # Total Stability
    avg_total = np.mean(total_counts)
    std_total = np.std(total_counts)
    range_total = max(total_counts) - min(total_counts)
    
    print(f"Daily Staffing: Avg={avg_total:.2f}, StdDev={std_total:.2f}, Range={range_total}")
    
    if std_total > 5.0: # Arbitrary strict threshold
        print("WARNING: High variance in daily staffing.")
    else:
        print("PASS: Staffing is stable.")
        
    # Day/Night Ratio
    avg_day = np.mean(day_counts)
    avg_night = np.mean(night_counts)
    ratio = avg_day / (avg_night + 0.001)
    
    print(f"Shift Balance: Avg Day={avg_day:.2f}, Avg Night={avg_night:.2f}, Ratio (D/N)={ratio:.2f}")
    
    # Verify Constraints again just in case
    # (Simplified check from previous script)
    # ... (Omitted for brevity, assuming previous checks pass, focusing on distribution)

if __name__ == "__main__":
    deep_analyze()

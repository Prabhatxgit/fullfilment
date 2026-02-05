import pandas as pd
import datetime

def verify_roster(file_path):
    df = pd.read_csv(file_path)
    # Identify date columns
    date_cols = [c for c in df.columns if c.startswith('2026-')]
    
    print(f"Verifying {len(df)} employees over {len(date_cols)} days.")
    
    # 1. Check Consecutive WOs in Full Weeks
    # Weeks: Mar 1-7, 8-14, 15-21, 22-28. (0-6, 7-13, 14-20, 21-27)
    weeks = [
        date_cols[0:7],
        date_cols[7:14],
        date_cols[14:21],
        date_cols[21:28]
        # Partial: date_cols[28:]
    ]
    
    violations_continuity = 0
    violations_count = 0
    
    for _, row in df.iterrows():
        for week_days in weeks:
            wos = []
            for d in week_days:
                if row[d] == 'WO':
                    wos.append(True)
                else:
                    wos.append(False)
            
            # Check count
            if sum(wos) != 2:
                # We expect strictly 2 for full weeks
                violations_count += 1
                # print(f"Emp {row['Employee ID']} has {sum(wos)} WOs in a week.")
            
            # Check continuity
            if sum(wos) == 2:
                # Must be adjacent
                indices = [i for i, x in enumerate(wos) if x]
                if indices[1] - indices[0] != 1:
                     violations_continuity += 1
                     # print(f"Emp {row['Employee ID']} has non-consecutive WOs: {indices}")

    print(f"Week Count Violations: {violations_count}")
    print(f"Continuity Violations (where count=2): {violations_continuity}")

    # 2. Check 4 Consecutive Days Off
    # Rolling window of 4
    violations_4days = 0
    for _, row in df.iterrows():
        roster_vals = [row[d] for d in date_cols]
        for i in range(len(roster_vals)-3):
            window = roster_vals[i:i+4]
            if all(x == 'WO' for x in window):
                violations_4days += 1
                
    print(f"4 Consecutive Days Off Violations: {violations_4days}")
    
    # 3. Check Global Off / Max WOs
    daily_wo_counts = []
    days = []
    for d in date_cols:
        count = df[df[d] == 'WO'].shape[0]
        daily_wo_counts.append(count)
        days.append(d)
        
    print(f"Daily WO Counts: Min={min(daily_wo_counts)}, Max={max(daily_wo_counts)}, Avg={sum(daily_wo_counts)/len(daily_wo_counts)}")
    
    if max(daily_wo_counts) == len(df):
        print("FAIL: Found Global Off day!")
    else:
        print("PASS: No Global Off day.")

if __name__ == "__main__":
    verify_roster("March_2026_Roster.csv")

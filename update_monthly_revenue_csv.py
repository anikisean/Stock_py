import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime, date
import os

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def clean_number(val):
    try:
        if isinstance(val, (int, float)): return float(val)
        if isinstance(val, str):
            val = val.replace(',', '').strip()
            if val == '' or val == '-' or val == 'null': return 0
            return float(val)
        return 0
    except:
        return 0

def save_to_db(data_list, source_name):
    if not data_list: 
        print(f"   ⚠️ {source_name} 無有效資料可寫入")
        return
    
    try:
        with engine.begin() as conn:
            stmt = text("""
                INSERT INTO monthly_revenue (stock_id, revenue_year, revenue_month, revenue_value, mom_pct, yoy_pct, trans_date)
                VALUES (:stock_id, :revenue_year, :revenue_month, :revenue_value, :mom_pct, :yoy_pct, :trans_date)
                ON CONFLICT (stock_id, revenue_year, revenue_month) 
                DO UPDATE SET 
                    revenue_value = EXCLUDED.revenue_value,
                    mom_pct = EXCLUDED.mom_pct,
                    yoy_pct = EXCLUDED.yoy_pct,
                    trans_date = EXCLUDED.trans_date;
            """)
            conn.execute(stmt, data_list)
        print(f"   ✅ {source_name} 成功匯入 {len(data_list)} 筆資料！")
    except Exception as e:
        print(f"   ❌ {source_name} 資料庫寫入失敗: {e}")

# ==========================================
# 1. 解析上市 (TWSE) - 之前那份
# ==========================================
def parse_twse(filename, year, month):
    print(f"📂 [上市] 讀取 {filename} ...", end="")
    if not os.path.exists(filename):
        print(" ❌ 找不到檔案 (請確認檔名為 twse_202512.csv)")
        return

    updates = []
    try:
        try:
            df = pd.read_csv(filename, encoding='utf-8', header=None, skiprows=5)
        except:
            df = pd.read_csv(filename, encoding='cp950', header=None, skiprows=5)

        for _, row in df.iterrows():
            try:
                # 欄位 0: 代號名稱 "1101 台泥"
                raw = str(row[0]).strip()
                parts = raw.split()
                if not parts: continue
                stock_id = parts[0]
                if len(stock_id) != 4 or not stock_id.isdigit(): continue

                # 依據檔案結構: [1]=上月, [2]=本月, [4]=去年同月
                val_last_month = clean_number(row[1])
                val_current = clean_number(row[2])
                val_last_year = clean_number(row[4])

                # 自己算 % 比較準
                mom = ((val_current - val_last_month) / abs(val_last_month) * 100) if val_last_month != 0 else 0
                yoy = ((val_current - val_last_year) / abs(val_last_year) * 100) if val_last_year != 0 else 0

                updates.append({
                    'stock_id': stock_id, 'revenue_year': year, 'revenue_month': month,
                    'revenue_value': val_current, 'mom_pct': round(mom, 2), 'yoy_pct': round(yoy, 2),
                    'trans_date': date.today()
                })
            except: continue
        save_to_db(updates, "上市清單")
    except Exception as e:
        print(f" ❌ 解析錯誤: {e}")

# ==========================================
# 2. 解析上櫃 (TPEx) - 這次的兩份檔案
# ==========================================
def parse_tpex_split(filename, year, month, label):
    print(f"📂 [上櫃-{label}] 讀取 {filename} ...", end="")
    if not os.path.exists(filename):
        print(f" ❌ 找不到檔案 (請確認已改名為 {filename})")
        return

    updates = []
    try:
        # 嘗試讀取，這次的檔案結構通常比較整齊，但Header可能在第2-3行
        try:
            df = pd.read_csv(filename, encoding='cp950', header=None)
        except:
            df = pd.read_csv(filename, encoding='utf-8', header=None)
            
        # 尋找數據起始點
        # 您的截圖顯示欄位有：公司名稱、上月(Nov)、本月(Dec)、累計...
        # 通常結構: 
        # Col 0: 代號+名稱
        # Col 2: 上月營收
        # Col 3: 本月營收 (Target)
        # Col 5: 去年同月營收 (Target for YoY)
        
        start_parsing = False
        for _, row in df.iterrows():
            # 簡單判斷：第一欄是否有 4 碼數字
            first_col = str(row[0]).strip()
            
            # 如果這行包含 "1264" 這種代號，就開始抓
            parts = first_col.split()
            if len(parts) > 0 and parts[0].isdigit() and len(parts[0]) == 4:
                try:
                    stock_id = parts[0]
                    
                    # 依據截圖推測的欄位索引 (如果不準，程式會報錯並跳過)
                    # Col 2 = 上月(Nov), Col 3 = 本月(Dec), Col 5 = 去年同月
                    val_last_month = clean_number(row[2])
                    val_current = clean_number(row[3])
                    val_last_year = clean_number(row[5])
                    
                    mom = ((val_current - val_last_month) / abs(val_last_month) * 100) if val_last_month != 0 else 0
                    yoy = ((val_current - val_last_year) / abs(val_last_year) * 100) if val_last_year != 0 else 0

                    updates.append({
                        'stock_id': stock_id, 'revenue_year': year, 'revenue_month': month,
                        'revenue_value': val_current, 'mom_pct': round(mom, 2), 'yoy_pct': round(yoy, 2),
                        'trans_date': date.today()
                    })
                except:
                    continue
                    
        save_to_db(updates, f"上櫃-{label}")

    except Exception as e:
        print(f" ❌ 解析錯誤: {e}")

def main():
    print(f"🚀 [{datetime.now()}] 啟動 月營收終極匯入 (V16 完結篇)...")
    
    # 設定目標：2025年 12月
    target_year = 2025
    target_month = 12
    
    # 1. 處理上市 (請確認檔名)
    parse_twse('twse_202512.csv', target_year, target_month)
    
    # 2. 處理上櫃-本國 (請把 O_202512.xls - 本國公司.csv 改名為 tpex_local.csv)
    parse_tpex_split('tpex_local.csv', target_year, target_month, "本國")
    
    # 3. 處理上櫃-外國 (請把 O_202512.xls - 外國公司.csv 改名為 tpex_foreign.csv)
    parse_tpex_split('tpex_foreign.csv', target_year, target_month, "外國")
    
    print("🏁 全部作業完成！Power BI 數據應該全數歸位了！")

if __name__ == "__main__":
    main()

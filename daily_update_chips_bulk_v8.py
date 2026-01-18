import requests
import pandas as pd
from io import StringIO
from sqlalchemy import create_engine, text
from datetime import datetime, timedelta
import time
import random

# ==========================================
# 1. 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def get_db_last_date():
    try:
        with engine.connect() as conn:
            # 為了避免被上櫃日期誤導，我們只查「上市」股票的最後日期
            result = conn.execute(text("""
                SELECT MAX(trans_date) FROM daily_chips 
                WHERE stock_id IN (SELECT stock_id FROM stock_info WHERE market_type = '上市')
            """)).fetchone()
            if result and result[0]:
                return result[0]
    except:
        pass
    return None

def clean_number(val):
    try:
        if isinstance(val, str):
            val = val.replace(',', '').strip()
            if val == '' or val == '--': return 0
            return int(val)
        return int(val)
    except:
        return 0

def main():
    print(f"🚀 [{datetime.now()}] 啟動 [上市 TWSE] 籌碼更新 (V8 和平共存版)...")

    # A. 決定開始日期
    last_date = get_db_last_date()
    if last_date:
        start_date = last_date + timedelta(days=1)
        print(f"📅 偵測到斷點，將從 {start_date} 繼續補檔...")
    else:
        start_date = datetime(2014, 1, 1).date() 
        print(f"📅 資料庫無上市資料，將從頭開始 ({start_date})...")
    
    end_date = datetime.now().date()
    current_date = start_date
    
    success_days = 0
    
    while current_date <= end_date:
        date_str = current_date.strftime('%Y%m%d')
        date_display = current_date.strftime('%Y-%m-%d')
        
        # print(f"📥 [{date_display}] 下載中...", end="")
        
        # --- 重試機制 ---
        max_retries = 3
        success = False
        
        for attempt in range(max_retries):
            try:
                url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={date_str}&selectType=ALL&response=csv"
                time.sleep(random.uniform(3, 5))
                res = requests.get(url, timeout=15)
                
                if res.status_code == 200:
                    if len(res.text) <= 200:
                        # print(" 💤 無資料")
                        success = True
                        break

                    df = pd.read_csv(StringIO(res.text), header=1)
                    cols = df.columns.tolist()
                    
                    # --- 欄位對應 ---
                    col_id = next((c for c in cols if "證券代號" in c), None)
                    col_foreign = next((c for c in cols if "外陸資買賣超股數" in c), None)
                    if not col_foreign: col_foreign = next((c for c in cols if "外資買賣超股數" in c), None)
                    col_trust = next((c for c in cols if "投信買賣超股數" in c), None)
                    
                    # 自營商
                    col_dealer_self = next((c for c in cols if "自行買賣" in c and "買賣超" in c), None)
                    col_dealer_hedge = next((c for c in cols if "避險" in c and "買賣超" in c), None)
                    col_dealer_total = next((c for c in cols if "自營商買賣超股數" in c and "合計" not in c and "自行" not in c and "避險" not in c), None)

                    if col_id and col_foreign and col_trust:
                        updates = []
                        for _, row in df.iterrows():
                            stock_id = str(row[col_id]).replace('=', '').replace('"', '').strip()
                            if len(stock_id) > 4: continue
                            
                            foreign = clean_number(row[col_foreign])
                            trust = clean_number(row[col_trust])
                            
                            dealer = 0
                            if col_dealer_self and col_dealer_hedge:
                                dealer = clean_number(row[col_dealer_self]) + clean_number(row[col_dealer_hedge])
                            elif col_dealer_total:
                                dealer = clean_number(row[col_dealer_total])
                            else:
                                col_backup = next((c for c in cols if "自營商" in c and "合計" in c), None)
                                if col_backup: dealer = clean_number(row[col_backup])
                            
                            updates.append({
                                'stock_id': stock_id,
                                'trans_date': date_display,
                                'foreign_net_buy': foreign,
                                'trust_net_buy': trust,
                                'dealer_net_buy': dealer
                            })
                        
                        if updates:
                            with engine.begin() as conn:
                                # 🔥 V8 關鍵修改：移除 DELETE，改用 UPSERT 🔥
                                # 這樣就不會殺到 OTC 的資料了
                                stmt = text("""
                                    INSERT INTO daily_chips (stock_id, trans_date, foreign_net_buy, trust_net_buy, dealer_net_buy)
                                    VALUES (:stock_id, :trans_date, :foreign_net_buy, :trust_net_buy, :dealer_net_buy)
                                    ON CONFLICT (stock_id, trans_date) 
                                    DO UPDATE SET 
                                        foreign_net_buy = EXCLUDED.foreign_net_buy,
                                        trust_net_buy = EXCLUDED.trust_net_buy,
                                        dealer_net_buy = EXCLUDED.dealer_net_buy;
                                """)
                                conn.execute(stmt, updates)
                            
                            print(f"📥 [{date_display}] ✅ 成功 ({len(updates)} 筆)")
                            success_days += 1
                            success = True
                            break
                        else:
                            print(f"📥 [{date_display}] ⚠️ 無資料")
                            success = True
                            break
                    else:
                        print(f"📥 [{date_display}] ❌ 欄位缺失: {cols}")
                        success = True
                        break
                            
                else:
                    if res.status_code == 404:
                         success = True
                         break
            
            except Exception as e:
                print(f" ❌ 連線失敗: {e}", end="")
                if attempt < max_retries - 1:
                    time.sleep(10)
        
        if not success:
            print(f" ❌❌ 跳過 {date_display}")

        # if success_days > 0 and success_days % 30 == 0:
            # print("☕ 休息...")
            # time.sleep(10)

        current_date += timedelta(days=1)

    print("🏁 上市籌碼補完！")

if __name__ == "__main__":
    main()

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
            result = conn.execute(text("""
                SELECT MAX(trans_date) FROM daily_chips_otc 
                WHERE stock_id IN (SELECT stock_id FROM stock_info WHERE market_type = '上櫃')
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
            if val == '' or val == '---' or val == '--': return 0
            return int(val)
        return int(val)
    except:
        return 0

def main():
    print(f"🚀 [{datetime.now()}] 啟動 [上櫃 OTC] 籌碼更新 (V5 關鍵字通吃版)...")

    # A. 決定開始日期 (建議改回 2014-01-01 開始跑)
    last_date = get_db_last_date()
    if last_date:
        start_date = last_date + timedelta(days=1)
        print(f"📅 偵測到斷點，將從 {start_date} 繼續補檔...")
    else:
        # 正式開跑，從 2014 開始
        start_date = datetime(2017, 1, 1).date() 
        print(f"📅 資料庫無上櫃資料，將從頭開始 ({start_date})...")
    
    end_date = datetime.now().date()
    current_date = start_date
    
    success_days = 0
    
    while current_date <= end_date:
        roc_year = current_date.year - 1911
        date_str_roc = f"{roc_year}/{current_date.month:02d}/{current_date.day:02d}"
        date_display = current_date.strftime('%Y-%m-%d')
        
        # print(f"📥 [{date_display}] 下載中...", end="") # 減少刷頻，只印錯誤或成功
        
        try:
            url = f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=csv&se=EW&t=D&d={date_str_roc}"
            time.sleep(random.uniform(2, 4))
            res = requests.get(url, timeout=15)
            
            if res.status_code == 200:
                res.encoding = 'cp950' # 強制 Big5 解碼 (解決亂碼)
                
                raw_text = res.text
                lines = raw_text.strip().split('\n')
                
                if len(lines) < 3:
                    # print(f" 💤 無資料")
                    current_date += timedelta(days=1)
                    continue

                try:
                    # 尋找標題列
                    header_idx = -1
                    for i, line in enumerate(lines[:8]):
                        if "代號" in line:
                            header_idx = i
                            break
                    
                    if header_idx == -1:
                        # 真的找不到
                        current_date += timedelta(days=1)
                        continue

                    # 讀取 CSV
                    df = pd.read_csv(StringIO(raw_text), header=header_idx)
                    cols = df.columns.tolist()

                    # --- 🔥 V5 關鍵修改：關鍵字寬鬆匹配 (買賣超 OR 淨買) ---
                    
                    # 1. 代號
                    col_id = next((c for c in cols if "代號" in c), None)
                    
                    # 2. 外資 (找 "外資" 且 ("買賣超" 或 "淨買"))
                    col_foreign = next((c for c in cols if "外資" in c and ("買賣超" in c or "淨買" in c)), None)
                    
                    # 3. 投信 (找 "投信" 且 ("買賣超" 或 "淨買"))
                    col_trust = next((c for c in cols if "投信" in c and ("買賣超" in c or "淨買" in c)), None)
                    
                    # 4. 自營商 (自行/避險/合計)
                    # 找 "自營" + "自行" + ("買賣超" 或 "淨買")
                    col_dealer_self = next((c for c in cols if "自營" in c and "自行" in c and ("買賣超" in c or "淨買" in c)), None)
                    # 找 "自營" + "避險" + ("買賣超" 或 "淨買")
                    col_dealer_hedge = next((c for c in cols if "自營" in c and "避險" in c and ("買賣超" in c or "淨買" in c)), None)
                    
                    # 備用：總合計 (排除自行與避險)
                    col_dealer_total = next((c for c in cols if "自營" in c and ("買賣超" in c or "淨買" in c) and "自行" not in c and "避險" not in c and "合計" not in c), None)
                    # 有時候合計欄位名稱有 "合計"
                    if not col_dealer_total:
                         col_dealer_total = next((c for c in cols if "自營" in c and "合計" in c and ("買賣超" in c or "淨買" in c)), None)

                    if col_id and col_foreign:
                        updates = []
                        for _, row in df.iterrows():
                            val_id = str(row[col_id]).strip()
                            stock_id = val_id.split(' ')[0]
                            
                            if len(stock_id) > 4: continue
                            
                            foreign = clean_number(row[col_foreign])
                            trust = clean_number(row[col_trust]) if col_trust else 0
                            
                            dealer = 0
                            if col_dealer_self and col_dealer_hedge:
                                d_s = clean_number(row[col_dealer_self])
                                d_h = clean_number(row[col_dealer_hedge])
                                dealer = d_s + d_h
                            elif col_dealer_total:
                                dealer = clean_number(row[col_dealer_total])
                            
                            updates.append({
                                'stock_id': stock_id,
                                'trans_date': date_display,
                                'foreign_net_buy': foreign,
                                'trust_net_buy': trust,
                                'dealer_net_buy': dealer
                            })
                        
                        if updates:
                            with engine.begin() as conn:
                                stmt = text("""
                                    INSERT INTO daily_chips_otc (stock_id, trans_date, foreign_net_buy, trust_net_buy, dealer_net_buy)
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
                        else:
                            print(f"📥 [{date_display}] ⚠️ 無有效資料")
                    else:
                        print(f"📥 [{date_display}] ❌ 仍無法對應: {cols}")

                except Exception as e:
                    print(f"📥 [{date_display}] 💤 解析失敗: {e}")
            else:
                print(f"📥 [{date_display}] 💤 無資料")
        
        except Exception as e:
            print(f" ❌ 連線失敗: {e}")
            time.sleep(5)

        current_date += timedelta(days=1)
        
        if success_days > 0 and success_days % 20 == 0:
            time.sleep(3) # 稍微休息

    print("🏁 上櫃籌碼補完！")

if __name__ == "__main__":
    main()

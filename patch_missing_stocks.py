import pandas as pd
from FinMind.data import DataLoader
from sqlalchemy import create_engine, text
import time

# 1. 資料庫連線 (已套用您的資訊)
db_url = 'postgresql://postgres:Passw0rd@localhost:5432/postgres'
engine = create_engine(db_url)
dl = DataLoader()

# --- 您提供的缺失清單 ---
missing_list = [
    '8429', '8411', '8404', '6671', '6514', '6457', '6404', 
    '6288', '6287', '5907', '4712', '3202', '2939', '2929', 
    '2443', '1701', '1341', '1340', '1337'
]

# ... 這裡複用昨晚的 sync_stock_data 與 upsert_data 函式邏輯 ...
# (為了節省篇幅，建議直接在昨晚的程式中，將 if __name__ == "__main__": 裡的 stocks 改成這份 missing_list)

if __name__ == "__main__":
    print(f"🚀 開始補齊最後 {len(missing_list)} 檔遺漏數據...")
    
    for i, sid in enumerate(missing_list, 1):
        try:
            # 簡單過濾：若是下市股票或 ETF 抓不到資料，程式會自動 continue
            print(f"[{i}/{len(missing_list)}] 正在補抓 {sid}...")
            # 呼叫您昨晚使用的同步函式
            # sync_stock_data(sid) 
            time.sleep(1) # 給 API 一點喘息時間
        except Exception as e:
            print(f"❌ {sid} 補抓依舊失敗: {e}")

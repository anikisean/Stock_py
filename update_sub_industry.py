import pandas as pd
import yfinance as yf
from sqlalchemy import create_engine, text
import time
import random

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

# 簡易翻譯字典 (您可以自己擴充)
INDUSTRY_MAP = {
    "Semiconductors": "半導體",
    "Electrical Equipment & Parts": "電機/重電",
    "Industrial Machinery": "工業機械/機器人",
    "Communication Equipment": "網通設備",
    "Computer Hardware": "電腦硬體",
    "Electronic Components": "電子零組件",
    "Auto Parts": "汽車零組件",
    "Banks - Regional": "銀行",
    "Biotechnology": "生技",
    # ... 其他沒翻譯到的會保留英文
}

def main():
    print("🚀 開始更新細產業分類 (Sub-Industry)...")
    
    with engine.connect() as conn:
        stocks = pd.read_sql("SELECT stock_id, market_type FROM stock_info WHERE is_active = true", conn)
    
    updates = []
    
    count = 0
    for index, row in stocks.iterrows():
        stock_id = row['stock_id']
        suffix = '.TWO' if row['market_type'] == '上櫃' else '.TW'
        ticker_name = f"{stock_id}{suffix}"
        
        try:
            ticker = yf.Ticker(ticker_name)
            # 抓取 info (這裡只要抓一次就好，不用像股價天天抓)
            info = ticker.info
            
            # Yahoo 的細分類通常在 'industry' 欄位
            raw_industry = info.get('industry', None)
            
            if raw_industry:
                # 嘗試翻譯，沒有就用原文
                sub_ind = INDUSTRY_MAP.get(raw_industry, raw_industry)
                
                updates.append({
                    'stock_id': stock_id,
                    'sub_industry': sub_ind
                })
                # print(f"✅ {stock_id}: {sub_ind}")

        except Exception as e:
            pass
            
        count += 1
        if count % 20 == 0:
            print(f"   已處理 {count}/{len(stocks)}...")
            time.sleep(1)

    # 批次更新回資料庫
    if updates:
        print(f"💾 正在寫入 {len(updates)} 筆細產業資料...")
        with engine.begin() as conn:
            # 建立臨時表來加速更新
            conn.execute(text("CREATE TEMP TABLE temp_sub (stock_id VARCHAR(10), sub_industry VARCHAR(50))"))
            
            conn.execute(
                text("INSERT INTO temp_sub (stock_id, sub_industry) VALUES (:stock_id, :sub_industry)"),
                updates
            )
            
            # Update 回 stock_info
            conn.execute(text("""
                UPDATE stock_info
                SET sub_industry = t.sub_industry
                FROM temp_sub t
                WHERE stock_info.stock_id = t.stock_id
            """))
            
            conn.execute(text("DROP TABLE temp_sub"))
            
    print("🏁 細產業分類更新完成！")

if __name__ == "__main__":
    main()

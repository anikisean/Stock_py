import pandas as pd
import yfinance as yf
from sqlalchemy import create_engine, text
from datetime import datetime
import time
import random

# ==========================================
# 1. 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def main():
    print(f"🚀 [{datetime.now()}] 啟動股本補完計畫 (V4 斷點續傳版)...")

    # A. 聰明讀取清單
    # 邏輯：只撈取「股本是 NULL」或者「股本小於 100萬 (代表是舊資料)」的股票
    # 這樣就會自動跳過剛剛已經成功更新的那 1310 檔
    print("📋 掃描資料庫，尋找尚未更新的股票...", end="")
    
    sql = """
    SELECT stock_id, market_type 
    FROM stock_info 
    WHERE (total_shares IS NULL OR total_shares < 1000000)
    ORDER BY stock_id
    """
    
    with engine.connect() as conn:
        stocks_df = pd.read_sql(sql, conn)
    
    # 再次過濾 ETF (00開頭)
    stocks_df = stocks_df[~stocks_df['stock_id'].str.startswith('00')]
    # 過濾權證 (長度>4)
    stocks_df = stocks_df[stocks_df['stock_id'].str.len() <= 4]
    
    print(f" 還有 {len(stocks_df)} 檔需要補齊。")

    if len(stocks_df) == 0:
        print("🎉 恭喜！所有個股股本都已經更新完成，無需執行。")
        return

    updates = []
    success_count = 0
    fail_count = 0
    consecutive_errors = 0 # 連續錯誤計數器

    print("📥 開始請求資料 (慢速安全模式)...")
    
    for index, row in stocks_df.iterrows():
        stock_id = row['stock_id']
        market_type = row.get('market_type', '上市')
        suffix = '.TWO' if market_type == '上櫃' else '.TW'
        ticker_name = f"{stock_id}{suffix}"
        
        try:
            ticker = yf.Ticker(ticker_name)
            shares = ticker.fast_info.get('shares_outstanding')
            
            # 如果 fast_info 拿不到，試試 info
            if shares is None:
                try:
                    shares = ticker.info.get('sharesOutstanding')
                except:
                    pass

            if shares and shares > 0:
                updates.append({
                    'stock_id': stock_id, 
                    'total_shares': int(shares)
                })
                success_count += 1
                consecutive_errors = 0 # 重置錯誤計數
                print(f"   ✅ [{stock_id}] 更新成功") # 簡單印出就好
            else:
                print(f"   ⚠️ [{stock_id}] 無資料")
                fail_count += 1

            # 成功後稍微休息，避免太快
            time.sleep(0.5) 

        except Exception as e:
            error_msg = str(e)
            fail_count += 1
            consecutive_errors += 1
            print(f"   ❌ [{stock_id}] 錯誤: {error_msg}")

            # 🔥 自動冷卻機制
            # 如果錯誤訊息包含 "Too Many Requests" 或是 "429"
            if "Too Many Requests" in error_msg or "429" in error_msg or "Rate limited" in error_msg:
                wait_time = 120 + random.randint(10, 30) # 休息 2 分鐘以上
                print(f"\n❄️ 觸發流量限制！暫停 {wait_time} 秒讓 Yahoo 消氣...\n")
                time.sleep(wait_time)
                consecutive_errors = 0 # 休息完後重置
            
            # 如果連續失敗超過 10 次，也強制休息一下
            elif consecutive_errors >= 10:
                print("\n💤 連續失敗多次，暫停 30 秒...\n")
                time.sleep(30)
                consecutive_errors = 0

        # 每 50 檔存一次 (批次寫入)
        if len(updates) >= 50:
            save_to_db(updates)
            updates = []
            print(f"   💾 [存檔] 目前進度: {success_count}/{len(stocks_df)}")

    # 最後存檔
    if updates:
        save_to_db(updates)
    
    print("=" * 50)
    print(f"🏁 補完作業結束。成功: {success_count}, 失敗: {fail_count}")

def save_to_db(data_list):
    if not data_list: return
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TEMP TABLE temp_shares_v4 (stock_id VARCHAR(10), total_shares BIGINT)"))
            conn.execute(
                text("INSERT INTO temp_shares_v4 (stock_id, total_shares) VALUES (:stock_id, :total_shares)"),
                data_list
            )
            update_sql = text("""
                UPDATE stock_info
                SET total_shares = temp_shares_v4.total_shares
                FROM temp_shares_v4
                WHERE stock_info.stock_id = temp_shares_v4.stock_id
            """)
            conn.execute(update_sql)
            conn.execute(text("DROP TABLE temp_shares_v4"))
    except Exception as e:
        print(f"❌ 寫入 DB 失敗: {e}")

if __name__ == "__main__":
    main()

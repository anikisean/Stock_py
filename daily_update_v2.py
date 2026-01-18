import pandas as pd
import yfinance as yf
from sqlalchemy import create_engine, text
from datetime import timedelta, datetime
import time

# 資料庫連線設定
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def main():
    print(f"🚀 [{datetime.now()}] 開始執行每日股價更新 (UPSERT 模式)...")
    
    try:
        with engine.connect() as conn:
            # 1. 讀取 stock_info 清單
            sql_query = "SELECT stock_id, stock_name, market_type FROM stock_info WHERE is_active = true ORDER BY stock_id"
            stocks_df = pd.read_sql(sql_query, conn)
            
            for index, row in stocks_df.iterrows():
                stock_id, stock_name, market_type = row['stock_id'], row['stock_name'], row['market_type']
                suffix = '.TWO' if market_type == '上櫃' else '.TW'
                yf_ticker = f"{stock_id}{suffix}"

                try:
                    # 判斷起始日期
                    query = text(f"SELECT MAX(trans_date) FROM daily_prices WHERE stock_id = '{stock_id}'")
                    last_date = conn.execute(query).fetchone()[0]
                    start_date = (last_date + timedelta(days=1)).strftime('%Y-%m-%d') if last_date else "2015-01-01"

                    # 2. 抓取資料
                    ticker = yf.Ticker(yf_ticker)
                    df_raw = ticker.history(start=start_date, auto_adjust=False)
                    df_adj = ticker.history(start=start_date, auto_adjust=True)
                    
                    if df_raw.empty: continue
                    
                    df_raw['Adj Close'] = df_adj['Close'] if not df_adj.empty else df_raw['Close']
                    df_raw = df_raw.reset_index()
                    df_raw['Date'] = df_raw['Date'].dt.tz_localize(None)

                    # 3. 準備寫入 (UPSERT 邏輯)
                    updates = []
                    for _, d_row in df_raw.iterrows():
                        if d_row['Volume'] <= 0: continue
                        updates.append({
                            'stock_id': stock_id,
                            'trans_date': d_row['Date'].strftime('%Y-%m-%d'),
                            'open_price': float(d_row['Open']),
                            'high_price': float(d_row['High']),
                            'low_price': float(d_row['Low']),
                            'close_price': float(d_row['Close']),
                            'adj_close': float(d_row['Adj Close']),
                            'volume': int(d_row['Volume'])
                        })

                    if updates:
                        # 使用 ON CONFLICT 避免 UniqueViolation
                        upsert_sql = text("""
                            INSERT INTO daily_prices (stock_id, trans_date, open_price, high_price, low_price, close_price, adj_close, volume)
                            VALUES (:stock_id, :trans_date, :open_price, :high_price, :low_price, :close_price, :adj_close, :volume)
                            ON CONFLICT (stock_id, trans_date) 
                            DO UPDATE SET 
                                close_price = EXCLUDED.close_price,
                                adj_close = EXCLUDED.adj_close,
                                volume = EXCLUDED.volume;
                        """)
                        conn.execute(upsert_sql, updates)
                        conn.commit()
                        print(f"✅ {stock_id} {stock_name} 更新完成。")

                    time.sleep(0.3)
                except Exception as e:
                    print(f"❌ {stock_id} 失敗: {e}")

    except Exception as e:
        print(f"❌ 資料庫連線失敗: {e}")

if __name__ == "__main__":
    main()
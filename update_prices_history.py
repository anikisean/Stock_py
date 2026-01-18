import pandas as pd
import yfinance as yf
from sqlalchemy import create_engine, text
from datetime import datetime
import time
import random

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def calculate_kd(df, n=9):
    ''' 計算 KD 值 (使用常見的 9,3,3 參數) '''
    if len(df) < n: return df
    
    # 計算 RSV
    low_min = df['low_price'].rolling(window=n).min()
    high_max = df['high_price'].rolling(window=n).max()
    
    # 防呆：避免分母為 0
    rsv = 100 * (df['close_price'] - low_min) / (high_max - low_min)
    rsv = rsv.fillna(50) # 缺值補 50
    
    # 遞迴計算 K, D
    k_values = [50] # 初始值
    d_values = [50]
    
    for i in range(len(df)):
        if i < n-1: # 前 n-1 天資料不足，維持 50 或 NULL
            k_values.append(50)
            d_values.append(50)
            continue
            
        # 今天的 RSV
        curr_rsv = rsv.iloc[i]
        if pd.isna(curr_rsv): curr_rsv = 50
        
        # K = 2/3 * 昨日K + 1/3 * 今日RSV
        last_k = k_values[-1]
        k = (2/3) * last_k + (1/3) * curr_rsv
        
        # D = 2/3 * 昨日D + 1/3 * 今日K
        last_d = d_values[-1]
        d = (2/3) * last_d + (1/3) * k
        
        k_values.append(k)
        d_values.append(d)
        
    # 填回 DataFrame (注意長度修正)
    # k_values 前面多了一個初始值，要拿掉
    df['k_value'] = k_values[1:]
    df['d_value'] = d_values[1:]
    
    return df

def main():
    print(f"🚀 [{datetime.now()}] 啟動歷史股價與 KD 補檔 (從 2025-12-01 開始)...")
    
    # 設定補檔區間：往前抓 1.5 個月，確保 KD 值穩定
    start_date = "2025-12-01"
    
    # 讀取清單
    with engine.connect() as conn:
        stocks = pd.read_sql("SELECT stock_id, market_type FROM stock_info WHERE is_active = true", conn)
    
    print(f"📋 共需處理 {len(stocks)} 檔股票...")
    
    count = 0
    for index, row in stocks.iterrows():
        stock_id = row['stock_id']
        market = row['market_type']
        suffix = '.TWO' if market == '上櫃' else '.TW'
        ticker = f"{stock_id}{suffix}"
        
        try:
            # 下載歷史資料
            data = yf.download(ticker, start=start_date, progress=False, multi_level_index=False)
            
            if len(data) > 0:
                # 整理欄位
                df = data.copy()
                df = df.reset_index()
                df.columns = [c.lower() for c in df.columns] # 轉小寫
                df = df.rename(columns={
                    'date': 'trans_date', 
                    'open': 'open_price', 
                    'high': 'high_price', 
                    'low': 'low_price', 
                    'close': 'close_price'
                })
                
                # 移除時區資訊 (避免寫入 DB 報錯)
                df['trans_date'] = df['trans_date'].dt.tz_localize(None)
                
                # 計算 KD
                # 為了計算準確，我們傳入整個歷史 DataFrame
                df = calculate_kd(df)
                
                # 計算乖離率 Bias_5
                df['ma_5'] = df['close_price'].rolling(window=5).mean()
                df['bias_5'] = ((df['close_price'] - df['ma_5']) / df['ma_5']) * 100
                
                # 計算上影線
                # (最高 - 收盤) / 收盤
                # 嚴謹一點：如果收盤 > 開盤 (紅K)，上影線 = 最高 - 收盤
                # 如果收盤 < 開盤 (黑K)，上影線 = 最高 - 開盤
                # 這裡用簡單版：(High - Max(Open, Close)) / Close
                df['real_body_top'] = df[['open_price', 'close_price']].max(axis=1)
                df['upper_shadow_pct'] = ((df['high_price'] - df['real_body_top']) / df['close_price']) * 100
                
                # 準備寫入資料庫
                updates = []
                for _, r in df.iterrows():
                    # 只要補 2026-01-01 以後的就好 (前面是用來算指標的墊腳石)
                    # 或者是全寫進去也行
                    if r['trans_date'] >= pd.Timestamp("2026-01-01"):
                        updates.append({
                            'stock_id': stock_id,
                            'trans_date': r['trans_date'].date(),
                            'open_price': round(float(r['open_price']), 2),
                            'high_price': round(float(r['high_price']), 2),
                            'low_price': round(float(r['low_price']), 2),
                            'close_price': round(float(r['close_price']), 2),
                            'volume': int(r['volume']),
                            'k_value': round(float(r['k_value']), 2),
                            'd_value': round(float(r['d_value']), 2),
                            'bias_5': round(float(r['bias_5']), 2) if pd.notnull(r['bias_5']) else None,
                            'upper_shadow_pct': round(float(r['upper_shadow_pct']), 2)
                        })

                if updates:
                    with engine.begin() as conn:
                        stmt = text("""
                            INSERT INTO daily_prices (stock_id, trans_date, open_price, high_price, low_price, close_price, volume, k_value, d_value, bias_5, upper_shadow_pct)
                            VALUES (:stock_id, :trans_date, :open_price, :high_price, :low_price, :close_price, :volume, :k_value, :d_value, :bias_5, :upper_shadow_pct)
                            ON CONFLICT (stock_id, trans_date) 
                            DO UPDATE SET 
                                close_price = EXCLUDED.close_price,
                                volume = EXCLUDED.volume,
                                k_value = EXCLUDED.k_value,
                                d_value = EXCLUDED.d_value,
                                bias_5 = EXCLUDED.bias_5,
                                upper_shadow_pct = EXCLUDED.upper_shadow_pct;
                        """)
                        conn.execute(stmt, updates)
            
        except Exception as e:
            # print(f"❌ {stock_id} 失敗: {e}")
            pass

        count += 1
        if count % 50 == 0:
            print(f"   已更新 {count}/{len(stocks)} 檔股價與指標...")
            
    print("🏁 歷史股價與 KD 指標補檔完成！")

if __name__ == "__main__":
    main()

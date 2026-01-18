import yfinance as yf
import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime, timedelta

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def calculate_technical_indicators(df):
    """ 計算 MA 與 KD """
    # 1. 移動平均線 (MA)
    df['MA20'] = df['Close'].rolling(window=20).mean()
    df['MA60'] = df['Close'].rolling(window=60).mean()

    # 2. KD 指標 (9,3,3)
    # RSV = (今日收盤 - 最近9天最低) / (最近9天最高 - 最近9天最低) * 100
    df['9_High'] = df['High'].rolling(window=9).max()
    df['9_Low'] = df['Low'].rolling(window=9).min()
    df['RSV'] = (df['Close'] - df['9_Low']) / (df['9_High'] - df['9_Low']) * 100
    df['RSV'] = df['RSV'].fillna(50) # 補值防錯

    # 計算 K, D (遞迴計算，需用迴圈或特定技巧，這裡用簡單遞迴)
    k_list = []
    d_list = []
    k = 50 # 初始值
    d = 50
    
    for rsv in df['RSV']:
        k = (2/3) * k + (1/3) * rsv
        d = (2/3) * d + (1/3) * k
        k_list.append(k)
        d_list.append(d)
        
    df['K'] = k_list
    df['D'] = d_list
    return df

def update_market_index():
    print(f"🚀 [{datetime.now()}] 啟動大盤紅綠燈更新...")
    
    # 下載台股加權指數 (^TWII)
    # 抓取過去 300 天 (確保 MA60 和 KD 有足夠資料計算)
    ticker = "^TWII"
    try:
        df = yf.download(ticker, period="1y", interval="1d", progress=False)
        
        if df.empty:
            print(" ❌ 抓不到大盤資料 (yfinance 連線問題)")
            return

        # 整理欄位 (yfinance 有時會有多層 Index)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
            
        df = calculate_technical_indicators(df)
        
        # 準備寫入資料庫 (只寫入最近 30 天即可，或全寫)
        # 這裡我們覆寫最近的資料
        recent_df = df.tail(60).copy() # 取最近60筆
        
        updates = []
        for index, row in recent_df.iterrows():
            date_val = index.date()
            updates.append({
                'trade_date': date_val,
                'open_price': round(float(row['Open']), 2),
                'high_price': round(float(row['High']), 2),
                'low_price': round(float(row['Low']), 2),
                'close_price': round(float(row['Close']), 2),
                'volume': int(row['Volume']),
                'ma20': round(float(row['MA20']), 2) if not pd.isna(row['MA20']) else 0,
                'ma60': round(float(row['MA60']), 2) if not pd.isna(row['MA60']) else 0,
                'k_value': round(float(row['K']), 2),
                'd_value': round(float(row['D']), 2)
            })

        if updates:
            with engine.begin() as conn:
                stmt = text("""
                    INSERT INTO market_index_daily (trade_date, open_price, high_price, low_price, close_price, volume, ma20, ma60, k_value, d_value)
                    VALUES (:trade_date, :open_price, :high_price, :low_price, :close_price, :volume, :ma20, :ma60, :k_value, :d_value)
                    ON CONFLICT (trade_date) 
                    DO UPDATE SET 
                        close_price = EXCLUDED.close_price,
                        ma20 = EXCLUDED.ma20,
                        k_value = EXCLUDED.k_value,
                        d_value = EXCLUDED.d_value;
                """)
                conn.execute(stmt, updates)
            print(f" ✅ 大盤資料更新成功！(更新了 {len(updates)} 筆)")
            
            # === 即時分析 (顯示給您看) ===
            latest = updates[-1]
            print("\n📊 [大盤現況診斷]")
            print(f"   日期: {latest['trade_date']}")
            print(f"   收盤: {latest['close_price']}")
            print(f"   月線(MA20): {latest['ma20']}")
            print(f"   KD值: K={latest['k_value']}, D={latest['d_value']}")
            
            # 簡單判斷邏輯
            if latest['close_price'] < latest['ma20']:
                print("   ⚠️ 警示: 大盤跌破月線 -> 資金控管，嚴格篩選！")
            else:
                print("   🟢 訊號: 大盤站上月線 -> 操作可維持正常。")

    except Exception as e:
        print(f" ❌ 發生錯誤: {e}")

if __name__ == "__main__":
    update_market_index()

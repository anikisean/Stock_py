import pandas as pd
import yfinance as yf
from sqlalchemy import create_engine, text
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
import time
import random

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def main():
    print(f"🚀 [{datetime.now()}] 啟動基本面更新 V4 (含 本益比/ROE/淨值/股利)...")
    
    # 時間校正邏輯 (同前版)
    today = date.today()
    last_month_date = today - relativedelta(months=1)
    revenue_year = last_month_date.year
    revenue_month = last_month_date.month
    
    if today.month <= 3:
        financial_year = today.year - 1
        financial_quarter = 4 
    else:
        financial_year = today.year
        financial_quarter = 1

    # 讀取清單
    with engine.connect() as conn:
        stocks = pd.read_sql("SELECT stock_id, market_type FROM stock_info WHERE is_active = true", conn)

    updates_financial = []
    updates_revenue = []
    
    count = 0
    
    for index, row in stocks.iterrows():
        stock_id = row['stock_id']
        suffix = '.TWO' if row['market_type'] == '上櫃' else '.TW'
        ticker_name = f"{stock_id}{suffix}"
        
        try:
            ticker = yf.Ticker(ticker_name)
            info = ticker.info
            
            # --- 1. 抓取財報核心數據 ---
            eps = info.get('trailingEps')           # EPS
            gross_margin = info.get('grossMargins') # 毛利率
            roe = info.get('returnOnEquity')        # ROE
            book_value = info.get('bookValue')      # 每股淨值 (算 PB 用)
            dividend = info.get('dividendRate')     # 現金股利 (算殖利率用)
            
            # 簡單清洗數據
            if roe: roe = round(float(roe) * 100, 2)
            if gross_margin: gross_margin = round(float(gross_margin) * 100, 2)
            
            if eps is not None: # 至少要有 EPS 才存
                updates_financial.append({
                    'stock_id': stock_id,
                    'year': financial_year,
                    'quarter': financial_quarter,
                    'eps': float(eps),
                    'gross_margin': gross_margin,
                    'roe': roe,
                    'book_value': float(book_value) if book_value else 0,
                    'dividend': float(dividend) if dividend else 0
                })

            # --- 2. 抓取營收 YoY ---
            yoy = info.get('revenueGrowth')
            if yoy is not None:
                updates_revenue.append({
                    'stock_id': stock_id,
                    'revenue_year': revenue_year,
                    'revenue_month': revenue_month,
                    'revenue_value': 0, 'mom_pct': 0,
                    'yoy_pct': round(float(yoy) * 100, 2),
                    'trans_date': today
                })
            
        except Exception as e:
            pass # 略過錯誤
        
        count += 1
        if count % 20 == 0:
            print(f"   已處理 {count}/{len(stocks)}...")
            time.sleep(1)

        if len(updates_financial) >= 50:
            save_financials(updates_financial)
            save_revenue(updates_revenue)
            updates_financial = []
            updates_revenue = []

    if updates_financial or updates_revenue:
        save_financials(updates_financial)
        save_revenue(updates_revenue)
    
    print("🏁 基本面 (含價值指標) 更新完成！")

# 寫入函式 (新增了欄位)
def save_financials(data_list):
    if not data_list: return
    with engine.begin() as conn:
        stmt = text("""
            INSERT INTO quarterly_financials (stock_id, year, quarter, eps, gross_margin, roe, book_value, dividend)
            VALUES (:stock_id, :year, :quarter, :eps, :gross_margin, :roe, :book_value, :dividend)
            ON CONFLICT (stock_id, year, quarter) 
            DO UPDATE SET 
                eps = EXCLUDED.eps,
                gross_margin = EXCLUDED.gross_margin,
                roe = EXCLUDED.roe,
                book_value = EXCLUDED.book_value,
                dividend = EXCLUDED.dividend;
        """)
        conn.execute(stmt, data_list)

def save_revenue(data_list):
    if not data_list: return
    with engine.begin() as conn:
        stmt = text("""
            INSERT INTO monthly_revenue (stock_id, revenue_year, revenue_month, revenue_value, mom_pct, yoy_pct, trans_date)
            VALUES (:stock_id, :revenue_year, :revenue_month, :revenue_value, :mom_pct, :yoy_pct, :trans_date)
            ON CONFLICT (stock_id, revenue_year, revenue_month) 
            DO UPDATE SET yoy_pct = EXCLUDED.yoy_pct, trans_date = EXCLUDED.trans_date;
        """)
        conn.execute(stmt, data_list)

if __name__ == "__main__":
    main()

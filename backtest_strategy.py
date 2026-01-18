import pandas as pd
import matplotlib.pyplot as plt
from sqlalchemy import create_engine
import numpy as np

# 1. 資料庫連線設定 (已更新為您的連線字串)
db_url = 'postgresql://postgres:Passw0rd@localhost:5432/postgres'
engine = create_engine(db_url)

def fetch_data(stock_id):
    """從 v_master_analysis 抓取完整歷史數據"""
    print(f"正在從資料庫讀取 {stock_id} 歷史資料...")
    query = f"""
    SELECT "交易日", "股票代號", "現價", "訊號KD", "營收年增率", "EPS"
    FROM v_master_analysis
    WHERE "股票代號" = '{stock_id}'
    ORDER BY "交易日" ASC;
    """
    df = pd.read_sql(query, engine)
    df['交易日'] = pd.to_datetime(df['交易日'])
    return df

def run_backtest(df):
    """執行 基本面 + 技術面 雙重濾網策略"""
    initial_capital = 1_000_000  # 100萬本金
    cash = initial_capital
    position = 0
    
    equity_curve = []
    trade_log = []

    for index, row in df.iterrows():
        price = row['現價']
        signal_kd = row['訊號KD']
        revenue_yoy = row['營收年增率']
        date = row['交易日']

        # --- 進場邏輯: KD黃金交叉 + 營收年增 > 10% (核心策略) ---
        if position == 0:
            # 確保營收年增率不是空值且大於 10%
            if signal_kd == '黃金交叉' and revenue_yoy is not None and revenue_yoy > 10:
                # 全倉買入 (計算可買股數，含手續費 0.1425%)
                shares_to_buy = int(cash // (price * 1.001425)) 
                if shares_to_buy > 0:
                    cost = shares_to_buy * price * 1.001425
                    cash -= cost
                    position = shares_to_buy
                    trade_log.append({
                        'date': date.date(),
                        'action': '買進',
                        'price': price,
                        'reason': f'KD金叉 + 營收YoY:{revenue_yoy:.1f}%'
                    })

        # --- 出場邏輯: KD死亡交叉 ---
        elif position > 0:
            if signal_kd == '死亡交叉':
                # 全倉賣出 (扣手續費 0.1425% 與 證交稅 0.3%)
                revenue = position * price * (1 - 0.001425 - 0.003) 
                cash += revenue
                trade_log.append({
                    'date': date.date(),
                    'action': '賣出',
                    'price': price,
                    'total_cash': int(cash)
                })
                position = 0
        
        # 計算每日資產價值
        current_equity = cash + (position * price if position > 0 else 0)
        equity_curve.append({'Date': date, 'Equity': current_equity})

    return pd.DataFrame(equity_curve), trade_log

if __name__ == "__main__":
    sid = '2330'
    df = fetch_data(sid)
    
    if df.empty:
        print("❌ 資料庫中查無資料，請確認 View 邏輯或資料是否已匯入。")
    else:
        print(f"✅ 成功讀取 {len(df)} 筆交易日數據。")
        result_df, logs = run_backtest(df)
        
        # --- 顯示交易日誌 ---
        print("\n" + "="*50)
        print(f"📋 {sid} 策略交易日誌 (基本面+技術面)")
        print("="*50)
        for log in logs:
            if log['action'] == '買進':
                print(f"🟢 {log['date']} | {log['action']} | 價格: {log['price']} | 原因: {log['reason']}")
            else:
                print(f"🔴 {log['date']} | {log['action']} | 價格: {log['price']} | 剩餘現金: {log['total_cash']}")
        
        # --- 計算績效指標 ---
        final_equity = result_df.iloc[-1]['Equity']
        total_return = (final_equity - 1_000_000) / 1_000_000 * 100
        
        # 計算買入持有(Buy & Hold)績效作為對照組
        first_price = df.iloc[0]['現價']
        last_price = df.iloc[-1]['現價']
        bh_return = (last_price - first_price) / first_price * 100

        print("\n" + "="*50)
        print(f"💰 最終總資產: {int(final_equity)} TWD")
        print(f"📈 策略總報酬率: {total_return:.2f}%")
        print(f"📊 買入持有對照: {bh_return:.2f}%")
        print("="*50)

        # --- 繪製資產曲線圖 ---
        
        result_df.set_index('Date', inplace=True)
        plt.figure(figsize=(12, 6))
        plt.plot(result_df['Equity'], label='Strategy: KD + Revenue YoY > 10%', color='blue')
        plt.axhline(y=1_000_000, color='red', linestyle='--', label='Initial Capital')
        plt.title(f'{sid} Quantitative Strategy Backtest (10-Year History)')
        plt.xlabel('Date')
        plt.ylabel('Equity (TWD)')
        plt.legend()
        plt.grid(True)
        plt.show()

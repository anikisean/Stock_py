import requests
from bs4 import BeautifulSoup
import pandas as pd
from sqlalchemy import create_engine, text
import time
import random
import re
import urllib.parse  # 用來把中文轉成網址編碼 (%E5%...)

# ==========================================
# 1. 大師您的「黃金題材清單」
# ==========================================
THEME_LIST = [
    "蘋果200大供應商", "MOSFET", "AI理財機器人", "Sharp", "Google Pixel", "米其林摘星", 
    "夏日飲料", "無人商店", "跨國連鎖餐飲", "AirPods", "VR虛擬實境", "汽車電子", 
    "台幣升值", "中國台商汽車組件", "智慧音箱", "Apple watch", "AI人工智慧", "空污", 
    "Apple Pay", "紡織機能運動", "再生循環", "銀髮商機", "Tesla", "雙十一", "3D感測", 
    "日圓貶值", "互聯網+", "三星", "第三方支付", "iPhone", "一帶一路", "車聯網", 
    "3D列印", "補教/民辦教育", "新掛牌", "Apple iTV", "小米", "Nike", "雲伺服器", 
    "Amazon Go應用技術", "iPad", "電競產業", "空污防治", "行動支付", "台資在中國高獲利", 
    "折疊手機", "人民幣升值", "歐元貶值", "台積電", "無人機", "聯發科", "WiFi 6", 
    "Mini LED", "FinTech", "網紅經濟", "水資源", "日圓升值", "矽智財(IP)", "OPPO", 
    "都更", "ADAS", "國防自主", "Intel", "眼球商機", "風力發電/離岸風電", "醫療呼吸器", 
    "宅經濟", "功率半導體", "大數據2.0", "HomePod", "無線充電", "任天堂Switch", "智慧家庭", 
    "防疫", "博弈觀光", "5G", "Toyota", "穿戴裝置", "丹麥沃旭", "華為", "半導體設備", 
    "衛星/低軌衛星", "體育/運動產業", "智慧汽車", "電子商務", "海外掛牌", "嬰幼兒相關", 
    "比特幣挖礦", "機器人/智慧機械", "工業4.0", "電動車/油電車", "通膨", "航空/航太", 
    "環保綠能材料", "智慧城市", "植物工廠", "雲端產業", "PlayStation 5", "物聯網", 
    "智慧醫療", "人臉辨識"
]

# ==========================================
# 資料庫連線
# ==========================================
DB_URL = 'postgresql+psycopg2://postgres:Passw0rd@127.0.0.1:5432/postgres'
engine = create_engine(DB_URL)

def crawl_yahoo_direct(theme_name):
    # 1. 網址組裝 (直球對決)
    # category = 中文名稱 (轉編碼)
    # categoryLabel = 固定填 "概念股"
    
    encoded_name = urllib.parse.quote(theme_name)
    encoded_label = urllib.parse.quote("概念股")
    
    url = f"https://tw.stock.yahoo.com/class-quote?category={encoded_name}&categoryLabel={encoded_label}"
    
    print(f"   🔗 正在連線: {theme_name} ...", end="")
    # print(f" (URL: {url})") # Debug用
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://tw.stock.yahoo.com/'
    }
    
    stocks = []
    try:
        res = requests.get(url, headers=headers, timeout=10)
        
        # 檢查 404
        if res.status_code != 200:
            print(f" ❌ HTTP {res.status_code}")
            return []

        soup = BeautifulSoup(res.text, 'html.parser')
        
        # 2. 萬用特徵搜尋 (不管 Class 怎麼變，抓股票代號連結)
        links = soup.find_all('a', href=True)
        seen_ids = set() 

        for link in links:
            href = link['href']
            # 特徵：包含 /quote/ 且結尾是 .TW 或 .TWO
            if '/quote/' in href and ('.TW' in href or '.TWO' in href):
                match = re.search(r'/quote/(\d{4})\.(TW|TWO)', href)
                if match:
                    stock_id = match.group(1)
                    if stock_id not in seen_ids:
                        stocks.append({
                            'stock_id': stock_id,
                            'theme_name': theme_name,
                            'source': 'Yahoo'
                        })
                        seen_ids.add(stock_id)
        
        if len(stocks) > 0:
            print(f" ✅ 抓到 {len(stocks)} 支")
        else:
            # 有時候網頁是空的，可能是該名稱在Yahoo真的沒有資料，或是被轉址
            print(" ⚠️ 網頁正常但無資料 (可能名稱有些微差異)")
            
        return stocks

    except Exception as e:
        print(f" ❌ 程式錯誤: {e}")
        return []

def save_to_db(data_list):
    if not data_list: return
    try:
        with engine.begin() as conn:
            stmt = text("""
                INSERT INTO stock_themes (stock_id, theme_name, source, updated_at)
                VALUES (:stock_id, :theme_name, :source, CURRENT_DATE)
                ON CONFLICT (stock_id, theme_name) 
                DO NOTHING;
            """)
            conn.execute(stmt, data_list)
    except Exception as e:
        print(f"      ❌ DB 寫入失敗: {e}")

def main():
    print("🚀 啟動 V8 直球填空爬蟲...")
    print(f"📋 清單共 {len(THEME_LIST)} 個題材")
    
    for theme in THEME_LIST:
        stock_list = crawl_yahoo_direct(theme)
        save_to_db(stock_list)
        # 禮貌性延遲 (重要！量大容易被鎖)
        time.sleep(random.uniform(1.0, 2.5))

    print("🏁 全部完成！")

if __name__ == "__main__":
    main()

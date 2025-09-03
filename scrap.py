import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import re
from urllib.parse import urljoin

class DoostihaaScraper:
    def __init__(self):
        self.base_url = "https://www.doostihaa.com"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.movies_data = []

    def get_page_content(self, url):
        """Sayfa içeriğini çeker"""
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            return BeautifulSoup(response.content, 'html.parser')
        except Exception as e:
            print(f"Sayfa yüklenirken hata: {url} - {e}")
            return None

    def extract_title_from_link(self, link_element):
        """Link elementinden film/dizi adını çıkarır"""
        if not link_element:
            return ""
        
        # Link text'ini al
        link_text = link_element.get_text(strip=True)
        
        # HTML tag'lerini temizle
        clean_text = re.sub(r'<[^>]+>', '', link_text)
        
        # "دانلود" ile başlayan kısmı çıkar
        clean_text = re.sub(r'^دانلود\s+(انیمیشن|فیلم|سریال|دوبله|زیرنویس)\s+', '', clean_text)
        
        # Yıl bilgisini çıkar (2025, 2024 gibi)
        clean_text = re.sub(r'\s+\d{4}$', '', clean_text)
        
        # Sadece Latin karakterli kısmı al (Farsça kısmı çıkar)
        # Farsça karakterler: \u0600-\u06FF, \u0750-\u077F, \u08A0-\u08FF, \uFB50-\uFDFF, \uFE70-\uFEFF
        latin_part = re.search(r'[a-zA-Z0-9\s\-\.\&\(\)]+', clean_text)
        if latin_part:
            clean_text = latin_part.group(0).strip()
        
        # Fazla boşlukları temizle
        clean_text = re.sub(r'\s+', ' ', clean_text).strip()
        
        return clean_text

    def extract_genre_and_year(self, text):
        """Genre ve yayın yılını çıkarır"""
        genre = ""
        year = ""
        
        # Genre kısmını bul (ژانر: dan sonra | dan önce)
        genre_match = re.search(r'ژانر:\s*([^|]+)', text)
        if genre_match:
            genre = genre_match.group(1).strip()
            # HTML tag'lerini temizle
            genre = re.sub(r'<[^>]+>', '', genre)
            # Fazla boşlukları temizle
            genre = re.sub(r'\s+', ' ', genre).strip()
        
        # Yıl kısmını bul (انتشار: dan sonra)
        year_match = re.search(r'انتشار:\s*(\d{4})', text)
        if year_match:
            year = year_match.group(1)
        
        return genre, year

    def extract_episodes(self, text):
        """Bölüm sayısını çıkarır (sadece diziler için)"""
        episodes_match = re.search(r'تعداد قسمت‌‌:\s*(\d+)', text)
        if episodes_match:
            return episodes_match.group(1)
        return ""

    def extract_duration(self, text):
        """Süre bilgisini çıkarır (sadece filmler için)"""
        # Farklı duration pattern'lerini kontrol et
        duration_patterns = [
            r'مدت‌زمان:\s*(\d+)\s*دقیقه',  # مدت‌زمان: 143 دقیقه
            r'زمان:\s*(\d+)\s*دقیقه',      # زمان: 78 دقیقه
            r'(\d+)\s*دقیقه',              # 143 دقیقه
        ]
        
        for pattern in duration_patterns:
            duration_match = re.search(pattern, text)
            if duration_match:
                return duration_match.group(1)
        
        return ""

    def extract_rating(self, text):
        """Puan bilgisini çıkarır"""
        # Farklı puan formatlarını kontrol et
        rating_patterns = [
            r'امتیاز:\s*([\d,\.]+)\s*از\s*10',  # امتیاز: 6.7 از 10
            r'امتیاز:\s*([\d,\.]+)',  # امتیاز: 6.7
            r'([\d,\.]+)\s*از\s*10',  # 6.7 از 10
            r'([\d,\.]+)\s*دقیقه',  # Duration'dan önceki sayı
        ]
        
        for pattern in rating_patterns:
            match = re.search(pattern, text)
            if match:
                rating = match.group(1).replace(',', '.')
                try:
                    # Sadece geçerli puan aralığındaki değerleri al
                    rating_float = float(rating)
                    if 0 <= rating_float <= 10:
                        return rating
                except ValueError:
                    continue
        
        return ""

    def extract_description(self, text):
        """Açıklama metnini çıkarır"""
        # Farklı description pattern'lerini kontrol et
        desc_patterns = [
            r'خلاصه داستان:</strong></span><br>\s*(.+?)(?=<p|$)',  # Orijinal pattern
            r'خلاصه داستان:</strong></span><br>\s*(.+)',         # Basit pattern
            r'خلاصه داستان:</strong></span><br>\s*(.+?)(?=</p>)', # </p> tag'ine kadar
        ]
        
        for pattern in desc_patterns:
            desc_match = re.search(pattern, text, re.DOTALL)
            if desc_match:
                description = desc_match.group(1).strip()
                # HTML tag'lerini temizle
                description = re.sub(r'<[^>]+>', '', description)
                # Fazla boşlukları temizle
                description = re.sub(r'\s+', ' ', description).strip()
                # Eğer description boş değilse döndür
                if description:
                    return description
        
        return ""

    def parse_article(self, article):
        """Tek bir article elementini parse eder"""
        try:
            # Title bilgisini çıkar
            title_link = article.find('a', href=True)
            title = self.extract_title_from_link(title_link)
            
            if not title:
                return None
            
            # Tüm metni al
            full_text = str(article)
            
            # Genre ve yıl bilgilerini çıkar
            genre, year = self.extract_genre_and_year(full_text)
            
            # Bölüm sayısını çıkar (dizi ise)
            episodes = self.extract_episodes(full_text)
            
            # Süre bilgisini çıkar (film ise)
            duration = self.extract_duration(full_text)
            
            # Puan bilgisini çıkar
            rating = self.extract_rating(full_text)
            
            # Açıklama bilgisini çıkar
            description = self.extract_description(full_text)
            
            # Type belirle (dizi mi film mi)
            content_type = "Dizi" if episodes else "Film"
            
            return {
                'Title': title,
                'Type': content_type,
                'Genre': genre,
                'ReleaseDate': year,
                'Episodes': episodes,
                'Duration': duration,
                'Rating': rating,
                'Description': description
            }
            
        except Exception as e:
            print(f"Article parse edilirken hata: {e}")
            return None

    def scrape_page(self, page_num):
        """Tek bir sayfayı scrape eder"""
        url = f"{self.base_url}/page/{page_num}"
        print(f"Sayfa {page_num} scrape ediliyor: {url}")
        
        soup = self.get_page_content(url)
        if not soup:
            return []
        
        # Tüm article elementlerini bul
        articles = soup.find_all('article', class_='postsd')
        print(f"Sayfa {page_num}'da {len(articles)} adet içerik bulundu")
        
        page_data = []
        for article in articles:
            data = self.parse_article(article)
            if data:
                page_data.append(data)
        
        return page_data

    def scrape_all_pages(self, start_page=1, end_page=10):
        """Belirtilen sayfa aralığını scrape eder"""
        print(f"Sayfa {start_page} ile {end_page} arası scrape ediliyor...")
        
        for page_num in range(start_page, end_page + 1):
            try:
                page_data = self.scrape_page(page_num)
                self.movies_data.extend(page_data)
                
                # Anti-bot koruması için bekle
                time.sleep(2)
                
            except Exception as e:
                print(f"Sayfa {page_num} scrape edilirken hata: {e}")
                continue
        
        print(f"Toplam {len(self.movies_data)} adet içerik scrape edildi")

    def save_to_excel(self, filename="doostihaa_movies.xlsx"):
        """Verileri Excel dosyasına kaydeder"""
        if not self.movies_data:
            print("Kaydedilecek veri bulunamadı!")
            return
        
        df = pd.DataFrame(self.movies_data)
        
        # Excel'e yaz
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Movies', index=False)
        
        print(f"Veriler {filename} dosyasına kaydedildi")
        print(f"Toplam {len(self.movies_data)} adet kayıt")

def main():
    scraper = DoostihaaScraper()
    
    # 1-10 arası sayfaları scrape et
    scraper.scrape_all_pages(1, 10)
    
    # Excel'e kaydet
    scraper.save_to_excel()

if __name__ == "__main__":
    main()

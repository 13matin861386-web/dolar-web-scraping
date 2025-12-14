import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs, urlencode
import re
import time
import sys
import json

BASE_URL = "https://www.tgju.org/profile/price_dollar_rl/history"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; tgju-scraper/1.0)"}
SLEEP_BETWEEN = 0.8 

session = requests.Session()
session.headers.update(HEADERS)

def fetch(url):
    try:
        r = session.get(url, timeout=15)
        r.raise_for_status()
        return r
    except Exception as e:
        print(f"⚠️ خطا در درخواست {url}: {e}", file=sys.stderr)
        return None

def parse_table_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if not table:
        return None

    
    header_row = table.find("tr")
    headers = []
    if header_row:
        for th in header_row.find_all("th"):
            colspan = int(th.get("colspan", 1))
            headers.extend([th.get_text(strip=True)]*colspan)

    
    rows = []
    for tr in table.find_all("tr")[1:]:
        cols = []
        for td in tr.find_all("td"):
            colspan = int(td.get("colspan",1))
            cols.extend([td.get_text(strip=True)]*colspan)
        if cols:
            rows.append(cols)

    
    if headers:
        return [headers] + rows
    else:
        return rows if rows else None

def pretty_print(rows):
    if not rows:
        print("هیچ ردیفی پیدا نشد.")
        return
    col_count = max(len(r) for r in rows)
    col_widths = [0]*col_count
    for r in rows:
        for i, c in enumerate(r):
            col_widths[i] = max(col_widths[i], len(c))
    for r in rows:
        line = " | ".join((r[i] if i < len(r) else "").ljust(col_widths[i]) for i in range(col_count))
        print(line)
    print("-" * (sum(col_widths) + 3*(col_count-1)))

def find_next_link(soup, current_url):
    
    a = soup.find('a', attrs={'rel':'next'})
    if a and a.get('href'):
        return urljoin(current_url, a['href'])

    for text_candidate in ['بعدی', 'بعدتر', 'Next', 'next', '›', '»']:
        a = soup.find('a', string=lambda s: s and text_candidate in s)
        if a and a.get('href'):
            return urljoin(current_url, a['href'])
    
    a = soup.find('a', href=re.compile(r"page=\d+"))
    if a and a.get('href'):
        return urljoin(current_url, a['href'])
    return None

def try_find_chart_or_api_urls(html, base):
    found = set()
    for m in re.finditer(r'(["\'])(/(?:chart|api|chart_data|data)[^"\']+)\1', html, flags=re.IGNORECASE):
        cand = m.group(2)
        found.add(urljoin(base, cand))
    for m in re.finditer(r'(https?://[^"\']+(?:/chart|/api)[^"\']+)', html, flags=re.IGNORECASE):
        found.add(m.group(1))
    return list(found)

def try_fetch_json(url):
    r = fetch(url)
    if not r:
        return None
    ctype = r.headers.get('Content-Type','')
    if 'application/json' in ctype or r.text.strip().startswith('{') or r.text.strip().startswith('['):
        try:
            return r.json()
        except:
            try:
                return json.loads(r.text)
            except:
                return None
    return None

def html_pagination_mode():
    url = BASE_URL
    page_no = 1
    seen_pages = set()

    while url and url not in seen_pages:
        print(f"\n\n=== صفحه {page_no} — {url} ===\n")
        seen_pages.add(url)
        r = fetch(url)
        if not r:
            break
        html = r.text
        soup = BeautifulSoup(html, "html.parser")

        
        rows = parse_table_from_html(html)
        if rows:
            pretty_print(rows)
        else:
            print("جدول در HTML پیدا نشد. ممکن است داده‌ها با JS لود شوند.")

        
        candidates = try_find_chart_or_api_urls(html, url)
        if candidates:
            print("\n(⚡ منابع JSON/chart پیدا شد — تلاش برای خواندن آنها...)\n")
            for cand in candidates:
                print("->", cand)
                j = try_fetch_json(cand)
                if j is not None:
                    print("✅ JSON دریافت شد — نمونه خروجی (کوتاه):")
                    try:
                        print(json.dumps(j if isinstance(j,(list,dict)) else {"value": j}, ensure_ascii=False)[:400])
                    except:
                        print(str(j)[:400])
                else:
                    print("— پاسخ JSON/قابل خواندن نبود")

        
        next_link = find_next_link(soup, url)
        if not next_link:
            parsed = urlparse(url)
            qs = parse_qs(parsed.query)
            if 'page' in qs:
                try:
                    cur = int(qs.get('page',[1])[0])
                except:
                    cur = page_no
                nxt_qs = qs.copy()
                nxt_qs['page'] = [str(cur+1)]
                new_query = urlencode({k:v[0] for k,v in nxt_qs.items()})
                next_link = parsed._replace(query=new_query).geturl()
            else:
                next_link = urljoin(url, '?page=%d' % (page_no+1))

        
        r2 = fetch(next_link)
        if not r2 or r2.text.strip() == html.strip() or next_link in seen_pages:
            print("دیگر صفحهٔ جدیدی پیدا نشد یا صفحه تکراری شد — خاتمه.")
            break

        url = next_link
        page_no += 1
        time.sleep(SLEEP_BETWEEN)

def main():
    print("شروع اسکریپت — تلاش برای حالت HTML/API ...\n")
    html_pagination_mode()
    print("\nاگر فقط چند صفحه دریافت شد و سایت با JS داده‌ها را بارگذاری می‌کند،\nنسخه Selenium توصیه می‌شود.\n")

if __name__ == "__main__":
    main()

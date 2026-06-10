import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = await page.new_page()
        url = "https://www.kalibrr.com/id-ID/home/te/Backend-Developer"
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until="networkidle", timeout=60000)
        await page.wait_for_selector('a[itemprop="name"]', timeout=15000)
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")
        
        job_links = soup.find_all("a", itemprop="name")
        print(f"Found {len(job_links)} job links")
        
        if job_links:
            first_link = job_links[0]
            print(f"First job link text: {first_link.get_text().strip()}")
            print(f"First job link href: {first_link.get('href')}")
            
            # Walk parents to see card structure
            parent = first_link
            for i in range(1, 8):
                parent = parent.parent
                if parent:
                    print(f"\n--- PARENT LEVEL {i} ({parent.name}, class={parent.get('class')}) ---")
                    # Check if there is any company link
                    company_links = parent.find_all("a", href=lambda h: h and "/c/" in h)
                    if company_links:
                        print(f"Found company links inside parent level {i}:")
                        for cl in company_links:
                            print(f"  - text: {cl.get_text().strip()}, href: {cl.get('href')}, class: {cl.get('class')}")
                    else:
                        print(f"No company links found in parent level {i}")
                        
                    # Let's print some inner text
                    text_preview = parent.get_text().strip()[:200].replace('\n', ' ')
                    print(f"Text preview: {text_preview}")
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())

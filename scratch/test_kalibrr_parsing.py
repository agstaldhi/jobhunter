from bs4 import BeautifulSoup

def test_kalibrr_parsing():
    print("Testing Kalibrr company name parsing & title filtering...")
    
    # Mock HTML representing a Kalibrr job listing card with data-cy and a[href*="/c/"]
    html_cy = """
    <div class="css-1otdiuc k-font-dm-sans">
        <a itemprop="name" href="/id-ID/c/pgi-data/jobs/268297/backend-java-developer-4">Backend Java Developer</a>
        <span data-cy="company_name">PGI Data Cy</span>
    </div>
    """
    
    html_c = """
    <div class="css-1otdiuc k-font-dm-sans">
        <a itemprop="name" href="/id-ID/c/pgi-data/jobs/268297/backend-java-developer-4">Backend Java Developer</a>
        <a href="/id-ID/c/pgi-data">PGI Data Href</a>
    </div>
    """
    
    def extract_company(html_str):
        soup = BeautifulSoup(html_str, "html.parser")
        link_elem = soup.find("a", itemprop="name")
        card = link_elem.find_parent("div", class_=lambda c: c and ('css-1otdiuc' in c or 'k-font-dm-sans' in c))
        company = "Unknown Company"
        if card:
            company_elem = card.select_one('span[data-cy="company_name"]')
            if not company_elem:
                company_elem = card.select_one('a[href*="/c/"]')
                if company_elem and company_elem.get('href') == link_elem.get('href'):
                    company_elem = None
                    
            if not company_elem:
                for a_elem in card.find_all("a", href=lambda h: h and "/c/" in h):
                    if a_elem.get('href') == link_elem.get('href'):
                        continue
                    text_val = a_elem.get_text().strip()
                    if text_val:
                        company_elem = a_elem
                        break
            if not company_elem:
                for a_elem in card.find_all("a", class_=lambda c: c and 'k-text-subdued' in c):
                    if a_elem.get('href') == link_elem.get('href'):
                        continue
                    text_val = a_elem.get_text().strip()
                    if text_val:
                        company_elem = a_elem
                        break
            if company_elem:
                company = company_elem.get_text().strip()
        return company

    comp_cy = extract_company(html_cy)
    comp_c = extract_company(html_c)
    
    print(f"Extracted Cy: '{comp_cy}' (Should be 'PGI Data Cy')")
    print(f"Extracted Href: '{comp_c}' (Should be 'PGI Data Href')")
    
    # Test title filtering
    def should_skip(title):
        if len(title) < 5:
            return True
        if any(term in title.lower() for term in ["view post", "apply", "detail", "selengkapnya", "lihat lowongan"]):
            return True
        return False
        
    skip1 = should_skip("Apply")
    skip2 = should_skip("Web")
    skip3 = should_skip("Backend Developer")
    skip4 = should_skip("View Post Details")
    
    print(f"Skip 'Apply'? {skip1} (Should be True)")
    print(f"Skip 'Web'? {skip2} (Should be True)")
    print(f"Skip 'Backend Developer'? {skip3} (Should be False)")
    print(f"Skip 'View Post Details'? {skip4} (Should be True)")
    
    success = (comp_cy == "PGI Data Cy" and comp_c == "PGI Data Href" and 
               skip1 and skip2 and not skip3 and skip4)
               
    if success:
        print("SUCCESS: Company name extraction and title filtering work perfectly!")
    else:
        print("FAILURE: Validation failed.")

if __name__ == "__main__":
    test_kalibrr_parsing()

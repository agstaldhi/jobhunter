from src.scrapers.career_pages.generic import GenericCareerPageScraper

def test_inheritance():
    print("Testing GenericCareerPageScraper inheritance of _infer_salary...")
    
    # Mock config
    config = {
        'search': {
            'positions': [],
            'locations_indonesia': ['Kediri']
        }
    }
    
    # Instantiate scraper
    scraper = GenericCareerPageScraper(config)
    
    # 1. Test standard IDR format
    text1 = "Gaji yang ditawarkan adalah Rp 6.000.000 - Rp 9.000.000 per bulan."
    salary1 = scraper._infer_salary(text1)
    print(f"Text: '{text1}'")
    print(f"Inferred: '{salary1}' (Should be 'Rp 6.000.000 - Rp 9.000.000')")
    
    # 2. Test short Indonesian format
    text2 = "Take home pay 8jt - 10jt"
    salary2 = scraper._infer_salary(text2)
    print(f"Text: '{text2}'")
    print(f"Inferred: '{salary2}' (Should be '8jt - 10jt')")
    
    if salary1 == 'Rp 6.000.000 - Rp 9.000.000' and salary2 == '8jt - 10jt':
        print("\nSUCCESS: _infer_salary inheritance works perfectly!")
    else:
        print("\nFAILURE: _infer_salary inheritance failed or returned incorrect values.")

if __name__ == "__main__":
    test_inheritance()

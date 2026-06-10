import re
import glob
from collections import Counter

def analyze_logs():
    log_files = glob.glob("logs/*.log")
    print(f"Found log files: {log_files}")
    
    all_errors = []
    all_warnings = []
    scraper_runs = Counter()
    scraper_successes = Counter()
    scraper_errors = Counter()
    
    jobs_evaluated = 0
    jobs_passed_filter = 0
    jobs_passed_ai = 0
    jobs_skipped_duplicate = 0
    jobs_skipped_keywords = 0
    jobs_skipped_ai = 0
    jobs_skipped_work_type = 0
    jobs_skipped_education = 0
    
    ollama_success = 0
    ollama_failed = 0
    
    for log_path in log_files:
        print(f"\nAnalyzing {log_path}...")
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                # 1. Parse errors & warnings
                if " | ERROR    | " in line:
                    all_errors.append(line.strip())
                    # Extract scraper name if available
                    match = re.search(r"src\.scrapers\.(\w+)\.(\w+)", line)
                    if match:
                        scraper_errors[match.group(2)] += 1
                elif " | WARNING  | " in line:
                    all_warnings.append(line.strip())
                
                # 2. Track scrapers starting and completing
                if "Starting scraping on" in line:
                    match = re.search(r"Starting scraping on (\w+)", line)
                    if match:
                        scraper_runs[match.group(1)] += 1
                if "successfully scraped" in line:
                    match = re.search(r"(\w+) successfully scraped", line)
                    if match:
                        scraper_successes[match.group(1)] += 1
                
                # 3. Track job evaluation flow
                if "Evaluating job:" in line:
                    jobs_evaluated += 1
                if "Lolos Filter" in line:
                    jobs_passed_filter += 1
                if "Lolos AI:" in line or "SUKSES! Lowongan berhasil direkam" in line:
                    # Note: Lolos AI might be counted separately
                    if "Lolos AI:" in line:
                        jobs_passed_ai += 1
                
                # Skips
                if "Skip: Duplicate job" in line or "Skip: Lowongan duplikat" in line:
                    jobs_skipped_duplicate += 1
                if "Skip: Keywords did not match" in line or "Skip: Tidak cocok dengan kata kunci filter" in line:
                    jobs_skipped_keywords += 1
                if "Skip: AI match score" in line or "below threshold" in line:
                    jobs_skipped_ai += 1
                if "Skip: Tipe kerja" in line or "work/contract type" in line:
                    jobs_skipped_work_type += 1
                if "Skip: Pendidikan minimum" in line or "Education minimum" in line:
                    jobs_skipped_education += 1
                
                # Ollama scoring
                if "Calculated match score:" in line:
                    ollama_success += 1
                if "Failed to score job match" in line:
                    ollama_failed += 1
                    
    print("\n" + "="*50)
    print("LOG ANALYSIS RESULTS")
    print("="*50)
    print(f"Total Errors Found: {len(all_errors)}")
    print(f"Total Warnings Found: {len(all_warnings)}")
    
    print("\n--- Error Breakdown by Scraper/Module ---")
    for mod, count in scraper_errors.items():
        print(f" - {mod}: {count} errors")
        
    print("\n--- Unique Error Samples (up to 5) ---")
    unique_errors = list(set([re.sub(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| ', '', err) for err in all_errors]))
    for err in unique_errors[:5]:
        print(f" - {err}")
        
    print("\n--- Unique Warning Samples (up to 5) ---")
    unique_warns = list(set([re.sub(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| ', '', warn) for warn in all_warnings]))
    for warn in unique_warns[:5]:
        print(f" - {warn}")
        
    print("\n--- Scraper Run Stats ---")
    for scraper in scraper_runs:
        runs = scraper_runs[scraper]
        succs = scraper_successes[scraper]
        errs = scraper_errors.get(scraper.lower().replace("scraper", ""), 0)
        print(f" - {scraper}: Started {runs} times, Successfully Scraped {succs} times (Errors logged: {errs})")
        
    print("\n--- Job Processing & Filtering Stats ---")
    print(f"Total Jobs Evaluated: {jobs_evaluated}")
    print(f" - Skip: Duplicate: {jobs_skipped_duplicate}")
    print(f" - Skip: Keywords: {jobs_skipped_keywords}")
    print(f" - Skip: Work Type: {jobs_skipped_work_type}")
    print(f" - Skip: Education: {jobs_skipped_education}")
    print(f" - Passed Filters: {jobs_passed_filter}")
    print(f" - Passed AI Match: {jobs_passed_ai}")
    print(f" - Skip: AI Score Too Low: {jobs_skipped_ai}")
    
    print("\n--- Ollama AI Integration ---")
    print(f"Successful Ollama Evaluations: {ollama_success}")
    print(f"Failed Ollama Evaluations: {ollama_failed}")
    if ollama_success + ollama_failed > 0:
        print(f"Ollama Failure Rate: {ollama_failed / (ollama_success + ollama_failed) * 100:.2f}%")

if __name__ == "__main__":
    analyze_logs()

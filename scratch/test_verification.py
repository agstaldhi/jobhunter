import os
import sys
from src.scrapers.base import JobListing
from src.processors.filter import FilterEngine
from src.processors.deduplicator import Deduplicator
from src.utils.config_loader import load_config

def test_filtering():
    print("Testing FilterEngine modifications...")
    
    # 1. Load config
    config = load_config()
    
    # Modify search configuration in memory for testing
    config['search']['positions'] = ["Web Developer"]
    config['search']['keywords_include'] = ["react", "javascript", "python"]
    config['search']['keywords_exclude'] = ["senior", "lead"]
    
    config['search']['work_arrangements'] = {
        'international': {'allowed': ['remote']},
        'indonesia': {'allowed': ['onsite', 'hybrid', 'remote']}
    }
    
    config['search']['employment_types'] = {
        'international': {'allowed': ['freelance', 'part-time', 'full-time']},
        'indonesia': {'allowed': ['penuh waktu', 'kontrak', 'part time']}
    }
    
    # Mock Deduplicator
    class DummyDeduplicator(Deduplicator):
        def __init__(self):
            pass
        def is_duplicate(self, job):
            return False
            
    dedup = DummyDeduplicator()
    engine = FilterEngine(config, dedup)
    
    # Test case 1: Front End Web Developer, WFH (WeWorkRemotely)
    # Title has "Web Developer" (matches search.positions)
    # Description is short and doesn't contain react, javascript, python
    # Work type is remote, but description does NOT explicitly say "full-time" or "freelance"
    job = JobListing(
        company="InterContinental Recruiting",
        position="Front End Web Developer, WFH",
        link="https://weworkremotely.com/jobs/1234",
        source_platform="We Work Remotely",
        location="Remote",
        work_type="remote",
        education_min="Not specified",
        job_description="We are looking for a web developer to join our team. Excellent skills required.",
        language="en"
    )
    
    print("\n--- Running filters on test job ---")
    work_type_ok = engine._match_work_type(job)
    print(f"Work arrangement / employment type allowed? {work_type_ok} (Should be True)")
    
    keyword_ok = engine._match_keywords(job)
    print(f"Keywords matched? {keyword_ok} (Should be True, bypassed keywords_include because position matches)")
    
    processed = engine.process([job])
    print(f"Did the job pass the overall filter? {len(processed) > 0}")
    
    # Test case 2: Mismatched Employment Type (e.g., "internship" but only freelance/part-time/full-time allowed)
    job2 = JobListing(
        company="TechCorp",
        position="Web Developer",
        link="https://weworkremotely.com/jobs/5678",
        source_platform="We Work Remotely",
        location="Remote",
        work_type="remote",
        education_min="Not specified",
        job_description="We are looking for an internship candidate to join our team for 3 months.",
        language="en"
    )
    
    print("\n--- Running filters on test job 2 (mismatched employment type) ---")
    work_type_ok_2 = engine._match_work_type(job2)
    print(f"Work arrangement / employment type allowed? {work_type_ok_2} (Should be False - Blocked)")
    
    processed_2 = engine.process([job2])
    print(f"Did job 2 pass the overall filter? {len(processed_2) > 0} (Should be False)")
    
    success = (work_type_ok and keyword_ok and len(processed) > 0 and 
               not work_type_ok_2 and len(processed_2) == 0)
    
    if success:
        print("\nSUCCESS: Filter Engine modifications are working perfectly!")
    else:
        print("\nFAILURE: Some filter modifications did not work as expected.")

if __name__ == "__main__":
    test_filtering()

import os
import sys
from src.scrapers.base import JobListing
from src.processors.scorer import JobScorer
from src.utils.config_loader import load_config

class MockOllamaClient:
    def score_job_match(self, cv_text: str, jd_text: str) -> float:
        # Returns 0.42 for testing
        return 0.42

def test_scoring_threshold():
    print("Testing JobScorer threshold relaxation...")
    config = load_config()
    config['search']['min_match_score'] = 0.5
    
    mock_client = MockOllamaClient()
    scorer = JobScorer(config, mock_client)
    
    # Job 1: Indonesia platform, score 0.42 (below 0.5 threshold) -> Should be skipped
    job_id = JobListing(
        company="IndoCorp",
        position="Backend Developer",
        link="https://glints.com/jobs/123",
        source_platform="Glints",
        location="Jakarta",
        work_type="onsite",
        education_min="S1",
        job_description="Standard backend developer role.",
        language="id"
    )
    
    # Job 2: International platform, score 0.42 (above relaxed 0.4 threshold) -> Should be approved
    job_int = JobListing(
        company="IntCorp",
        position="Backend Developer",
        link="https://weworkremotely.com/jobs/456",
        source_platform="We Work Remotely",
        location="Remote",
        work_type="remote",
        education_min="Not specified",
        job_description="Standard backend developer role.",
        language="en"
    )
    
    results = scorer.score_jobs("Mock CV", [job_id, job_int])
    print(f"\nScoring results:")
    print(f"Indonesia job passed? {job_id in results} (Should be False)")
    print(f"International job passed? {job_int in results} (Should be True)")
    
    success = (job_id not in results) and (job_int in results)
    if success:
        print("\nSUCCESS: Scorer threshold relaxation works perfectly!")
    else:
        print("\nFAILURE: Scorer threshold did not relax as expected.")

if __name__ == "__main__":
    test_scoring_threshold()

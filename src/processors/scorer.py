from typing import List
from src.scrapers.base import JobListing
from src.integrations.ollama_client import OllamaClient
from src.utils.logger import logger

class JobScorer:
    def __init__(self, config: dict, ollama_client: OllamaClient):
        self.config = config
        self.ollama_client = ollama_client
        self.min_match_score = config.get('search', {}).get('min_match_score', 0.5)

    def score_jobs(self, cv_text: str, jobs: List[JobListing]) -> List[JobListing]:
        """Calculates relevancy scores for a list of job listings and filters out low-scoring jobs."""
        scored_jobs = []
        logger.info(f"Starting LLM scoring for {len(jobs)} jobs...")
        
        for job in jobs:
            is_international = False
            try:
                # Truncate Job Description if too long for speed & context limits
                jd_text = job.job_description
                if len(jd_text) > 3000:
                    jd_text = jd_text[:3000] + "\n[Truncated...]"
                    
                score = self.ollama_client.score_job_match(cv_text, jd_text)
                job.match_score = score
                
                # Determine if it's an international job
                source = job.source_platform.lower()
                is_international = source in ['remote_ok', 'remote ok', 'we_work_remotely', 'we work remotely', 'remote.com', 'upwork', 'fiverr'] or 'remote' in job.location.lower()
                
                required_score = self.min_match_score
                if is_international:
                    required_score = max(0.3, self.min_match_score - 0.1)
                
                if score >= required_score:
                    logger.info(f"JobScorer: Job approved. '{job.position}' at '{job.company}' scored {score:.2f}")
                    scored_jobs.append(job)
                else:
                    logger.info(f"JobScorer: Job skipped. '{job.position}' at '{job.company}' scored {score:.2f} (below threshold: {required_score})")
            except Exception as e:
                logger.error(f"JobScorer: Error scoring '{job.position}' at '{job.company}': {e}. Assigning fallback score 0.5.")
                job.match_score = 0.5
                required_score = max(0.3, self.min_match_score - 0.1) if is_international else self.min_match_score
                if 0.5 >= required_score:
                    scored_jobs.append(job)
                    
        logger.info(f"LLM Scoring complete. {len(scored_jobs)} out of {len(jobs)} jobs passed the score threshold.")
        return scored_jobs

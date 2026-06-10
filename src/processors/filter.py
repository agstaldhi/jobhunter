import re
from typing import List
from src.scrapers.base import JobListing
from src.processors.deduplicator import Deduplicator
from src.utils.logger import logger

class FilterEngine:
    def __init__(self, config: dict, deduplicator: Deduplicator):
        self.config = config
        self.deduplicator = deduplicator
        
        # Load filter criteria from config
        search_cfg = config.get('search', {})
        self.allowed_education = [edu.upper() for edu in search_cfg.get('education_levels', ['SMA', 'D3', 'S1'])]
        self.keywords_include = [kw.lower() for kw in search_cfg.get('keywords_include', [])]
        self.keywords_exclude = [kw.lower() for kw in search_cfg.get('keywords_exclude', [])]
        self.positions = [pos.lower() for pos in search_cfg.get('positions', [])]
        
        # Work Arrangement & Employment Type configuration (with backward-compatibility fallback)
        work_types = search_cfg.get('work_types', {})
        
        # 1. Work Arrangement (onsite, hybrid, remote)
        work_arrangements = search_cfg.get('work_arrangements', {})
        self.allowed_arrangements_id = [t.lower() for t in work_arrangements.get('indonesia', {}).get('allowed', [])]
        if not self.allowed_arrangements_id:
            old_allowed = [t.lower() for t in work_types.get('indonesia', {}).get('allowed', [])]
            self.allowed_arrangements_id = [t for t in old_allowed if t in ['onsite', 'hybrid', 'remote', 'wfh', 'wfo']]
            if not self.allowed_arrangements_id:
                self.allowed_arrangements_id = ['onsite', 'hybrid', 'remote']
                
        self.allowed_arrangements_int = [t.lower() for t in work_arrangements.get('international', {}).get('allowed', [])]
        if not self.allowed_arrangements_int:
            old_allowed_int = [t.lower() for t in work_types.get('international', {}).get('allowed', [])]
            self.allowed_arrangements_int = [t for t in old_allowed_int if t in ['onsite', 'hybrid', 'remote', 'wfh', 'wfo']]
            if not self.allowed_arrangements_int:
                self.allowed_arrangements_int = ['remote']

        # 2. Employment Type (full-time, contract, internship, etc.)
        employment_types = search_cfg.get('employment_types', {})
        self.allowed_employments_id = [t.lower() for t in employment_types.get('indonesia', {}).get('allowed', [])]
        if not self.allowed_employments_id:
            old_allowed = [t.lower() for t in work_types.get('indonesia', {}).get('allowed', [])]
            self.allowed_employments_id = [t for t in old_allowed if t not in ['onsite', 'hybrid', 'remote', 'wfh', 'wfo']]
            if not self.allowed_employments_id:
                self.allowed_employments_id = ['penuh waktu', 'kontrak', 'part time', 'freelance', 'internship', 'magang']
                
        self.allowed_employments_int = [t.lower() for t in employment_types.get('international', {}).get('allowed', [])]
        if not self.allowed_employments_int:
            old_allowed_int = [t.lower() for t in work_types.get('international', {}).get('allowed', [])]
            self.allowed_employments_int = [t for t in old_allowed_int if t not in ['onsite', 'hybrid', 'remote', 'wfh', 'wfo']]
            if not self.allowed_employments_int:
                self.allowed_employments_int = ['freelance', 'part-time', 'full-time']
        
        # Education hierarchy mapping
        self.edu_map = {
            'SMA': 1,
            'SMK': 1,
            'D3': 2,
            'S1': 3,
            'S2': 4,
            'NOT SPECIFIED': 0
        }

    def _match_education(self, job_edu: str) -> bool:
        """
        Returns True if candidate's allowed education levels meet or exceed the job's minimum requirement.
        If job_edu is 'Not Specified', it returns True.
        """
        job_edu_upper = job_edu.upper().strip()
        
        # If not specified or not in our map, assume allowed
        if not job_edu_upper or job_edu_upper == 'NOT SPECIFIED':
            return True
            
        # Get candidate maximum education level
        candidate_max_val = 0
        for edu in self.allowed_education:
            val = self.edu_map.get(edu, 0)
            if val > candidate_max_val:
                candidate_max_val = val
                
        # Get job minimum education value
        # If there's an exact match in the dictionary, use it
        job_val = self.edu_map.get(job_edu_upper, 0)
        
        # Fallback keyword checking (e.g. "sarjana" -> S1, "diploma" -> D3, "magister" -> S2)
        if job_val == 0:
            if any(term in job_edu_upper for term in ["S1", "SARJANA", "BACHELOR"]):
                job_val = 3
            elif any(term in job_edu_upper for term in ["D3", "DIPLOMA", "ASSOCIATE"]):
                job_val = 2
            elif any(term in job_edu_upper for term in ["S2", "MAGISTER", "MASTER"]):
                job_val = 4
            elif any(term in job_edu_upper for term in ["SMA", "SMK", "SMA/SMK", "HIGH SCHOOL"]):
                job_val = 1
                
        # If job requires a level we don't know, default to allowing it
        if job_val == 0:
            return True
            
        return candidate_max_val >= job_val

    def _match_work_type(self, job: JobListing) -> bool:
        """
        Checks if both the job's work arrangement and employment contract type are allowed.
        """
        source = job.source_platform.lower()
        work_type = job.work_type.lower().strip()
        loc_lower = job.location.lower()
        
        # Enforce location boundary: only allow Indonesia (onsite/hybrid/remote) and International (remote only)
        is_remote = "remote" in loc_lower or "wfa" in loc_lower or "anywhere" in loc_lower
        is_indonesia = "indonesia" in loc_lower or any(loc.lower() in loc_lower for loc in self.config.get('search', {}).get('locations_indonesia', []))
        
        if not is_remote and not is_indonesia and job.location.strip() not in ["", "Unknown", "Not specified"]:
            logger.info(f"Filter: Job '{job.position}' at '{job.company}' skipped. International onsite/hybrid location '{job.location}' is not allowed.")
            return False
            
        # Determine if it's an international platform or international remote vacancy
        is_international = source in ['remote_ok', 'remote ok', 'we_work_remotely', 'we work remotely', 'remote.com', 'upwork', 'fiverr'] or (not is_indonesia and is_remote)
        
        if is_international:
            allowed_arrangements = self.allowed_arrangements_int
            allowed_employments = self.allowed_employments_int
            label = "International"
        else:
            allowed_arrangements = self.allowed_arrangements_id
            allowed_employments = self.allowed_employments_id
            label = "Indonesia"
            
        # 1. Match Work Arrangement (onsite, hybrid, remote, wfh, wfo)
        # Normalize work_type terms
        normalized_work_type = work_type
        if work_type in ['wfh', 'remote']:
            normalized_work_type = 'remote'
        elif work_type in ['wfo', 'onsite']:
            normalized_work_type = 'onsite'
            
        arrangement_match = False
        if normalized_work_type in allowed_arrangements:
            arrangement_match = True
        else:
            # Fallback: check if arrangement keywords exist in job description/title
            search_text = f"{job.position} {job.job_description}".lower()
            arrangement_term_map = {
                "remote": ["remote", "wfh", "work from home", "kerja dari rumah"],
                "hybrid": ["hybrid", "semi-remote"],
                "onsite": ["onsite", "on-site", "on site", "wfo", "kerja dari kantor", "kantor"]
            }
            for arr in allowed_arrangements:
                variants = arrangement_term_map.get(arr, [arr])
                if any(v in search_text for v in variants):
                    arrangement_match = True
                    break
                    
        if not arrangement_match:
            logger.debug(f"Filter: Job skipped. {label} work arrangement '{work_type}' not allowed in {allowed_arrangements}")
            return False
            
        # 2. Match Employment Type (contract terms in description or title)
        search_text = f"{job.position} {job.job_description}".lower()
        employment_term_map = {
            "penuh waktu": ["penuh waktu", "full-time", "full time", "fulltime", "permanent", "tetap", "pns", "cpns", "asn", "pegawai negeri", "pegawai tetap"],
            "kontrak": ["kontrak", "contract", "probation", "percobaan", "pppk", "non-pns", "non pns", "honorer", "pegawai kontrak"],
            "part time": ["part time", "part-time", "paruh waktu"],
            "freelance": ["freelance", "pekerja lepas", "harian", "casual", "kasual"],
            "internship": ["internship", "intern", "magang", "praktik", "apprentice"],
            "outsourcing": ["outsourcing", "alih daya"],
            "kasual": ["kasual", "casual"],
            "permanent": ["permanent", "tetap", "penuh waktu", "full-time", "pns", "pegawai tetap"],
            "probation": ["probation", "percobaan"],
            "magang": ["magang", "internship", "intern"]
        }
        
        # Check if the job description mentions ANY known employment type terms.
        # If it doesn't mention any known terms, we default to True (don't filter out jobs that lack explicit employment type keywords).
        any_known_term_found = False
        for term, variants in employment_term_map.items():
            if any(v in search_text for v in variants):
                any_known_term_found = True
                break
                
        employment_match = False
        if not any_known_term_found:
            logger.debug(f"Filter: No known employment contract terms found in job text. Defaulting to allowed.")
            employment_match = True
        else:
            for emp in allowed_employments:
                variants = employment_term_map.get(emp, [emp])
                if any(v in search_text for v in variants):
                    logger.debug(f"Filter: Job '{job.position}' allowed. Employment type '{emp}' matched.")
                    employment_match = True
                    break
                
        if not employment_match:
            logger.debug(f"Filter: Job skipped. {label} employment/contract terms not in allowed list {allowed_employments}")
            return False
            
        return True

    def _is_bumn_or_pns(self, job: JobListing) -> bool:
        """Determines if a job listing is related to Indonesian BUMN, PNS/CPNS/PPPK, or Instagram."""
        text = f"{job.company} {job.position} {job.source_platform} {job.job_description}".lower()
        bumn_pns_keywords = [
            "bumn", "cpns", "pns", "pppk", "asn", "pegawai negeri", "kementerian", 
            "dinas", "pemprov", "pemkot", "pemkab", "badan usaha milik negara", 
            "aparat sipil negara", "fhci", "sscasn", "bkn", "instagram", "loker instagram"
        ]
        return any(kw in text for kw in bumn_pns_keywords)

    def _match_keywords(self, job: JobListing) -> bool:
        """
        Checks if the job matches keyword inclusion/exclusion rules.
        Must NOT contain any exclude keywords, and MUST contain at least one include keyword (if specified).
        BUMN, PNS, and Instagram postings bypass inclusion rules.
        """
        title = job.position.lower()
        desc = job.job_description.lower()
        
        # 1. Check exclude keywords (Strict - if found, skip)
        for kw in self.keywords_exclude:
            if kw in title or kw in desc:
                logger.debug(f"Filter: Job skipped. Excluded keyword '{kw}' found in title or description.")
                return False
                
        # BUMN, PNS, or Instagram jobs bypass the inclusion keyword requirements to ensure capture of diverse roles.
        if self._is_bumn_or_pns(job):
            logger.debug(f"Filter: Bypassing keywords_include check for BUMN/PNS/Instagram job: {job.position}")
            return True

        # 2. Check include keywords (If include list is not empty, at least one must match)
        if self.keywords_include:
            # Check if the title matches one of the target search positions.
            # If so, we bypass the keywords_include filter since it is an explicitly searched job type.
            title_matches_position = False
            for pos in self.positions:
                if pos in title:
                    title_matches_position = True
                    break
            
            if not title_matches_position:
                matched_include = False
                for kw in self.keywords_include:
                    if kw in title or kw in desc:
                        matched_include = True
                        break
                if not matched_include:
                    logger.debug(f"Filter: Job skipped. None of the inclusion keywords {self.keywords_include} matched.")
                    return False
                
        return True

    def _match_hiring_signals(self, job: JobListing) -> bool:
        """Checks if the job description or title contains at least one hiring signal keyword."""
        text = f"{job.position} {job.job_description}".lower()
        hiring_signals = [
            "lowongan", "lamar", "rekrutmen", "kualifikasi", "persyaratan", "gaji", "kirim cv", 
            "deskripsi pekerjaan", "pendaftaran", "penerimaan", "hiring", "apply", "job opening", 
            "requirements", "salary", "responsibilities", "qualifications", "vacancy", "career"
        ]
        if not any(s in text for s in hiring_signals):
            logger.info(f"Filter: Job '{job.position}' at '{job.company}' skipped. No hiring signals found.")
            return False
        return True

    def _is_suspicious_company(self, job: JobListing) -> bool:
        """Checks if the company name in OSINT sources is suspicious/invalid."""
        # Only apply to OSINT sources
        source = job.source_platform.lower()
        if "osint" not in source:
            return False
            
        company = job.company.strip().lower()
        
        # Blacklist patterns matching emails, large digits, generic placeholders, etc.
        patterns = [
            r"@gmail\.com", 
            r"@yahoo", 
            r"\d{5,}", 
            r"^unknown", 
            r"^test$",
            r"^vietnam$",
            r"^vagas$",
            r"^cnpm$",
            r"^tnsdc"
        ]
        if any(re.search(p, company) for p in patterns) or len(company) < 3:
            logger.info(f"Filter: Job '{job.position}' at '{job.company}' skipped due to suspicious company name.")
            return True
        return False

    def process(self, raw_jobs: List[JobListing]) -> List[JobListing]:
        """Runs the complete filtering pipeline on raw job listings."""
        filtered_jobs = []
        
        for job in raw_jobs:
            # Step 1: Deduplication
            if self.deduplicator.is_duplicate(job):
                continue
                
            # Step 1.5: Suspicious Company Check (OSINT only)
            if self._is_suspicious_company(job):
                continue
                
            # Step 2: Work Type Filtering
            if not self._match_work_type(job):
                continue
                
            # Step 3: Education Level Filtering
            if not self._match_education(job.education_min):
                logger.debug(f"Filter: Job skipped. Minimum education '{job.education_min}' exceeds candidate allowed levels {self.allowed_education}")
                continue
                
            # Step 4: Keyword Filtering (Include / Exclude)
            if not self._match_keywords(job):
                continue
                
            # Step 5: Hiring Signals Filtering
            if not self._match_hiring_signals(job):
                continue
                
            # Job passed all filters!
            filtered_jobs.append(job)
            
        logger.info(f"Filter Pipeline complete. Kept {len(filtered_jobs)} out of {len(raw_jobs)} raw jobs.")
        return filtered_jobs

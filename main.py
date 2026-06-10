import os
import asyncio
import datetime
from functools import wraps
import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

# Import internal modules
from src.utils.logger import logger, setup_logger
from src.utils.config_loader import load_config, load_cv
from src.utils.rate_limiter import RateLimiter
from src.utils.id_generator import generate_job_id
from src.integrations.ollama_client import OllamaClient
from src.integrations.sheets_client import SheetsClient
from src.processors.deduplicator import Deduplicator
from src.processors.filter import FilterEngine
from src.processors.scorer import JobScorer
from src.generators.cover_letter import CoverLetterGenerator
from src.generators.cv_tailor import CvTailor

# Scrapers
from src.scrapers.platforms.remote_ok import RemoteOkScraper
from src.scrapers.platforms.we_work_remotely import WeWorkRemotelyScraper
from src.scrapers.platforms.kalibrr import KalibrrScraper
from src.scrapers.platforms.glints import GlintsScraper
from src.scrapers.platforms.indeed import IndeedScraper
from src.scrapers.platforms.jobstreet import JobStreetScraper
from src.scrapers.platforms.remote import RemoteScraper
from src.scrapers.platforms.upwork import UpworkScraper
from src.scrapers.platforms.fiverr import FiverrScraper
from src.scrapers.platforms.eternaindonesia import EternaIndonesiaScraper
from src.scrapers.platforms.linkedin import LinkedInScraper
from src.scrapers.platforms.karir_com import KarirComScraper
from src.scrapers.platforms.jobs_id import JobsIdScraper
from src.scrapers.platforms.loker_id import LokerIdScraper
from src.scrapers.career_pages.generic import GenericCareerPageScraper
from src.scrapers.osint.google_dork import GoogleDorkScraper
from src.scrapers.osint.telegram import TelegramGroupsScraper
from src.scrapers.osint.github_jobs import GithubJobsScraper
from src.scrapers.osint.twitter_x import TwitterXScraper

console = Console()

# Click asynchronous command wrapper helper
def async_command(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        return asyncio.run(f(*args, **kwargs))
    return wrapper

@click.group()
def cli():
    """JobHunter CLI — Autonomous Job Search & Document Generator"""
    pass

@cli.command()
def test():
    """Test connection to local Ollama and Google Sheets."""
    console.print(Panel("[bold cyan]Testing JobHunter CLI Connections...[/bold cyan]"))
    
    # 1. Load configuration
    try:
        config = load_config()
        console.print("[green]✔[/green] Configuration loaded successfully.")
    except Exception as e:
        console.print(f"[red]✘[/red] Failed to load configuration: {e}")
        return
        
    # 2. Test Ollama Client
    console.print("\n[bold]1. Checking Ollama connection...[/bold]")
    ollama_client = OllamaClient(config)
    ollama_ok = ollama_client.test_connection()
    if ollama_ok:
        console.print("[green]✔[/green] Ollama local service is running and accessible.")
    else:
        console.print("[red]✘[/red] Could not connect to Ollama. Make sure the service is running (e.g. 'ollama serve').")
        
    # 3. Test Google Sheets Client
    console.print("\n[bold]2. Checking Google Sheets API...[/bold]")
    try:
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
        sheets_ok = sheets_client.test_connection()
        if sheets_ok:
            console.print("[green]✔[/green] Google Sheets API connected. Ready to write to spreadsheet.")
        else:
            console.print("[red]✘[/red] Google Sheets connection failed. Verify credential path and sheet sharing permissions.")
    except Exception as e:
        console.print(f"[red]✘[/red] Google Sheets setup error: {e}")
        sheets_ok = False
        
    if ollama_ok and sheets_ok:
        console.print("\n[bold green]Status: READY! Both integrations are working perfectly.[/bold green]")
    else:
        console.print("\n[bold red]Status: ERROR. Please fix connection errors before running hunt/generate.[/bold red]")

@cli.command()
@click.option('--source', '-s', multiple=True, help='Specify sources, e.g. glints, tokopedia, google_dork, telegram_groups')
@click.option('--type', '-t', type=click.Choice(['platforms', 'career-pages', 'osint', 'all']), default='all', help='Specify source category')
@click.option('--interval', '-i', default=300, help='Time to wait (in seconds) between search loops. Defaults to 300 (5 minutes).')
@async_command
async def hunt(source, type, interval):
    """Run continuous job hunt search in the background, processing jobs in real-time."""
    console.print(Panel("[bold green]Starting Autonomous Continuous Job Hunt Session...\n"
                        "Press Ctrl+C to stop the application.[/bold green]"))
    
    # 1. Load config and CVs
    try:
        config = load_config()
        cv_s1_path = config['profile'].get('cv_s1_path', 'config/cv_s1.md')
        cv_sma_path = config['profile'].get('cv_sma_path', 'config/cv_sma.md')
        cv_s1_text = load_cv(cv_s1_path)
        cv_sma_text = load_cv(cv_sma_path)
        logger.info(f"Loaded S1 CV from: {cv_s1_path}")
        logger.info(f"Loaded SMA CV from: {cv_sma_path}")
    except Exception as e:
        console.print(f"[red]Error loading configuration/CV: {e}[/red]")
        return
        
    # Initialize core modules
    deduplicator = Deduplicator(config['deduplication']['cache_file'])
    filter_engine = FilterEngine(config, deduplicator)
    ollama_client = OllamaClient(config)
    job_scorer = JobScorer(config, ollama_client)
    
    try:
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
    except Exception as e:
        console.print(f"[red]Could not connect to Google Sheets: {e}[/red]")
        return
        
    # Search keywords (positions)
    search_keywords = config['search']['positions']
    if not search_keywords:
        console.print("[yellow]Warning: No positions defined in search.positions configuration.[/yellow]")
        return
        
    # Instantiate active scrapers
    scrapers = []
    active_platforms = config['sources'].get('platforms', {})
    active_career_pages = config['sources'].get('career_pages', {})
    active_osint = config['sources'].get('osint', {})
    selected_sources = [s.lower() for s in source] if source else []
    
    if type in ['all', 'platforms']:
        if active_platforms.get('remote_ok') and (not selected_sources or 'remote_ok' in selected_sources):
            scrapers.append(RemoteOkScraper(config))
        if active_platforms.get('we_work_remotely') and (not selected_sources or 'we_work_remotely' in selected_sources):
            scrapers.append(WeWorkRemotelyScraper(config))
        if active_platforms.get('kalibrr') and (not selected_sources or 'kalibrr' in selected_sources):
            scrapers.append(KalibrrScraper(config))
        if active_platforms.get('glints') and (not selected_sources or 'glints' in selected_sources):
            scrapers.append(GlintsScraper(config))
        if active_platforms.get('indeed') and (not selected_sources or 'indeed' in selected_sources):
            scrapers.append(IndeedScraper(config))
        if active_platforms.get('jobstreet') and (not selected_sources or 'jobstreet' in selected_sources):
            scrapers.append(JobStreetScraper(config))
        if active_platforms.get('remote') and (not selected_sources or 'remote' in selected_sources):
            scrapers.append(RemoteScraper(config))
        if active_platforms.get('upwork') and (not selected_sources or 'upwork' in selected_sources):
            scrapers.append(UpworkScraper(config))
        if active_platforms.get('fiverr') and (not selected_sources or 'fiverr' in selected_sources):
            scrapers.append(FiverrScraper(config))
        if active_platforms.get('eternaindonesia') and (not selected_sources or 'eternaindonesia' in selected_sources):
            scrapers.append(EternaIndonesiaScraper(config))
        if active_platforms.get('linkedin') and (not selected_sources or 'linkedin' in selected_sources):
            scrapers.append(LinkedInScraper(config))
        if active_platforms.get('karir_com') and (not selected_sources or 'karir_com' in selected_sources):
            scrapers.append(KarirComScraper(config))
        if active_platforms.get('jobs_id') and (not selected_sources or 'jobs_id' in selected_sources):
            scrapers.append(JobsIdScraper(config))
        if active_platforms.get('loker_id') and (not selected_sources or 'loker_id' in selected_sources):
            scrapers.append(LokerIdScraper(config))

    if type in ['all', 'career-pages']:
        enabled_career_sources = [
            name for name, enabled in active_career_pages.items()
            if enabled and (not selected_sources or name.lower() in selected_sources)
        ]
        if enabled_career_sources:
            config['_runtime_selected_career_pages'] = enabled_career_sources
            scrapers.append(GenericCareerPageScraper(config))

    if type in ['all', 'osint']:
        if active_osint.get('google_dork') and (not selected_sources or 'google_dork' in selected_sources):
            scrapers.append(GoogleDorkScraper(config))
        if active_osint.get('telegram_groups') and (not selected_sources or 'telegram_groups' in selected_sources):
            scrapers.append(TelegramGroupsScraper(config))
        if active_osint.get('github_jobs') and (not selected_sources or 'github_jobs' in selected_sources):
            scrapers.append(GithubJobsScraper(config))
        if active_osint.get('twitter_x') and (not selected_sources or 'twitter_x' in selected_sources):
            scrapers.append(TwitterXScraper(config))
            
    # Define and attach a fast pre-filter callback to all scrapers
    # to avoid fetching full descriptions for duplicate or disqualified jobs.
    from src.scrapers.base import JobListing
    def pre_filter_callback(job: JobListing) -> bool:
        # 1. Deduplication (local cache)
        if deduplicator.is_duplicate(job):
            return False
        # 2. Filter: Work Type
        if not filter_engine._match_work_type(job):
            return False
        # 3. Filter: Education
        if not filter_engine._match_education(job.education_min):
            return False
        # 4. Filter: Keywords
        if not filter_engine._match_keywords(job):
            return False
        # 5. Sheets duplicate check
        if sheets_client.is_duplicate(job):
            return False
        return True

    for s in scrapers:
        s.pre_filter = pre_filter_callback

    if not scrapers:
        console.print("[yellow]No active scrapers matched your search selection.[/yellow]")
        return
        
    console.print(f"Active scrapers: [bold cyan]{', '.join([s.__class__.__name__ for s in scrapers])}[/bold cyan]")
    console.print(f"Keywords to search: {search_keywords}")
    
    loop_count = 1
    
    try:
        while True:
            console.print(f"\n[bold magenta]=== [Sweep Loop #{loop_count}] Started at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===[/bold magenta]")
            
            raw_jobs_count = 0
            filtered_jobs_count = 0
            saved_count = 0
            
            for scraper in scrapers:
                scraper_name = scraper.__class__.__name__
                console.print(f"\n[bold blue]▶ Scraper: {scraper_name} sedang mencari lowongan...[/bold blue]")
                
                # Fetch raw jobs for this scraper
                raw_jobs = await scraper.safe_scrape(search_keywords)
                raw_jobs_count += len(raw_jobs)
                
                if not raw_jobs:
                    console.print(f"[dim]  No jobs returned by {scraper_name}.[/dim]")
                    continue
                
                # Process each job immediately
                for job in raw_jobs:
                    console.print(f"\n[bold]Memeriksa: '{job.position}' di '{job.company}' (Sumber: {job.source_platform})[/bold]")
                    logger.info(f"Evaluating job: '{job.position}' at '{job.company}' ({job.source_platform})")
                    
                    # 1. Filter: Deduplication
                    if deduplicator.is_duplicate(job):
                        console.print("[yellow]  ✕ Skip: Lowongan duplikat (sudah pernah ditemukan).[/yellow]")
                        logger.info(f"  ✕ Skip: Duplicate job '{job.position}' at '{job.company}' (in local cache)")
                        continue
                        
                    # 2. Filter: Work Type
                    if not filter_engine._match_work_type(job):
                        console.print(f"[yellow]  ✕ Skip: Tipe kerja '{job.work_type}' tidak diizinkan untuk region ini.[/yellow]")
                        logger.info(f"  ✕ Skip: Work/contract type '{job.work_type}' not allowed for '{job.position}' at '{job.company}'")
                        continue
                        
                    # 3. Filter: Education
                    if not filter_engine._match_education(job.education_min):
                        console.print(f"[yellow]  ✕ Skip: Pendidikan minimum '{job.education_min}' melebihi profil Anda.[/yellow]")
                        logger.info(f"  ✕ Skip: Education minimum '{job.education_min}' exceeds allowed levels for '{job.position}' at '{job.company}'")
                        continue
                        
                    # 4. Filter: Keywords Include/Exclude
                    if not filter_engine._match_keywords(job):
                        console.print("[yellow]  ✕ Skip: Tidak cocok dengan kata kunci filter (Inclusion/Exclusion).[/yellow]")
                        logger.info(f"  ✕ Skip: Keywords did not match rules for '{job.position}' at '{job.company}'")
                        continue
                        
                    # 4.5. Filter: Hiring Signals Pre-screening
                    if not filter_engine._match_hiring_signals(job):
                        console.print("[yellow]  ✕ Skip: Tidak ada indikasi lowongan kerja nyata (No hiring signals).[/yellow]")
                        continue
                        
                    filtered_jobs_count += 1
                    console.print("[green]  ✔ Lolos Filter! Mengevaluasi kecocokan dengan AI (Ollama)...[/green]")
                    logger.info(f"  ✔ Lolos Filter. Starting Ollama AI match scoring for '{job.position}' at '{job.company}'")
                    
                    # 5. Scorer: AI Evaluation
                    try:
                        # Choose correct CV based on job minimum education
                        edu_min = job.education_min.upper().strip()
                        if edu_min == "SMA":
                            active_cv_text = cv_sma_text
                            job.notes = "Profil CV: SMA"
                        else:
                            active_cv_text = cv_s1_text
                            job.notes = "Profil CV: S1"
                            
                        # Truncate description for LLM speed
                        jd_text = job.job_description
                        if len(jd_text) > 3000:
                            jd_text = jd_text[:3000] + "\n[Truncated...]"
                            
                        score = ollama_client.score_job_match(active_cv_text, jd_text)
                        job.match_score = score
                        
                        if score >= job_scorer.min_match_score:
                            console.print(f"[bold green]  ✔ Lolos AI! Skor kecocokan: {score:.2f} (Batas min: {job_scorer.min_match_score})[/bold green]")
                            logger.info(f"  ✔ Lolos AI: Match score {score:.2f} >= {job_scorer.min_match_score} for '{job.position}' at '{job.company}'")
                            
                            # 6. Write to Sheets immediately
                            if sheets_client.is_duplicate(job):
                                console.print("[yellow]  ✕ Skip: Lowongan duplikat di Google Sheets.[/yellow]")
                                logger.info(f"  ✕ Skip: Duplicate job '{job.position}' at '{job.company}' in Google Sheets")
                                deduplicator.mark_seen(job)
                                continue
                                
                            # Fetch row index for sequential ID prefixing
                            existing_jobs = sheets_client.get_jobs(limit=1000)
                            counter = len(existing_jobs) + 1
                            job.job_id = generate_job_id(counter)
                            
                            console.print(f"  Writing to Google Sheets as ID: [cyan]{job.job_id}[/cyan]...")
                            success = sheets_client.append_job(job)
                            if success:
                                deduplicator.mark_seen(job)
                                saved_count += 1
                                console.print(f"[bold green]  ✔ SUKSES! Lowongan berhasil direkam ke Sheets.[/bold green]")
                            elif getattr(sheets_client, 'last_append_skipped_duplicate', False):
                                deduplicator.mark_seen(job)
                                console.print("[yellow]  Skip: Lowongan sudah ditulis proses lain saat recheck terkunci.[/yellow]")
                            else:
                                console.print("[bold red]  ✕ GAGAL menulis data ke Google Sheets.[/bold red]")
                        else:
                            console.print(f"[red]  ✕ Skip: Skor kecocokan AI ({score:.2f}) di bawah batas minimum ({job_scorer.min_match_score}).[/red]")
                            logger.info(f"  ✕ Skip: AI match score {score:.2f} below threshold {job_scorer.min_match_score} for '{job.position}' at '{job.company}'")
                    except Exception as e:
                        logger.error(f"Error processing AI scoring/Sheets append: {e}")
                        console.print(f"[red]  ✕ Error memproses AI/Sheets: {e}[/red]")
            
            # Update Sheet Statistics
            try:
                all_jobs_updated = sheets_client.get_jobs(limit=1000)
                if all_jobs_updated:
                    from collections import Counter
                    platforms = [j['source_platform'] for j in all_jobs_updated if j.get('source_platform')]
                    platform_counts = dict(Counter(platforms))
                    
                    stats_data = {
                        'total_jobs': len(all_jobs_updated),
                        'status_baru': len([j for j in all_jobs_updated if j['status'] == 'Baru']),
                        'status_dilamar': len([j for j in all_jobs_updated if j['status'] == 'Dilamar']),
                        'status_proses': len([j for j in all_jobs_updated if j['status'] == 'Proses']),
                        'status_ditolak': len([j for j in all_jobs_updated if j['status'] == 'Ditolak']),
                        'avg_score': sum([j['match_score'] for j in all_jobs_updated]) / len(all_jobs_updated) if all_jobs_updated else 0.0,
                        'total_docs': len([j for j in all_jobs_updated if j['cover_letter_path'] or j['cv_path']]),
                        'platform_breakdown': platform_counts
                    }
                    sheets_client.update_statistics(stats_data)
            except Exception as e:
                logger.error(f"Failed to update spreadsheet statistics: {e}")
            
            console.print(f"\n[bold magenta]=== [Sweep Loop #{loop_count}] Selesai ===[/bold magenta]")
            console.print(f"Lowongan Ditemukan: {raw_jobs_count}")
            console.print(f"Lolos Filter Kualifikasi: {filtered_jobs_count}")
            console.print(f"Baru Direkam ke Sheets: {saved_count}")
            
            console.print(f"\n[bold yellow]Menunggu {interval} detik sebelum pencarian berikutnya... (Tekan Ctrl+C untuk berhenti)[/bold yellow]")
            await asyncio.sleep(interval)
            loop_count += 1
            
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Hunt session stopped by user (Ctrl+C).[/bold yellow]")
    except Exception as e:
        logger.error(f"Critical error in hunt loop: {e}")
        console.print(f"[bold red]Critical error in hunt loop: {e}[/bold red]")

@cli.command()
@click.option('--job-id', '-id', default=None, help='Job ID from spreadsheet (e.g. JH-20260609-0001). If omitted, processes all jobs with status "pass".')
@click.option('--type', '-t', type=click.Choice(['cover-letter', 'cv', 'all']), default='all', help='Specify document to generate')
@click.option('--force', '-f', is_flag=True, help='Force regeneration of documents even if they already exist.')
def generate(job_id, type, force):
    """Generate Cover Letter and/or Tailored CV. Can run for a single Job ID or in batch for jobs marked 'pass'."""
    
    # 1. Load config and CVs
    try:
        config = load_config()
        cv_s1_path = config['profile'].get('cv_s1_path', 'config/cv_s1.md')
        cv_sma_path = config['profile'].get('cv_sma_path', 'config/cv_sma.md')
        cv_s1_text = load_cv(cv_s1_path)
        cv_sma_text = load_cv(cv_sma_path)
    except Exception as e:
        console.print(f"[red]Error loading configuration/CV: {e}[/red]")
        return
        
    # Connect to Sheets
    try:
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
    except Exception as e:
        console.print(f"[red]Could not connect to Google Sheets: {e}[/red]")
        return

    # Determine jobs to process
    jobs_to_process = []
    
    if job_id:
        # Single Job ID Mode
        job = sheets_client.get_job_by_id(job_id)
        if not job:
            console.print(f"[red]Job ID '{job_id}' not found in spreadsheet.[/red]")
            return
        jobs_to_process.append(job)
        console.print(Panel(f"[bold green]Generating Documents for Job ID: {job_id}...[/bold green]"))
    else:
        # Batch Mode: Find all jobs with keterangan = 'pass'
        console.print("Scanning spreadsheet for jobs marked as 'pass' in Keterangan column...")
        all_jobs = sheets_client.get_jobs(limit=1000)
        jobs_to_process = [j for j in all_jobs if j.get('keterangan', '').strip().lower() == 'pass']
        
        if not jobs_to_process:
            console.print("[yellow]No jobs with 'PASS' in Keterangan column found in Google Sheets. Mark jobs you like as 'PASS' in the 'Keterangan' column first.[/yellow]")
            return
            
        console.print(Panel(f"[bold green]Found {len(jobs_to_process)} jobs marked as 'PASS' in Keterangan. Starting batch generation...[/bold green]"))

    # Initialize Ollama
    ollama_client = OllamaClient(config)
    if not ollama_client.test_connection():
        console.print("[red]Local Ollama service is not running. Please launch Ollama and try again.[/red]")
        return
        
    # Candidate profile details
    candidate_name = config['profile']['name']

    # Process all jobs
    for idx, job in enumerate(jobs_to_process):
        curr_id = job['job_id']
        
        # Check if documents are already generated (skip if not forced)
        if not force:
            cl_exists = bool(job.get('cover_letter_path'))
            cv_exists = bool(job.get('cv_path'))
            
            if type == 'all' and cl_exists and cv_exists:
                console.print(f"\n[yellow][{idx+1}/{len(jobs_to_process)}] Skipping Job ID {curr_id}: Documents already generated.[/yellow]")
                continue
            elif type == 'cover-letter' and cl_exists:
                console.print(f"\n[yellow][{idx+1}/{len(jobs_to_process)}] Skipping Job ID {curr_id}: Cover Letter already generated.[/yellow]")
                continue
            elif type == 'cv' and cv_exists:
                console.print(f"\n[yellow][{idx+1}/{len(jobs_to_process)}] Skipping Job ID {curr_id}: CV already tailored.[/yellow]")
                continue
        
        console.print(f"\n[bold cyan][{idx+1}/{len(jobs_to_process)}] Processing Job ID: {curr_id}[/bold cyan]")
        console.print(f"Position: [bold]{job['position']}[/bold] at [bold]{job['company']}[/bold]")
        
        job['name'] = candidate_name
        
        # Determine active CV text based on education_min
        edu_min = job.get('education_min', '').upper().strip()
        if edu_min == "SMA":
            active_cv_text = cv_sma_text
            console.print("[dim]Using SMA CV Profile for this job[/dim]")
        else:
            active_cv_text = cv_s1_text
            console.print("[dim]Using S1 CV Profile for this job[/dim]")
            
        # Track document paths
        cl_path = None
        cv_path = None
        
        # 2. Cover Letter generation
        if type in ['all', 'cover-letter']:
            cl_gen = CoverLetterGenerator(config, ollama_client)
            start_t = datetime.datetime.now()
            with console.status("[bold yellow]Generating Cover Letter...[/bold yellow]"):
                try:
                    cl_path = cl_gen.generate(job, active_cv_text)
                    duration = (datetime.datetime.now() - start_t).seconds
                    # Log to sheet
                    sheets_client.append_document(curr_id, "Cover Letter", cl_path, config['llm']['model_quality'], duration)
                except Exception as e:
                    console.print(f"[red]✘ Failed to generate Cover Letter: {e}[/red]")
            
        # 3. CV Tailoring generation
        if type in ['all', 'cv']:
            cv_tailor = CvTailor(config, ollama_client)
            start_t = datetime.datetime.now()
            with console.status("[bold yellow]Tailoring CV...[/bold yellow]"):
                try:
                    cv_path = cv_tailor.tailor(job, active_cv_text)
                    duration = (datetime.datetime.now() - start_t).seconds
                    # Log to sheet
                    sheets_client.append_document(curr_id, "CV Tailored", cv_path, config['llm']['model_quality'], duration)
                except Exception as e:
                    console.print(f"[red]✘ Failed to tailor CV: {e}[/red]")
            
        # 4. Update spreadsheet with paths, DO NOT override status (leaves it as 'pass' or previous status)
        sheets_client.update_job_status(
            job_id=curr_id,
            status=None,  # Leaves status unchanged
            cover_letter_path=cl_path,
            cv_path=cv_path
        )
        
        console.print(f"[green]✔ Job ID {curr_id} processed successfully.[/green]")
        if cl_path:
            console.print(f"   Cover Letter: [cyan]{cl_path}[/cyan]")
        if cv_path:
            console.print(f"   Tailored CV: [cyan]{cv_path}[/cyan]")

    console.print("\n[bold green]✔ Batch generation complete![/bold green]")

@cli.command()
@click.option('--limit', '-l', default=15, help='Limit results printed to terminal')
@click.option('--status', '-s', type=click.Choice(['baru', 'dilamar', 'ditolak', 'proses', 'disimpan']), default=None, help='Filter by job status')
@click.option('--min-score', '-score', type=float, default=None, help='Filter by minimum match score')
def list(limit, status, min_score):
    """View latest jobs directly from Google Sheets."""
    # Load config
    try:
        config = load_config()
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
    except Exception as e:
        console.print(f"[red]Setup error: {e}[/red]")
        return
        
    jobs = sheets_client.get_jobs(limit=limit, status=status, min_score=min_score)
    if not jobs:
        console.print("[yellow]No jobs found matching the filters.[/yellow]")
        return
        
    table = Table(title=f"Latest {len(jobs)} Job Listings (Google Sheets)")
    table.add_column("Job ID", style="cyan", no_wrap=True)
    table.add_column("Company", style="bold white")
    table.add_column("Position", style="bold green")
    table.add_column("Work Type", style="magenta")
    table.add_column("Score", style="yellow", justify="right")
    table.add_column("Platform", style="blue")
    table.add_column("Status", style="bold")
    
    for job in jobs:
        # Style status column colors
        status_styled = job['status']
        if status_styled == 'Baru':
            status_styled = f"[green]{status_styled}[/green]"
        elif status_styled == 'Dilamar':
            status_styled = f"[blue]{status_styled}[/blue]"
        elif status_styled == 'Proses':
            status_styled = f"[yellow]{status_styled}[/yellow]"
        elif status_styled == 'Ditolak':
            status_styled = f"[red]{status_styled}[/red]"
            
        table.add_row(
            job['job_id'],
            job['company'],
            job['position'],
            job['work_type'],
            f"{job['match_score']:.2f}",
            job['source_platform'],
            status_styled
        )
        
    console.print(table)

@cli.command()
@click.option('--job-id', '-id', required=True, help='Job ID to update')
@click.option('--status', '-s', type=click.Choice(['baru', 'dilamar', 'ditolak', 'proses', 'disimpan']), required=True, help='New status')
@click.option('--notes', '-n', default=None, help='Optional notes to add to the job entry')
def update(job_id, status, notes):
    """Update job application status in Google Sheets."""
    # Load config
    try:
        config = load_config()
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
    except Exception as e:
        console.print(f"[red]Setup error: {e}[/red]")
        return
        
    # Map title case
    status_map = {
        'baru': 'Baru',
        'dilamar': 'Dilamar',
        'ditolak': 'Ditolak',
        'proses': 'Proses',
        'disimpan': 'Disimpan'
    }
    status_formatted = status_map[status]
    
    success = sheets_client.update_job_status(job_id, status_formatted, notes=notes)
    if success:
        console.print(f"[green]✔ Job ID {job_id} successfully updated to status: [bold]{status_formatted}[/bold][/green]")
    else:
        console.print(f"[red]✘ Failed to update Job ID {job_id}. Verify connection and Job ID existence.[/red]")

@cli.command()
def stats():
    """Print job search application metrics and stats."""
    console.print(Panel("[bold cyan]JobHunter Application Metrics[/bold cyan]"))
    
    # Load config
    try:
        config = load_config()
        sheets_client = SheetsClient(
            config['google_sheets']['credentials_path'],
            config['google_sheets']['spreadsheet_id']
        )
    except Exception as e:
        console.print(f"[red]Setup error: {e}[/red]")
        return
        
    jobs = sheets_client.get_jobs(limit=1000)
    if not jobs:
        console.print("[yellow]No job data in sheet to calculate metrics.[/yellow]")
        return
        
    total_jobs = len(jobs)
    baru = len([j for j in jobs if j['status'] == 'Baru'])
    dilamar = len([j for j in jobs if j['status'] == 'Dilamar'])
    proses = len([j for j in jobs if j['status'] == 'Proses'])
    ditolak = len([j for j in jobs if j['status'] == 'Ditolak'])
    disimpan = len([j for j in jobs if j['status'] == 'Disimpan'])
    
    scores = [j['match_score'] for j in jobs if j['match_score']]
    avg_score = sum(scores) / len(scores) if scores else 0.0
    
    # Platform breakdown
    platforms = {}
    for j in jobs:
        p = j['source_platform']
        platforms[p] = platforms.get(p, 0) + 1
        
    # Build Table
    table = Table(title="Application Status Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold white", justify="right")
    
    table.add_row("Total Vacancies Found", str(total_jobs))
    table.add_row("Status: Baru (Unapplied)", f"[green]{baru}[/green]")
    table.add_row("Status: Dilamar (Applied)", f"[blue]{dilamar}[/blue]")
    table.add_row("Status: Dalam Proses (Interview/etc)", f"[yellow]{proses}[/yellow]")
    table.add_row("Status: Ditolak (Rejected)", f"[red]{ditolak}[/red]")
    table.add_row("Status: Disimpan (Bookmarked)", f"[white]{disimpan}[/white]")
    table.add_row("Average CV Match Score", f"{avg_score:.2f}")
    
    console.print(table)
    
    # Platforms Table
    p_table = Table(title="Sources breakdown")
    p_table.add_column("Source Platform", style="cyan")
    p_table.add_column("Vacancies Count", style="bold white", justify="right")
    
    for plat, count in sorted(platforms.items(), key=lambda x: x[1], reverse=True):
        p_table.add_row(plat, str(count))
        
    console.print(p_table)

if __name__ == '__main__':
    cli()

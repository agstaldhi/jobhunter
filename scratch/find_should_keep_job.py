import os

def check_should_keep_job():
    platforms_dir = "d:/Dokumen/VSCode/JobHunter/src/scrapers/platforms"
    print("Checking which scrapers call 'should_keep_job':")
    for file in os.listdir(platforms_dir):
        if file.endswith(".py") and file != "__init__.py":
            path = os.path.join(platforms_dir, file)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            has_call = "should_keep_job" in content
            print(f"  - {file}: {'CALLS should_keep_job' if has_call else 'DOES NOT CALL should_keep_job'}")

if __name__ == "__main__":
    check_should_keep_job()

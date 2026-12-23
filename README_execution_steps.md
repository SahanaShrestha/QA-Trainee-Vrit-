# Signup Automation: authorized-partner.vercel.app

## Environment
- Language: Python 3.10+
- Framework: Selenium 4
- Browser: Google Chrome (latest). Selenium Manager downloads the matching driver.
- Libraries: requests (OTP email), reportlab (PDF report)

## Run
    python -m venv venv
    source venv/bin/activate        # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    python signup_automation_script.py

Set `HEADLESS=1` to run without a browser window.

## Optional: use your own Gmail
Turn on 2-Step Verification, create an App Password, then set:

    export GMAIL_USER="you@gmail.com"
    export GMAIL_APP_PASSWORD="your16charpassword"
    # Windows PowerShell: $env:GMAIL_USER="you@gmail.com"

Without these, a mail.tm address is used.

## Test data
Generated on every run: a disposable mail.tm email, phone number, password,
agency details and a sample PDF. No existing account is needed.

## How it works
Each step is detected and filled from its field labels, then submitted.
The email OTP is read through the mail.tm API, so no manual input is needed.

## Output
- `test_report.pdf`: result, step log and screenshots
- `screenshots/`: one image per step

## Limitations
Depends on mail.tm being available and accepted by the site.
Dropdowns prefer Nepal where listed, otherwise the first option.

## Test Execution Video

Watch the complete signup automation test execution:

https://drive.google.com/file/d/1D09geWx4uP43VlhKB8CEjMeGMetxYi5w/view?usp=drive_link

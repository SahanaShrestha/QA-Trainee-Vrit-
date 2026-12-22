"""Automated signup for https://authorized-partner.vercel.app/ (Selenium + Python)."""
import os, re, sys, time, random, string
import email, imaplib, traceback
from email import policy
from datetime import datetime
from pathlib import Path

import requests
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Image, Spacer
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from functools import partial
from selenium.common.exceptions import StaleElementReferenceException

# Retry, instead of crashing, when the page redraws during a wait
WebDriverWait = partial(WebDriverWait, ignored_exceptions=[StaleElementReferenceException])

URL = os.getenv("SIGNUP_URL", "https://authorized-partner.vercel.app/register")
MAIL = "https://api.mail.tm"
SHOTS = Path("screenshots"); SHOTS.mkdir(exist_ok=True)
STAMP = "".join(random.choices(string.ascii_lowercase, k=6))
PASSWORD = f"Qa@{STAMP}{random.randint(100, 999)}"


class Inbox:
    """Disposable mailbox, so the email OTP needs no manual step."""
    def __init__(self):
        domain = requests.get(f"{MAIL}/domains", timeout=20).json()["hydra:member"][0]["domain"]
        self.address = f"qa.{STAMP}{random.randint(10, 99)}@{domain}"
        creds = {"address": self.address, "password": PASSWORD}
        requests.post(f"{MAIL}/accounts", json=creds, timeout=20).raise_for_status()
        token = requests.post(f"{MAIL}/token", json=creds, timeout=20).json()["token"]
        self.auth = {"Authorization": f"Bearer {token}"}

    def otp(self, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            for m in requests.get(f"{MAIL}/messages", headers=self.auth, timeout=20).json()["hydra:member"]:
                body = requests.get(f"{MAIL}/messages/{m['id']}", headers=self.auth, timeout=20).json()
                text = f"{body.get('subject', '')} {body.get('text', '')}"
                found = re.search(r"\b\d{6}\b", text)
                if found:
                    return found.group()
            time.sleep(4)
        raise TimeoutError("No OTP email received")


class GmailInbox:
    """Your own Gmail, read over IMAP with an app password."""
    def __init__(self, user, app_password):
        name, domain = user.split("@")
        self.address = f"{name}+{STAMP}@{domain}"  # new alias each run, same inbox
        self.imap = imaplib.IMAP4_SSL("imap.gmail.com")
        self.imap.login(user, app_password)

    def otp(self, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            for folder in ("INBOX", '"[Gmail]/Spam"'):
                self.imap.select(folder)
                ids = self.imap.search(None, "TO", f'"{self.address}"')[1][0].split()
                for i in reversed(ids):
                    raw = self.imap.fetch(i, "(RFC822)")[1][0][1]
                    msg = email.message_from_bytes(raw, policy=policy.default)
                    body = msg.get_body(("plain", "html"))
                    text = re.sub(r"<style.*?</style>|<[^>]+>", " ", body.get_content() if body else "", flags=re.S)
                    found = re.search(r"(?<![#\w])\d{6}\b", f"{msg['subject']} {text}")
                    if found:
                        return found.group()
            time.sleep(4)
        raise TimeoutError("No OTP email received")


def make_inbox():
    user, pwd = os.getenv("GMAIL_USER"), os.getenv("GMAIL_APP_PASSWORD")
    return GmailInbox(user, pwd) if user and pwd else Inbox()


# First keyword match wins, so keep the specific ones above the general ones.
RULES = [
    (r"confirm", PASSWORD), (r"password", PASSWORD),
    (r"first", "Test"), (r"last", "Candidate"),
    (r"e-?mail", None),  # replaced with the inbox address
    (r"phone|mobile|contact", "98" + "".join(random.choices(string.digits, k=8))),
    (r"website|url", f"www.{STAMP}-agency.com"),
    (r"agency.*name|name.*agency", f"{STAMP.title()} Education Agency"),
    (r"role", "Director"), (r"\bname\b", f"{STAMP.title()} Education Agency"), (r"address", "Kathmandu, Nepal"),
    (r"registration", f"REG{random.randint(100000, 999999)}"),
    (r"student", "50"), (r"success|rate|placement", "90"),
    (r"certif", "ICEF Certified Agent"), (r"countr|region", "Australia"),
    (r"focus", "Undergraduate admissions"),
]

DESCRIBE = """
const e = arguments[0];
const lab = (e.labels && e.labels[0]) ? e.labels[0].innerText : '';
const box = e.closest('[data-slot="form-item"]') || e.parentElement;
const near = box && box.querySelector('label');
return [lab, near ? near.innerText : '', e.name, e.placeholder, e.type].join(' ').toLowerCase();
"""


def visible(d, css):
    return [e for e in d.find_elements(By.CSS_SELECTOR, css) if e.is_displayed()]


def click(d, el):
    d.execute_script("arguments[0].scrollIntoView({block:'center'})", el)
    try:
        el.click()
    except Exception:
        d.execute_script("arguments[0].click()", el)


def fill_otp(d, inbox):
    boxes = visible(d, "input[autocomplete='one-time-code'], input[data-input-otp], input[maxlength='1']")
    if not boxes and "verification code" in d.find_element(By.TAG_NAME, "body").text.lower():
        boxes = visible(d, "input")
    if not boxes:
        return False
    boxes[0].send_keys(inbox.otp())  # focus auto-advances across split boxes
    return True


def find_options(d):
    """Prefer Nepal; custom lists without role='option' are matched by text."""
    found = visible(d, "[role='option']")
    nepal = [e for e in found if e.text.strip() == "Nepal"]
    if nepal or found:
        return nepal or found
    rows = d.find_elements(By.XPATH, "//*[normalize-space(text())='Nepal']")
    return [e for e in rows if e.tag_name != "option" and e.is_displayed()]


def fill_page(d, inbox):
    if fill_otp(d, inbox):
        return
    for el in visible(d, "input, textarea"):
        kind = el.get_attribute("type")
        if kind in ("checkbox", "radio", "file", "submit", "hidden") or el.get_attribute("value"):
            continue
        desc = d.execute_script(DESCRIBE, el)
        value = next((v for p, v in RULES if re.search(p, desc)), "Test")
        if value is None:
            value = inbox.address
        if kind == "number" and not str(value).isdigit():
            value = "5"
        el.send_keys(value)

    # Custom (Radix/shadcn) dropdowns and native selects
    for box in visible(d, "button[role='combobox']"):
        click(d, box)
        options = WebDriverWait(d, 10).until(find_options)
        click(d, options[0])
        d.switch_to.active_element.send_keys(Keys.ESCAPE)
    for sel in d.find_elements(By.TAG_NAME, "select"):
        if sel.is_displayed():
            sel.find_elements(By.TAG_NAME, "option")[1].click()

    for cb in visible(d, "button[role='checkbox'], input[type='checkbox']"):
        if not (cb.is_selected() or cb.get_attribute("aria-checked") == "true"):
            click(d, cb)

    uploads = d.find_elements(By.CSS_SELECTOR, "input[type='file']")
    if uploads:
        doc = Path("sample_document.pdf").resolve()
        SimpleDocTemplate(str(doc)).build([Paragraph("QA test document", getSampleStyleSheet()["Title"])])
        for up in uploads:
            up.send_keys(str(doc))
        time.sleep(3)  # let the upload preview settle


def signature(d):
    fields = [f"{e.get_attribute('name')}:{e.get_attribute('type')}" for e in visible(d, "input, textarea")]
    headings = [h.text for h in visible(d, "h1, h2, h3")]
    return f"{d.current_url}|{headings}|{fields}"


def next_button(d):
    pattern = r"^(continue|next|submit|verify|verify code|sign up|register|create account|finish|complete)\b"
    for b in visible(d, "button"):
        if re.search(pattern, b.text.strip().lower()) and b.is_enabled():
            return b
    return False


def report(status, log, shots):
    styles = getSampleStyleSheet()
    story = [Paragraph("Signup Automation Test Report", styles["Title"]),
             Paragraph(f"Result: {status} | {datetime.now():%Y-%m-%d %H:%M}", styles["Heading2"])]
    story += [Paragraph(re.sub(r"[<>&]", " ", line), styles["Normal"]) for line in log]
    for s in shots:
        story += [Spacer(1, 12), Paragraph(s.name, styles["Heading3"]), Image(str(s), 450, 300, kind="proportional")]
    SimpleDocTemplate("test_report.pdf").build(story)


def main():
    opts = webdriver.ChromeOptions()
    opts.add_argument("--window-size=1366,900")
    if os.getenv("HEADLESS"):
        opts.add_argument("--headless=new")
    d, log, shots, status = None, [], [], "FAIL"

    def shot(name):
        path = SHOTS / f"{name}.png"
        d.save_screenshot(str(path)); shots.append(path)

    try:
        inbox = make_inbox()
        log.append(f"Test email: {inbox.address}")
        d = webdriver.Chrome(options=opts)
        d.get(URL)
        for step in range(1, 11):
            for attempt in range(1, 6):
                try:
                    WebDriverWait(d, 30).until(lambda x: visible(x, "button"))
                    time.sleep(3)  # allow the step transition to finish
                    before = signature(d)
                    fill_page(d, inbox)
                    shot(f"step_{step}")
                    button = WebDriverWait(d, 20).until(next_button)
                    break
                except StaleElementReferenceException:
                    if attempt == 5:
                        raise
                    print(f"Step {step}: page redrew, retrying")
            label = button.text
            click(d, button)
            WebDriverWait(d, 45).until(lambda x: "/register" not in x.current_url or signature(x) != before)
            log.append(f"Step {step}: submitted with '{label}' - OK")
            print(log[-1])
            if "/register" not in d.current_url:
                time.sleep(3)
                shot("final")
                status = "PASS"
                log.append(f"Signup finished at {d.current_url}")
                break
    except Exception as exc:
        log.append(f"Error: {type(exc).__name__}: {str(exc)[:300]}")
        frames = traceback.extract_tb(exc.__traceback__)
        log.append("At: " + " <- ".join(f"{f.name} line {f.lineno}" for f in reversed(frames) if f.filename == __file__))
        if d:
            shot("failure")
            log.append("Page text: " + d.find_element(By.TAG_NAME, "body").text[:600].replace("\n", " | "))
            for el in visible(d, "input, textarea, button"):
                log.append("Element: " + el.get_attribute("outerHTML")[:200])
            errors = visible(d, "[data-slot='form-message'], [role='alert'], li[data-sonner-toast]")
            log += [f"Page message: {e.text}" for e in errors if e.text]
    finally:
        if d:
            d.quit()
        report(status, log, shots)
        print("\n".join(log))
        print(f"Result: {status}. See test_report.pdf")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
"""
Email delivery for the final reel.
Uses SMTP with STARTTLS — compatible with Office 365, Gmail, and most providers.

Required .env vars:
  EMAIL_FROM      — sender address  (e.g. you@example.com)
  EMAIL_PASSWORD  — app password or account password
  EMAIL_TO        — recipient (defaults to EMAIL_FROM if not set)
  SMTP_HOST       — SMTP server hostname (default: smtp.office365.com)
  SMTP_PORT       — SMTP port (default: 587)

Large files (>20 MB) are auto-compressed to ~15 MB via ffmpeg before
attaching so the email clears common mail-relay size limits.
"""
import os
import smtplib
import subprocess
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.office365.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
MAX_ATTACH_MB = 20          # skip raw attach above this; compress first
COMPRESS_TARGET_MB = 14     # ffmpeg target for compressed preview


def _compress_for_email(source: str, out_dir: str) -> str:
    """Produce a 540-wide compressed copy of the reel for email attachment."""
    dest = Path(out_dir) / "email_preview.mp4"
    cmd = [
        "ffmpeg", "-y", "-i", source,
        "-vf", "scale=540:-2",
        "-crf", "33", "-preset", "fast",
        "-c:a", "aac", "-b:a", "96k",
        str(dest),
    ]
    r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg compression failed: {r.stderr[-300:]}")
    return str(dest)


def send_reel_email(reel_path: str, title: str, duration: int) -> None:
    """Send the finished reel (or a compressed preview) to EMAIL_TO."""
    sender   = os.getenv("EMAIL_FROM", "").strip()
    password = os.getenv("EMAIL_PASSWORD", "").strip()
    recipient = os.getenv("EMAIL_TO", sender).strip()

    if not sender or not password:
        print("EMAIL_FROM / EMAIL_PASSWORD not set — skipping email delivery.")
        print(f"Final reel is at: {Path(reel_path).resolve()}")
        return

    reel_file = Path(reel_path)
    size_mb   = reel_file.stat().st_size / 1024 / 1024
    attach_path = reel_path
    compressed  = False

    if size_mb > MAX_ATTACH_MB:
        print(f"Reel is {size_mb:.1f} MB — compressing for email...")
        attach_path = _compress_for_email(reel_path, str(reel_file.parent))
        compressed  = True
        attach_mb   = Path(attach_path).stat().st_size / 1024 / 1024
        print(f"Compressed preview: {attach_mb:.1f} MB")

    msg = MIMEMultipart()
    msg["From"]    = sender
    msg["To"]      = recipient
    msg["Subject"] = f"Reel Ready: {title}"

    creator_name = os.getenv("CREATOR_NAME", "")
    greeting = f"Hi {creator_name}," if creator_name else "Hi,"
    body = (
        f"{greeting}\n\nYour daily reel is ready!\n\n"
        f"Topic    : {title}\n"
        f"Duration : {duration}s\n"
        f"Full file: {reel_file.resolve()}\n"
    )
    if compressed:
        body += (
            f"\nAttached is a compressed preview ({Path(attach_path).stat().st_size // (1024*1024)} MB).\n"
            f"The full-quality file ({size_mb:.0f} MB) is saved at the path above."
        )
    msg.attach(MIMEText(body, "plain"))

    # Attach the file
    with open(attach_path, "rb") as fh:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(fh.read())
    encoders.encode_base64(part)
    attach_name = "reel_preview.mp4" if compressed else "final_reel.mp4"
    part.add_header("Content-Disposition", f'attachment; filename="{attach_name}"')
    msg.attach(part)

    print(f"Sending email to {recipient} via {SMTP_HOST}:{SMTP_PORT}...")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(sender, password)
        server.sendmail(sender, [recipient], msg.as_string())

    print(f"Email sent to {recipient}.")

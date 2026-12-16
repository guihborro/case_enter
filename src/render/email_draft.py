"""Step 7, the last piece: the email that carries the letter, ready for the advisor to send.

Code writes it, no LLM: the subject and the body are fixed texts
(config/letter.yaml) with the letter's own greeting and signature, the month and
its dates, and the checked PDF as an attachment. There is no number in the body,
so nothing in the email escapes the letter's checks.

It has no recipient. The advisor opens email.eml in the mail app (Outlook opens
it as a draft), adds the client's address and sends: the advisor stands behind
every letter (item 6 of the XP report's legal notice).
"""

from datetime import date
from email import policy
from email.message import EmailMessage
from pathlib import Path

from src import config
from src import format_br as br
from src.files import read_json


def email_message(letter: dict, metrics: dict, pdf: bytes, texts: dict) -> EmailMessage:
    """The email: subject and body from the fixed texts, the PDF attached.

    Args:
        letter: letter.json, for the reference date, the greeting and the signature.
        metrics: metrics.json, for the month's dates.
        pdf: the checked letter.pdf.
        texts: config/letter.yaml's "email" part.
    """
    reference = date.fromisoformat(letter["reference_date"])
    start, end = (br.day(date.fromisoformat(metrics["window"][k])) for k in ("start", "end"))
    greeting = next(b["text"] for b in letter["blocks"] if b["type"] == "greeting")
    signoff = next(b["lines"] for b in letter["blocks"] if b["type"] == "signoff")

    message = EmailMessage()
    message["Subject"] = texts["subject"].format(month=br.month_year(reference))
    message["X-Unsent"] = "1"  # mail apps open the file as a draft to send, not as a received email
    message.set_content(texts["body"].format(greeting=greeting, start=start, end=end, signoff="\n".join(signoff)))
    message.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"carta_mensal_{reference:%Y-%m}.pdf")
    return message


def build_email(out_dir: Path) -> Path:
    """Write email.eml next to the checked letter.pdf (build_pdf stops the run before this if a check failed)."""
    message = email_message(
        read_json(out_dir / "letter.json"),
        read_json(out_dir / "metrics.json"),
        (out_dir / "letter.pdf").read_bytes(),
        config.load_letter_config()["email"],
    )
    out_file = out_dir / "email.eml"
    out_file.write_bytes(message.as_bytes(policy=policy.SMTP))  # CRLF lines, as mail files use
    return out_file

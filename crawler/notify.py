import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

import httpx

from .store import load

PAGE = "https://zero0415.github.io/house_crawler/"


def digest(homes):
    new = [home["offers"][0] for home in homes if home["new"]]
    if not new:
        return ""
    lines = [f"雙北找屋｜新發現 {len(new)} 組物件"]
    for row in new[:15]:
        lines.append(f"{row['address']} · {row['area']:g} 坪 · {row['price']:,g} 萬\n{row['url']}")
    lines.append(f"查看全部：{PAGE}")
    return "\n\n".join(lines)


def line(message):
    response = httpx.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Authorization": "Bearer " + os.environ["LINE_CHANNEL_ACCESS_TOKEN"]},
        json={"to": os.environ["LINE_TO"], "messages": [{"type": "text", "text": message}]},
        timeout=20)
    response.raise_for_status()


def email(message):
    mail = EmailMessage()
    mail["Subject"] = message.splitlines()[0]
    mail["From"] = os.environ["SMTP_USER"]
    mail["To"] = os.environ["EMAIL_TO"]
    mail.set_content(message)
    with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or "465"),
                          timeout=20, context=ssl.create_default_context()) as smtp:
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(mail)


def notify(homes):
    message = digest(homes)
    if not message:
        print("本次沒有需通知的新物件")
        return
    failed = False
    for channel, send, names in [
        ("LINE", line, ("LINE_CHANNEL_ACCESS_TOKEN", "LINE_TO")),
        ("Email", email, ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO")),
    ]:
        if not any(os.getenv(k) for k in names):
            print(f"{channel} 未設定，略過")
            continue
        missing = [k for k in names if not os.getenv(k)]
        if missing:
            print(f"{channel} 缺少設定：{', '.join(missing)}")
            failed = True
            continue
        try:
            send(message)
        except (OSError, httpx.HTTPError, ValueError) as exc:
            print(f"{channel} 發送失敗：{type(exc).__name__}")
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    notify(load(Path("site/data.json"), {})["homes"])

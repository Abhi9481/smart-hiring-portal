"""Background loop: check the inbox and send decisions that are due."""
import logging
import threading

from .inbox import poll_inbox

log = logging.getLogger("hiring-bot")


def start_worker(cfg, pipeline):
    pipeline.recover()

    def loop():
        stop = threading.Event()
        waited = cfg["POLL_SECONDS"]
        while True:
            try:
                if cfg["INBOX_ENABLED"] and waited >= cfg["POLL_SECONDS"]:
                    waited = 0
                    poll_inbox(cfg, pipeline)
            except Exception:
                log.exception("Inbox check failed (see check_mail.py)")
            try:
                pipeline.process_due()
            except Exception:
                log.exception("Decision run failed")
            stop.wait(3)
            waited += 3

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread

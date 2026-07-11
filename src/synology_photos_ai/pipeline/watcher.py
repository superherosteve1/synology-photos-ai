from __future__ import annotations

import logging
import time

import httpx

from synology_photos_ai.config import Settings
from synology_photos_ai.pipeline.processor import PhotoProcessor, ProcessStats
from synology_photos_ai.synology.client import SynologyPhotosClient

logger = logging.getLogger(__name__)

# DSM session invalid / timeout (common after NAS reboot or idle timeout).
_RECOVERABLE_SYNOLOGY_API_CODES = frozenset({106, 107, 119})


def _is_recoverable_watch_error(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.RequestError, ConnectionError, OSError)):
        return True
    if isinstance(exc, RuntimeError):
        msg = str(exc)
        if not msg.startswith("Synology API error "):
            return False
        for code in _RECOVERABLE_SYNOLOGY_API_CODES:
            if f"Synology API error {code}:" in msg:
                return True
    return False


class PhotoWatcher:
    def __init__(
        self,
        settings: Settings,
        client: SynologyPhotosClient,
        processor: PhotoProcessor,
    ) -> None:
        self._settings = settings
        self._client = client
        self._processor = processor

    def run_forever(self, *, dry_run: bool = False) -> None:
        interval = self._settings.watch_interval_seconds
        logger.info("Watching for newly added photos every %s seconds", interval)
        while True:
            try:
                stats = self.poll_once(dry_run=dry_run)
            except Exception as exc:
                if not _is_recoverable_watch_error(exc):
                    raise
                logger.warning(
                    "Watch cycle failed (%s: %s) — retrying in %s s",
                    type(exc).__name__,
                    exc,
                    interval,
                )
                self._recover_session()
                stats = ProcessStats()
            else:
                logger.info(
                    "Watch cycle complete: scanned=%s processed=%s skipped=%s failed=%s",
                    stats.scanned,
                    stats.processed,
                    stats.skipped,
                    stats.failed,
                )
            time.sleep(interval)

    def _recover_session(self) -> None:
        try:
            self._client.logout()
        except Exception:
            logger.debug("Logout after watch error failed", exc_info=True)
        try:
            self._client.login()
            logger.info("Re-authenticated to Synology Photos after watch error")
        except Exception as exc:
            if _is_recoverable_watch_error(exc):
                logger.warning(
                    "Re-login failed (%s: %s); will retry next cycle",
                    type(exc).__name__,
                    exc,
                )
            else:
                logger.warning("Re-login failed: %s", exc)

    def poll_once(self, *, dry_run: bool = False) -> ProcessStats:
        recent = self._client.list_recently_added(limit=500)
        return self._processor.process_items(recent, force=False, dry_run=dry_run)

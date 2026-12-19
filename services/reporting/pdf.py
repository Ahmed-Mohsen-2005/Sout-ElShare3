"""Server-side PDF of the decision report (issue #86, blueprint 8.12): the same HTML the report download serves,
rendered by WeasyPrint with the print stylesheet in build_report.

WeasyPrint installs from wheels but needs Pango and HarfBuzz (and Arabic fonts such as Noto Naskh Arabic) at run
time. Without them `available()` is false and callers answer 501 with the reason. The renderer fetches nothing:
only data: URIs are allowed, so report text can never make the server read a local file or call a URL.
"""
import logging
import time

log = logging.getLogger("ses")
MAX_BYTES = 20_000_000


class PdfUnavailable(RuntimeError):
    """PDF export cannot run here; str(e) is the reason shown to the user."""


def _weasyprint():
    try:
        import weasyprint
        import weasyprint.urls  # noqa: F401
        return weasyprint
    except ImportError:
        raise PdfUnavailable("WeasyPrint not installed")
    except OSError as e:  # the Python package is there but Pango/HarfBuzz are not
        raise PdfUnavailable(f"Pango not found ({type(e).__name__})")


def available() -> tuple[bool, str]:
    try:
        _weasyprint()
        return True, ""
    except PdfUnavailable as e:
        return False, str(e)


def refuse_urls(url: str, *args, **kwargs):
    """WeasyPrint url_fetcher (function form, WeasyPrint < 66): data: URIs only. No file://, http(s):// or
    relative paths."""
    if url.startswith("data:"):
        from weasyprint.urls import default_url_fetcher
        return default_url_fetcher(url, *args, **kwargs)
    raise ValueError(f"external resource refused in PDF export: {url[:80]}")


def _fetcher(wp):
    """The fetcher in the form this WeasyPrint expects: a URLFetcher subclass from 66 on, else the function."""
    base = getattr(wp.urls, "URLFetcher", None) if hasattr(wp, "urls") else None
    if base is None:
        return refuse_urls

    class DataOnly(base):
        def fetch(self, url, headers=None):
            if not str(url).startswith("data:"):
                raise ValueError(f"external resource refused in PDF export: {str(url)[:80]}")
            return super().fetch(url, headers)
    return DataOnly(allowed_protocols=("data",), fail_on_errors=False)


def html_to_pdf(html: str, *, title: str, run_id: str) -> bytes:
    wp = _weasyprint()
    t0 = time.perf_counter()
    try:
        doc = wp.HTML(string=html, base_url=None, url_fetcher=_fetcher(wp)).render(presentational_hints=True)
        doc.metadata.title = title
        doc.metadata.authors = []  # never a person's name
        data = doc.write_pdf()
    except OSError as e:
        raise PdfUnavailable(f"Pango not found ({type(e).__name__})")
    if len(data) > MAX_BYTES:
        raise PdfUnavailable("report too large")
    log.info("report pdf rendered", extra={"fields": {"run_id": run_id, "bytes": len(data), "pages": len(doc.pages),
                                                      "seconds": round(time.perf_counter() - t0, 2)}})
    return data

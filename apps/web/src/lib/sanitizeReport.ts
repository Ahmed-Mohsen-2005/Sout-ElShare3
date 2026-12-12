// The decision report is HTML built by the API. It is shown in a sandboxed frame without allow-scripts, so any
// script in it is dead and the browser logs "Blocked script execution". Strip all active content first; printing is
// done from the parent page. A future report that needs scripts (charts) must be opened in a new tab instead.

const ACTIVE_TAGS = "script, noscript, iframe, object, embed, button.print";

/** Remove scripts, embeds, on* handlers, javascript: URLs and the in-report print button. Browser only (DOMParser). */
export function sanitizeReport(html: string): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll(ACTIVE_TAGS).forEach((el) => el.remove());
  doc.querySelectorAll("*").forEach((el) => {
    for (const a of Array.from(el.attributes)) {
      const name = a.name.toLowerCase();
      if (name.startsWith("on")) el.removeAttribute(a.name);
      else if ((name === "href" || name === "src" || name === "action") && /^\s*javascript:/i.test(a.value)) el.removeAttribute(a.name);
    }
  });
  // Links leave the frame in a new tab (the sandbox allows popups only for this).
  doc.querySelectorAll("a[href]").forEach((a) => { a.setAttribute("target", "_blank"); a.setAttribute("rel", "noopener"); });
  return "<!DOCTYPE html>" + doc.documentElement.outerHTML;
}

/** True when the HTML still holds anything that would run as script. */
export function hasActiveContent(html: string): boolean {
  const doc = new DOMParser().parseFromString(html, "text/html");
  if (doc.querySelector("script, noscript, iframe, object, embed")) return true;
  return Array.from(doc.querySelectorAll("*")).some((el) => Array.from(el.attributes).some((a) =>
    a.name.toLowerCase().startsWith("on") || (/^(href|src|action)$/i.test(a.name) && /^\s*javascript:/i.test(a.value))));
}

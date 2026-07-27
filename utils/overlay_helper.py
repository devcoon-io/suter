"""Work around the app's lingering Angular Material CDK overlay backdrops.

After a ``mat-option`` is chosen, the app leaves the dropdown's **transparent**
CDK backdrop in the DOM for a moment. That backdrop sits on top of the form and
intercepts the click on the *next* control, so chained dropdown selections
(application → lead source → template → category → …) hang with
``Locator.click: Timeout`` even though the target element is visible and enabled.

The app's floating chat-assistant mascot (``app-chat-assistant`` →
``button.chat-launcher.chat-robot-tab``, docked to the right edge on every page)
is a second, permanent source of the same failure: Playwright reports the target
as "visible, enabled and stable" and then loses the click to
``… chat-launcher … subtree intercepts pointer events``. No test exercises the
chat widget, so it is neutralised globally too — previously each affected test
worked around it locally.

``install_overlay_neutralizer(context)`` injects a stylesheet that disables the
transparent backdrop's *and* the chat launcher's pointer interception. The option panels themselves live
in the (unaffected) ``.cdk-overlay-pane``, and Angular Material still closes a
panel when an option is picked or on Escape — only the stray *outside-click via
the transparent backdrop* stops blocking real clicks. Install it right after
``browser.new_context(...)`` so every page in the context is covered.

``robust_select`` / ``dismiss_overlays`` are belt-and-braces helpers for a
single mat-select when you want explicit control instead of the global fix.
"""

# Runs before page scripts on every navigation; the SPA keeps the <style> after
# the first DOMContentLoaded, and a hard navigation simply re-adds it.
_NEUTRALIZER_JS = (
    "document.addEventListener('DOMContentLoaded', function () {"
    "  if (document.head && !document.head.querySelector('style[data-overlay-neutralizer]')) {"
    "    var s = document.createElement('style');"
    "    s.setAttribute('data-overlay-neutralizer', '1');"
    "    s.textContent = '.cdk-overlay-backdrop.cdk-overlay-transparent-backdrop"
    "{pointer-events:none !important;}"
    " app-chat-assistant,.chat-launcher,.chat-robot-tab"
    "{pointer-events:none !important;}';"
    "    document.head.appendChild(s);"
    "  }"
    "});"
)


def install_overlay_neutralizer(context) -> None:
    """Neutralise transparent CDK overlay backdrops for every page in ``context``."""
    try:
        context.add_init_script(_NEUTRALIZER_JS)
    except Exception:
        # Never let a test-infra convenience break the test itself.
        pass


def dismiss_overlays(page, settle_ms: int = 400) -> None:
    """Close any open CDK overlay (transparent backdrop) via Escape."""
    try:
        if page.locator(".cdk-overlay-backdrop").count() > 0:
            page.keyboard.press("Escape")
            page.wait_for_timeout(settle_ms)
    except Exception:
        pass


def robust_select(page, trigger_selector, option_text=None, option_selector=None, timeout=10000):
    """Open a mat-select reliably and optionally pick an option.

    Dismisses lingering overlays, waits for the trigger to be visible, clicks it
    (retrying until ``aria-expanded`` flips to true), then clicks the requested
    option. Pass either ``option_text`` (matched with ``mat-option:has-text``)
    or an explicit ``option_selector``.
    """
    dismiss_overlays(page)
    trigger = page.locator(trigger_selector).first
    trigger.wait_for(state="visible", timeout=timeout)
    for _ in range(4):
        try:
            trigger.click(timeout=5000)
        except Exception:
            dismiss_overlays(page)
            continue
        page.wait_for_timeout(500)
        if (trigger.get_attribute("aria-expanded") or "").lower() == "true":
            break
        dismiss_overlays(page)
    if option_selector:
        page.locator(option_selector).first.click(timeout=timeout)
    elif option_text is not None:
        page.locator(f'mat-option:has-text("{option_text}")').first.click(timeout=timeout)

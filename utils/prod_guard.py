"""Block production (bt.sutertechnologies.com) for every Playwright browser context.

Hard rule: tests run against staging only. TestSession already routes
production to abort, but many older tests launch Chromium themselves. Since
SILO-2339 the sidebar renders tenant logos, and several staging tenants store
their logo as a production URL, so any test that shows the sidebar would
otherwise fetch from production.

Importing this module (config.credentials and utils.helpers do it) patches the
sync Playwright API once per process so that every new browser context, every
`browser.new_page()` and every persistent context aborts requests to
production before any navigation happens.
"""

PROD_URL_PATTERN = "**://bt.sutertechnologies.com/**"


def _abort(route):
    route.abort()


def guard_context(context):
    """Install the production block on one BrowserContext (idempotent)."""
    if not getattr(context, "_suter_prod_guard", False):
        context.route(PROD_URL_PATTERN, _abort)
        try:
            context._suter_prod_guard = True
        except Exception:
            pass
    return context


def install() -> None:
    try:
        from playwright.sync_api._generated import Browser, BrowserType
    except Exception:  # Playwright not installed: nothing to guard
        return
    if getattr(Browser, "_suter_prod_guard_installed", False):
        return

    orig_new_context = Browser.new_context
    orig_new_page = Browser.new_page
    orig_persistent = BrowserType.launch_persistent_context

    def new_context(self, *args, **kwargs):
        return guard_context(orig_new_context(self, *args, **kwargs))

    def new_page(self, *args, **kwargs):
        page = orig_new_page(self, *args, **kwargs)
        guard_context(page.context)
        return page

    def launch_persistent_context(self, *args, **kwargs):
        return guard_context(orig_persistent(self, *args, **kwargs))

    Browser.new_context = new_context
    Browser.new_page = new_page
    BrowserType.launch_persistent_context = launch_persistent_context
    Browser._suter_prod_guard_installed = True


install()

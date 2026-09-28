"""Auto-imported at interpreter startup when the repo root is on PYTHONPATH.

Python imports ``sitecustomize`` automatically during startup, before any test
code runs. That is the only hook that reliably catches every test in this
suite, because tests launch their browser three different ways:

    utils.helpers.launch_browser(...)          # the shared helper
    p.chromium.launch(...)                     # raw, inside the test
    TestSession(...)                           # the context manager

A hook installed inside ``launch_browser`` misses the raw callers entirely --
which is exactly what happened on the first attempt: ``run_suite --adaptive``
reported byte-identical timings because ``test_weather_check_set`` calls
``p.chromium.launch`` directly and never touches the helper.

Activated only by the ``SUTER_ADAPTIVE_WAITS=1`` environment variable that
``run_suite.py --adaptive`` sets, so a normal run is completely unaffected and
this file is inert for anyone not opting in.
"""

import os

if os.environ.get("SUTER_ADAPTIVE_WAITS") == "1":
    try:
        from utils.wait_helper import install_adaptive_waits

        install_adaptive_waits()
    except Exception as exc:  # noqa: BLE001
        # Never break a test run because the optimisation failed to load.
        print(f"[adaptive] sitecustomize could not install adaptive waits: {exc}")

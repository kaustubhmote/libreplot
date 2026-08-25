#!/usr/bin/env python3
"""Connect to LibreOffice and invoke one Basic macro through UNO."""

from __future__ import annotations

import argparse
import sys
import time


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--timeout", required=True, type=float)
    parser.add_argument("--macro-url", required=True)
    parser.add_argument("--visible", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    import uno
    from com.sun.star.connection import NoConnectException

    local_context = uno.getComponentContext()
    resolver = local_context.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local_context
    )
    connection = (
        f"uno:socket,host=127.0.0.1,port={args.port};urp;StarOffice.ComponentContext"
    )
    deadline = time.monotonic() + args.timeout
    while True:
        try:
            context = resolver.resolve(connection)
            break
        except NoConnectException:
            if time.monotonic() >= deadline:
                print(f"timed out while connecting to {connection}", file=sys.stderr)
                return 1
            time.sleep(0.1)

    factory = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.script.provider.MasterScriptProviderFactory", context
    )
    provider = factory.createScriptProvider("")
    script = provider.getScript(args.macro_url)
    script.invoke((args.visible,), (), ())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

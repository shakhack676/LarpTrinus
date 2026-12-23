"""Capture cursor policy. Never changes the local pointer."""
HIDDEN=1

def portal_cursor_options(available):
    # ScreenCast v2+ exposes AvailableCursorModes as a bitmask.
    # Older portals default to hidden when cursor_mode is omitted.
    if available is None: return {}
    if not available & HIDDEN:
        raise RuntimeError('O portal não oferece captura sem cursor')
    return {'cursor_mode':('u',HIDDEN)}

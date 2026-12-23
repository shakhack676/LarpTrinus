"""Viewport calculations for keyboard focus and minimum-size layouts."""
def focus_fraction(top,bottom,viewport,total,current):
    if total<=viewport or viewport<=0: return 0.
    offset=current*total
    if top<offset: offset=top
    elif bottom>offset+viewport: offset=bottom-viewport
    return max(0.,min((total-viewport)/total,offset/total))


def nav_columns(width,count):
    return min(5,count) if width<1080 else count

"""Coordinate an explicitly linked video and tracking session."""
class SessionLink:
    def __init__(self): self.linked=False
    def activate(self,video_running,start_video,set_tracking,stop_video=lambda:None):
        already=video_running()
        if not already and not start_video(): return False
        if set_tracking(True) is False:
            if not already: stop_video()
            return False
        self.linked=True
        return True
    def video_stopped(self,set_tracking):
        if self.linked:
            set_tracking(False)
            self.linked=False

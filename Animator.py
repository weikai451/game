import pygame


class AnimatedSprite:
    def __init__(self):
        self.animation = {}
        self.current_state = ""
        self.current_frames = 0.0
        self.finished = False
        self._fallback_surf = None

    def _get_fallback(self):
        if self._fallback_surf is None:
            self._fallback_surf = pygame.Surface((32, 32), pygame.SRCALPHA)
        return self._fallback_surf

    def load_animation(self, state_name, sheet_path, total_frames, scale_ratio):
        sprite_sheet = pygame.image.load(sheet_path).convert_alpha()
        frames = []
        n_frames = max(1, int(total_frames))
        sw, sh = sprite_sheet.get_size()
        frame_width = max(1, sw // n_frames)
        total_height = max(1, sh)

        for i in range(n_frames):
            crop_x = i * frame_width
            if crop_x + frame_width > sw:
                break
            rect = pygame.Rect(crop_x, 0, frame_width, total_height)
            frame_subsurface = sprite_sheet.subsurface(rect).copy()

            if scale_ratio != 1:
                new_width = max(1, int(round(frame_width * scale_ratio)))
                new_height = max(1, int(round(total_height * scale_ratio)))
                frame_subsurface = pygame.transform.scale(
                    frame_subsurface, (new_width, new_height)
                ).convert_alpha()

            frames.append(frame_subsurface)

        if not frames:
            frames.append(self._get_fallback())
        self.animation[state_name] = frames

    def play(self, state_name, force_reset=False):
        if state_name not in self.animation and self.animation:
            state_name = next(iter(self.animation))
        if self.current_state != state_name or force_reset:
            self.current_state = state_name
            self.current_frames = 0.0
            self.finished = False

    def update_get_image(self, speed, dt_scale=1.0, loop=True):
        """
        更新動畫幀並回傳當前 Surface（強制邊界鉗制，杜絕 KeyError / IndexError / NaN）。
        """
        current_list = self.animation.get(self.current_state)
        if not current_list:
            if self.animation:
                self.current_state = next(iter(self.animation))
                current_list = self.animation[self.current_state]
            if not current_list:
                return self._get_fallback()

        n = len(current_list)
        step = float(speed) * max(0.0, float(dt_scale))
        if step == step:  # guard NaN
            self.current_frames += step
        if self.current_frames < 0.0 or self.current_frames != self.current_frames:
            self.current_frames = 0.0

        if self.current_frames >= n:
            if loop:
                self.current_frames %= n
                self.finished = False
            else:
                self.current_frames = float(n - 1)
                self.finished = True

        idx = max(0, min(n - 1, int(self.current_frames)))
        return current_list[idx]

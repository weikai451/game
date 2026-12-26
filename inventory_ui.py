"""
Minimalist INDIE CROSS Inventory & Charm Equip UI ([B] key toggle).

Visual style mirrors MainMenu & SaveSlotMenu:
  - Translucent void backdrop (#07080F)
  - Cyan (#00D8FF) & Crimson (#E62E4D) pixel borders
  - Pixel Font with antialias=False
  - Rotating 4-point cross-star selection cursor
"""

import math
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio
from charms import CHARM_DEFS, CHARM_ORDER, draw_charm_icon, draw_key_icon


class InventoryUI:
    def __init__(self):
        self.open_flag = False
        self.selected_idx = 0
        self.elapsed = 0.0
        self.cols = 4

        self.title_font = get_pixel_font(38)
        self.label_font = get_pixel_font(18)
        self.name_font = get_pixel_font(22)
        self.small_font = get_pixel_font(15)

        self.cyan = (0, 216, 255)
        self.crimson = (230, 46, 77)
        self.white = (242, 248, 255)
        self.dim = (108, 114, 136)
        self._shade_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._shade_surf.fill((7, 8, 15, 205))
        self._panel_bg_surf = pygame.Surface((680, 566), pygame.SRCALPHA)
        self._panel_bg_surf.fill((10, 13, 24, 240))

    def open(self):
        self.open_flag = True
        self.selected_idx = 0
        get_audio().play_sfx("prompt_pop")

    def close(self):
        self.open_flag = False
        get_audio().play_sfx("prompt_pop")

    def update(self, dt):
        self.elapsed += dt

    def _star_points(self, cx, cy, outer_r, inner_r, rot_rad=0.0):
        pts = []
        for i in range(8):
            ang = rot_rad + i * (math.pi * 0.25)
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
        return pts

    def _panel_rect(self):
        w, h = 680, 566
        return pygame.Rect((WIDTH - w) // 2, (HEIGHT - h) // 2, w, h)

    def _equipped_slot_rect(self, i, max_slots=3):
        panel = self._panel_rect()
        sw, sh, gap = 78, 78, 24
        total_w = max_slots * sw + (max_slots - 1) * gap
        start_x = panel.centerx - total_w // 2
        return pygame.Rect(start_x + i * (sw + gap), panel.y + 108, sw, sh)

    def _grid_cell_rect(self, idx):
        panel = self._panel_rect()
        cw, ch, gap = 86, 86, 20
        total_w = self.cols * cw + (self.cols - 1) * gap
        start_x = panel.centerx - total_w // 2
        row = idx // self.cols
        col = idx % self.cols
        return pygame.Rect(start_x + col * (cw + gap), panel.y + 236 + row * (ch + gap), cw, ch)

    def _visible_charm_ids(self):
        # Show all registered charms (locked if not yet owned), padded visually to 4 slots min
        ids = list(CHARM_ORDER)
        for cid in CHARM_DEFS:
            if cid not in ids:
                ids.append(cid)
        return ids

    def handle_event(self, event, player):
        """Returns 'CLOSE' when user closes inventory via B or ESC."""
        charm_ids = self._visible_charm_ids()
        n = max(1, len(charm_ids))
        self.selected_idx = max(0, min(n - 1, self.selected_idx))

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_b, pygame.K_ESCAPE):
                self.close()
                return "CLOSE"
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.selected_idx = (self.selected_idx - 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.selected_idx = (self.selected_idx + 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected_idx = (self.selected_idx - self.cols) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected_idx = (self.selected_idx + self.cols) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._toggle_selected(player, charm_ids[self.selected_idx])

        elif event.type == pygame.MOUSEMOTION:
            for i in range(len(charm_ids)):
                if self._grid_cell_rect(i).collidepoint(event.pos):
                    if self.selected_idx != i:
                        self.selected_idx = i
                        get_audio().play_sfx("prompt_pop")
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Click equipped slot to unequip directly
            max_slots = int(getattr(player, "max_charm_slots", 3))
            equipped = list(getattr(player, "equipped_charms", []))
            for i in range(min(max_slots, len(equipped))):
                if self._equipped_slot_rect(i, max_slots).collidepoint(event.pos):
                    player.toggle_equip_charm(equipped[i])
                    get_audio().play_sfx("sheathe")
                    return None
            # Click charm grid cell to equip / unequip
            for i, cid in enumerate(charm_ids):
                if self._grid_cell_rect(i).collidepoint(event.pos):
                    self.selected_idx = i
                    self._toggle_selected(player, cid)
                    return None

        return None

    def _toggle_selected(self, player, charm_id):
        if charm_id not in getattr(player, "owned_charms", []):
            get_audio().play_sfx("block")
            return
        ok = player.toggle_equip_charm(charm_id)
        get_audio().play_sfx("sheathe" if ok else "block")

    def draw(self, screen, player, key_state="none"):
        # Semi-transparent abyssal void backdrop (reused cached buffers)
        screen.blit(self._shade_surf, (0, 0))

        panel = self._panel_rect()
        screen.blit(self._panel_bg_surf, panel.topleft)
        pygame.draw.rect(screen, self.cyan, panel, 2, border_radius=4)
        # Inner crimson accent corner lines
        pygame.draw.line(screen, self.crimson, (panel.left + 12, panel.top + 12), (panel.left + 44, panel.top + 12), 2)
        pygame.draw.line(screen, self.crimson, (panel.right - 44, panel.bottom - 12), (panel.right - 12, panel.bottom - 12), 2)

        # Heading
        red_s = self.title_font.render("CHARMS", False, self.crimson)
        cyan_s = self.title_font.render("CHARMS", False, self.cyan)
        main_s = self.title_font.render("CHARMS", False, self.white)
        screen.blit(red_s, red_s.get_rect(center=(panel.centerx - 2, panel.y + 42 + 1)))
        screen.blit(cyan_s, cyan_s.get_rect(center=(panel.centerx + 2, panel.y + 42 + 1)))
        screen.blit(main_s, main_s.get_rect(center=(panel.centerx, panel.y + 42)))

        # Section 1: EQUIPPED (3 slots)
        eq_lbl = self.label_font.render("EQUIPPED", False, (170, 185, 215))
        screen.blit(eq_lbl, eq_lbl.get_rect(center=(panel.centerx, panel.y + 88)))

        max_slots = int(getattr(player, "max_charm_slots", 3))
        equipped = list(getattr(player, "equipped_charms", []))
        owned = set(getattr(player, "owned_charms", []))
        for i in range(max_slots):
            sr = self._equipped_slot_rect(i, max_slots)
            has_item = i < len(equipped)
            border = CHARM_DEFS[equipped[i]]["accent_color"] if (has_item and equipped[i] in CHARM_DEFS) else (58, 66, 92)
            pygame.draw.rect(screen, (16, 22, 38) if has_item else (12, 15, 26), sr, border_radius=4)
            pygame.draw.rect(screen, border, sr, 2, border_radius=4)
            if has_item:
                draw_charm_icon(screen, equipped[i], sr.inflate(-18, -18), locked=False, elapsed=self.elapsed)

        # Divider
        pygame.draw.line(screen, (42, 52, 76), (panel.x + 48, panel.y + 206), (panel.right - 48, panel.y + 206), 1)
        grid_lbl = self.label_font.render("COLLECTION", False, (170, 185, 215))
        screen.blit(grid_lbl, grid_lbl.get_rect(center=(panel.centerx, panel.y + 220)))

        # Section 2: CHARMS grid
        charm_ids = self._visible_charm_ids()
        for i, cid in enumerate(charm_ids):
            cr = self._grid_cell_rect(i)
            is_sel = i == self.selected_idx
            is_owned = cid in owned
            is_eq = cid in equipped
            accent = CHARM_DEFS[cid]["accent_color"] if cid in CHARM_DEFS else self.cyan

            fill_col = (18, 28, 48) if (is_sel and is_owned) else (13, 16, 28)
            border_col = self.cyan if is_sel else (accent if is_eq else (54, 62, 86))
            pygame.draw.rect(screen, fill_col, cr, border_radius=4)
            pygame.draw.rect(screen, border_col, cr, 3 if is_sel else 2, border_radius=4)

            draw_charm_icon(screen, cid, cr.inflate(-20, -20), locked=(not is_owned), elapsed=self.elapsed)

            if is_eq:
                # Tiny corner 'E' badge marking equipped status
                badge = pygame.Rect(cr.right - 19, cr.top + 4, 15, 15)
                pygame.draw.rect(screen, accent, badge, border_radius=2)
                b_txt = self.small_font.render("E", False, (8, 12, 22))
                screen.blit(b_txt, b_txt.get_rect(center=badge.center))

            if is_sel:
                star_r = 7.0 + 1.5 * math.sin(self.elapsed * 6.0)
                pts = self._star_points(cr.left - 12, cr.centery, star_r, 2.2, rot_rad=self.elapsed * 2.2)
                pygame.draw.polygon(screen, self.cyan if is_owned else self.dim, pts)

        # Section 2b: Independent KEY ITEMS Strip (does NOT occupy any of the 3 Charm slots!)
        key_box = pygame.Rect(panel.x + 42, panel.y + 340, panel.width - 84, 62)
        pygame.draw.rect(screen, (11, 14, 24), key_box, border_radius=4)
        k_state = str(key_state or "none")
        if k_state == "throne_key":
            k_border = (228, 188, 102)
            k_name = "THRONE KEY"
            k_desc = "UNLOCKS THE THRONE ROOM"
            k_col = (242, 206, 118)
        elif k_state == "flesh_key":
            k_border = (230, 46, 77)
            k_name = "FLESH KEY"
            k_desc = "OPENS THE THRONE ROOM BY BLOOD"
            k_col = (255, 118, 134)
        elif k_state == "unknown":
            k_border = (195, 68, 92)
            k_name = "??? KEY"
            k_desc = "AN UNKNOWN KEY..."
            k_col = (224, 212, 224)
        else:
            k_border = (48, 56, 78)
            k_name = "NO KEY ITEMS"
            k_desc = ""
            k_col = self.dim
        pygame.draw.rect(screen, k_border, key_box, 2 if k_state != "none" else 1, border_radius=4)
        k_tag = self.small_font.render("KEY ITEMS", False, (160, 176, 206))
        screen.blit(k_tag, (key_box.x + 12, key_box.y + 6))
        slot_r = pygame.Rect(key_box.x + 122, key_box.y + 10, 42, 42)
        pygame.draw.rect(screen, (16, 18, 30), slot_r, border_radius=3)
        pygame.draw.rect(screen, k_border, slot_r, 1, border_radius=3)
        if k_state in ("unknown", "throne_key", "flesh_key"):
            draw_key_icon(screen, k_state, slot_r.inflate(-6, -6), elapsed=self.elapsed)
            kn_s = self.name_font.render(k_name, False, k_col)
            kd_s = self.small_font.render(k_desc, False, (206, 214, 232))
            screen.blit(kn_s, (slot_r.right + 16, key_box.y + 10))
            screen.blit(kd_s, (slot_r.right + 16, key_box.y + 38))
        else:
            kn_s = self.small_font.render(k_name, False, self.dim)
            screen.blit(kn_s, kn_s.get_rect(midleft=(slot_r.right + 16, key_box.centery)))

        # Section 3: Concise selected charm info box
        info_box = pygame.Rect(panel.x + 42, panel.bottom - 124, panel.width - 84, 78)
        pygame.draw.rect(screen, (8, 11, 20), info_box, border_radius=4)
        pygame.draw.rect(screen, (48, 58, 84), info_box, 1, border_radius=4)

        sel_id = charm_ids[self.selected_idx]
        cdef = CHARM_DEFS.get(sel_id, {})
        if sel_id in owned:
            state_tag = "[EQUIPPED]" if sel_id in equipped else "[ENTER: EQUIP]"
            title_col = cdef.get("accent_color", self.cyan)
            name_surf = self.name_font.render(f"{cdef.get('name', sel_id.upper())}", False, title_col)
            src_surf = self.small_font.render(f"FROM {cdef.get('boss_source', '?')}   {state_tag}", False, (190, 205, 225))
            desc_surf = self.small_font.render(cdef.get("effect_desc", ""), False, self.white)
            screen.blit(name_surf, (info_box.x + 16, info_box.y + 10))
            screen.blit(src_surf, src_surf.get_rect(topright=(info_box.right - 16, info_box.y + 14)))
            screen.blit(desc_surf, (info_box.x + 16, info_box.y + 44))
        else:
            lock_surf = self.name_font.render("LOCKED", False, self.dim)
            hint_str = cdef.get("unlock_hint") or f"DEFEAT {cdef.get('boss_source', 'BOSS')}"
            hint_surf = self.small_font.render(hint_str, False, (125, 132, 156))
            screen.blit(lock_surf, lock_surf.get_rect(center=(info_box.centerx, info_box.y + 26)))
            screen.blit(hint_surf, hint_surf.get_rect(center=(info_box.centerx, info_box.y + 54)))

        footer = self.small_font.render("[ENTER] EQUIP / UNEQUIP   [B / ESC] CLOSE", False, (130, 142, 168))
        screen.blit(footer, footer.get_rect(center=(panel.centerx, panel.bottom - 22)))

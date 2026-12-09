import array
import asyncio
import math
import random
import sys
from functools import lru_cache

import pygame

WIDTH, HEIGHT = 960, 640
FPS = 60

BASE_ROUND_TIME = 12.0
ROUND_TIME_STEP = 0.15
MIN_ROUND_TIME = 6.0

BG = (14, 15, 20)
PANEL = (32, 34, 44)
WHITE = (240, 240, 245)
DIM = (88, 91, 105)
YELLOW = (255, 214, 0)
GREEN = (90, 210, 130)
ORANGE = (255, 150, 50)
RED = (235, 80, 80)
ICON_COLORS = [YELLOW, (90, 190, 255), (120, 220, 140), (255, 140, 90), (200, 150, 255), (255, 120, 160)]

CODES = [
    "UDRU", "LRDU", "DDLR",
    "LDRDR", "URRLU", "DLDRU",
    "URDLUR", "DRULDL", "RDLUDR", "LURDLD", "UDRLRU",
    "RURDLDR", "DLURDRL",
    "UDLRUDLR", "RRDLURDL",
]

KEYMAP = {
    pygame.K_UP: "U", pygame.K_w: "U",
    pygame.K_DOWN: "D", pygame.K_s: "D",
    pygame.K_LEFT: "L", pygame.K_a: "L",
    pygame.K_RIGHT: "R", pygame.K_d: "R",
}

SAMPLE_RATE = 44100
pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 512)
pygame.init()


def make_sound(parts):
    samples = array.array("h")
    for f0, f1, dur, vol, square in parts:
        n = max(1, int(SAMPLE_RATE * dur))
        phase = 0.0
        attack = SAMPLE_RATE * 0.004
        for i in range(n):
            t = i / n
            phase += 2 * math.pi * (f0 + (f1 - f0) * t) / SAMPLE_RATE
            wave = math.sin(phase)
            if square:
                wave = 1.0 if wave >= 0 else -1.0
            env = min(1.0, i / attack) * (1.0 - t) ** 1.2
            samples.append(int(32767 * vol * env * wave))
    return pygame.mixer.Sound(buffer=samples.tobytes())


try:
    SND_KEYS = [make_sound([(520 + 55 * i, 700 + 55 * i, 0.05, 0.3, False)]) for i in range(8)]
    SND_WRONG = make_sound([(220, 90, 0.4, 0.3, True)])
    SND_CALL = make_sound([(660, 660, 0.07, 0.3, False), (880, 880, 0.07, 0.3, False), (1320, 1320, 0.14, 0.3, False)])
    SND_CLEAR = make_sound([(523, 523, 0.09, 0.3, False), (659, 659, 0.09, 0.3, False),
                            (784, 784, 0.09, 0.3, False), (1047, 1047, 0.25, 0.3, False)])
    SND_OVER = make_sound([(440, 330, 0.2, 0.3, False), (330, 220, 0.2, 0.3, False), (220, 110, 0.45, 0.3, True)])
except pygame.error:
    SND_KEYS = []
    SND_WRONG = SND_CALL = SND_CLEAR = SND_OVER = None


def play(sound):
    if sound is not None:
        sound.play()


screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Stratagem Rush")
clock = pygame.time.Clock()


@lru_cache(maxsize=None)
def get_font(size, bold=True):
    return pygame.font.SysFont("arial", size, bold=bold)


def draw_text(text, size, color, center, bold=True):
    surf = get_font(size, bold).render(text, True, color)
    screen.blit(surf, surf.get_rect(center=center))


ARROW_SHAPE = [(0, -1), (0.9, -0.1), (0.35, -0.1), (0.35, 1), (-0.35, 1), (-0.35, -0.1), (-0.9, -0.1)]


def draw_arrow(direction, center, size, color):
    cx, cy = center
    r = size / 2
    pts = []
    for x, y in ARROW_SHAPE:
        if direction == "U":
            px, py = x, y
        elif direction == "D":
            px, py = x, -y
        elif direction == "L":
            px, py = y, x
        else:
            px, py = -y, -x
        pts.append((cx + px * r, cy + py * r))
    pygame.draw.polygon(screen, color, pts)


def draw_icon(code, center, size, dim=False):
    key = sum((i + 1) * ord(c) for i, c in enumerate(code))
    base = ICON_COLORS[key % len(ICON_COLORS)]
    shape = (key // len(ICON_COLORS)) % 5
    if dim:
        fill, border, glyph = (24, 26, 34), DIM, DIM
    else:
        fill, border, glyph = PANEL, base, base
    rect = pygame.Rect(0, 0, size, size)
    rect.center = center
    radius = max(4, size // 8)
    pygame.draw.rect(screen, fill, rect, border_radius=radius)
    pygame.draw.rect(screen, border, rect, width=max(2, size // 30), border_radius=radius)

    cx, cy = center
    r = size * 0.26
    ring = max(2, size // 14)
    if shape == 0:
        pygame.draw.circle(screen, glyph, center, int(r))
    elif shape == 1:
        pygame.draw.polygon(screen, glyph, [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)])
    elif shape == 2:
        pygame.draw.polygon(screen, glyph, [(cx, cy - r), (cx + r, cy + r * 0.8), (cx - r, cy + r * 0.8)])
    elif shape == 3:
        t = r * 0.38
        pygame.draw.rect(screen, glyph, (cx - r, cy - t, 2 * r, 2 * t))
        pygame.draw.rect(screen, glyph, (cx - t, cy - r, 2 * t, 2 * r))
    else:
        pygame.draw.rect(screen, glyph, (cx - r, cy - r, 2 * r, 2 * r), width=ring)


def draw_timer(remaining, limit):
    bar_w, bar_h = 700, 26
    x, y = (WIDTH - bar_w) // 2, 560
    frac = max(0.0, min(1.0, remaining / limit))
    color = GREEN if frac > 0.5 else (ORANGE if frac > 0.25 else RED)
    pygame.draw.rect(screen, PANEL, (x, y, bar_w, bar_h), border_radius=13)
    if frac > 0:
        pygame.draw.rect(screen, color, (x, y, int(bar_w * frac), bar_h), border_radius=13)
    draw_text(f"{max(0.0, remaining):.1f}s", 22, WHITE, (WIDTH // 2, y + 48))


def round_time(round_no):
    return max(MIN_ROUND_TIME, BASE_ROUND_TIME - ROUND_TIME_STEP * (round_no - 1))


def make_queue(round_no):
    count = min(5 + round_no, 10)
    max_len = min(8, 4 + round_no)
    pool = [c for c in CODES if len(c) <= max_len]
    queue = []
    while len(queue) < count:
        s = random.choice(pool)
        if queue and s == queue[-1]:
            continue
        queue.append(s)
    return queue


async def main():
    state = "start"
    score = best = 0
    round_no = 1
    queue = []
    progress = 0
    limit = remaining = BASE_ROUND_TIME
    mistakes = 0
    called = 0
    presses = 0
    msg, msg_t = "", 0.0
    flash = pop = 0.0
    interlude_t = 0.0
    interlude_lines = []

    def new_run():
        nonlocal state, score, round_no, called, presses, interlude_t, interlude_lines, msg_t, flash
        score = called = presses = 0
        round_no = 1
        msg_t = flash = 0.0
        state = "interlude"
        interlude_lines = ["ROUND 1", "Get ready!"]
        interlude_t = 1.4

    def start_round():
        nonlocal state, queue, progress, limit, remaining, mistakes
        queue = make_queue(round_no)
        progress = 0
        mistakes = 0
        limit = remaining = round_time(round_no)
        state = "play"

    def round_cleared():
        nonlocal state, score, round_no, interlude_t, interlude_lines
        time_bonus = int(remaining * 10)
        round_bonus = 50 * round_no
        perfect = 100 if mistakes == 0 else 0
        score += time_bonus + round_bonus + perfect
        interlude_lines = [f"ROUND {round_no} CLEAR!", f"Time bonus +{time_bonus}   Round bonus +{round_bonus}"]
        if perfect:
            interlude_lines.append(f"PERFECT +{perfect}")
        round_no += 1
        interlude_lines.append(f"Next: round {round_no} - less time, longer codes")
        interlude_t = 2.6
        state = "interlude"
        play(SND_CLEAR)

    def game_over():
        nonlocal state, best, flash
        state = "over"
        best = max(best, score)
        flash = 1.0
        play(SND_OVER)

    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        pop = max(0.0, pop - dt * 4)
        flash = max(0.0, flash - dt * 2)
        msg_t = max(0.0, msg_t - dt)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                continue
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                running = False
                continue
            if state in ("start", "over"):
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    new_run()
            elif state == "play":
                d = KEYMAP.get(event.key)
                if d is None:
                    continue
                code = queue[0]
                if d == code[progress]:
                    presses += 1
                    score += 5
                    if SND_KEYS:
                        play(SND_KEYS[min(progress, len(SND_KEYS) - 1)])
                    progress += 1
                    if progress == len(code):
                        called += 1
                        score += len(code) * 10
                        queue.pop(0)
                        progress = 0
                        pop = 1.0
                        play(SND_CALL)
                        if not queue:
                            round_cleared()
                else:
                    progress = 0
                    mistakes += 1
                    flash = 0.6
                    msg = f"WRONG!  Correct presses: {presses}"
                    msg_t = 1.4
                    play(SND_WRONG)

        if state == "interlude":
            interlude_t -= dt
            if interlude_t <= 0:
                start_round()
        elif state == "play":
            remaining -= dt
            if remaining <= 0:
                remaining = 0
                game_over()

        screen.fill(BG)

        if state == "start":
            draw_text("STRATAGEM RUSH", 72, YELLOW, (WIDTH // 2, 150))
            draw_text("Enter the arrow codes before the timer runs out", 32, WHITE, (WIDTH // 2, 260), bold=False)
            draw_text("Arrow keys or W / A / S / D", 24, DIM, (WIDTH // 2, 315), bold=False)
            draw_text("A wrong arrow resets the code. Each round is harder.", 24, DIM, (WIDTH // 2, 355), bold=False)
            for i, dname in enumerate("URDL"):
                draw_arrow(dname, (WIDTH // 2 - 150 + i * 100, 450), 56, YELLOW)
            draw_text("Press SPACE to start", 32, GREEN, (WIDTH // 2, 560))

        elif state == "interlude":
            for i, line in enumerate(interlude_lines):
                if i == 0:
                    draw_text(line, 64, YELLOW, (WIDTH // 2, 230))
                else:
                    draw_text(line, 28, WHITE if i == 1 else GREEN, (WIDTH // 2, 230 + 60 * i), bold=False)
            draw_text(f"Score: {score}", 28, DIM, (WIDTH // 2, 560))

        elif state == "play":
            draw_text(f"ROUND {round_no}", 36, YELLOW, (130, 45))
            draw_text(f"SCORE {score}", 36, WHITE, (WIDTH - 150, 45))
            draw_text(f"Correct presses: {presses}", 22, DIM, (WIDTH - 150, 85), bold=False)
            draw_text(f"Left: {len(queue)}", 22, DIM, (130, 85), bold=False)

            code = queue[0]

            draw_icon(code, (WIDTH // 2 - 120, 235), int(150 + 20 * pop))

            draw_text("NEXT", 22, DIM, (WIDTH // 2 + 150, 158))
            for i, s in enumerate(queue[1:4]):
                size = 92 - 14 * i
                draw_icon(s, (WIDTH // 2 + 150 + i * 90, 235), size, dim=True)
            if len(queue) > 1:
                nxt_code = queue[1]
                for i, d in enumerate(nxt_code):
                    x = WIDTH // 2 + 150 - (len(nxt_code) - 1) * 12 + i * 24
                    draw_arrow(d, (x, 305), 18, DIM)

            n = len(code)
            spacing = min(84, 700 // n)
            start_x = WIDTH // 2 - (n - 1) * spacing // 2
            for i, d in enumerate(code):
                color = YELLOW if i < progress else WHITE
                draw_arrow(d, (start_x + i * spacing, 410), 62, color)
                if i == progress:
                    pygame.draw.rect(screen, YELLOW, (start_x + i * spacing - 22, 452, 44, 5), border_radius=2)

            if msg_t > 0:
                draw_text(msg, 32, RED, (WIDTH // 2, 500))

            draw_timer(remaining, limit)

        else:
            draw_text("GAME OVER", 72, RED, (WIDTH // 2, 120))
            draw_text(f"Score: {score}", 56, YELLOW, (WIDTH // 2, 230))
            draw_text(f"Rounds reached: {round_no}", 32, WHITE, (WIDTH // 2, 305), bold=False)
            draw_text(f"Stratagems called: {called}", 32, WHITE, (WIDTH // 2, 350), bold=False)
            draw_text(f"Correct presses: {presses}", 32, WHITE, (WIDTH // 2, 395), bold=False)
            draw_text(f"Best score: {best}", 32, GREEN, (WIDTH // 2, 460))
            draw_text("Press SPACE to play again", 32, GREEN, (WIDTH // 2, 560))

        if flash > 0:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((230, 40, 40, int(90 * flash)))
            screen.blit(overlay, (0, 0))

        pygame.display.flip()
        await asyncio.sleep(0)  # oddaj sterowanie przeglądarce (Pygbag)

    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
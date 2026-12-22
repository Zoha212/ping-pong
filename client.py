from pygame import *
import socket
import json
from threading import Thread

from menu import start_menu

# --- PYGAME НАЛАШТУВАННЯ ---
WIDTH, HEIGHT = 800, 600
init()
screen = display.set_mode((WIDTH, HEIGHT))
settings = start_menu(WIDTH, HEIGHT, screen)
clock = time.Clock()
display.set_caption("Пінг-Понг")

QUICK_CHAT = {
    1: "Гарний удар!",
    2: "Ой!",
    3: "GG :D"
}

BONUS_COLORS = {
    "big": (0, 255, 0),
    "small": (255, 0, 0),
    "speed": (255, 255, 0),
    "invert": (200, 0, 255),
    "second_ball": (0, 255, 255)
}

# --- СЕРВЕР ---
def connect_to_server():
    global settings
    while True:
        try:
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client.connect((settings.host, int(settings.port)))
            buffer = ""
            game_state = {}
            my_id = int(client.recv(24).decode())
            return my_id, game_state, buffer, client
        except:
            settings = start_menu(WIDTH, HEIGHT, screen)


def receive():
    global buffer, game_state, game_over
    while not game_over:
        try:
            data = client.recv(2048).decode()
            buffer += data
            while "\n" in buffer:
                packet, buffer = buffer.split("\n", 1)
                if packet.strip():
                    game_state = json.loads(packet)
        except:
            game_state["winner"] = -1
            break

# --- ШРИФТИ ---
font_win = font.Font(None, 72)
font_main = font.Font(None, 36)
font_small = font.Font(None, 24)

# --- ЗОБРАЖЕННЯ ----
BG_IMG = transform.scale(image.load('images/Board.png'), (WIDTH, HEIGHT))
PLAYER1_IMG = image.load('images/Player1.png')
PLAYER2_IMG = image.load('images/Player2.png')
BALL_IMG = transform.scale(image.load('images/Ball.png'), (20, 20))
SCORE_BAR_LEFT = transform.scale(image.load('images/ScoreBar.png'), (350, 60))
SCORE_BAR_RIGHT = transform.flip(transform.scale(image.load('images/ScoreBar.png'), (350, 60)), True, False)

# --- ЗВУКИ ---
is_start_play_music = False
lose_sound_played = False
mixer.init()
mixer.music.load('sounds/newbattle.wav')
PLATFORM_HIT_SOUND = mixer.Sound('sounds/Fire 4.mp3')
LOSE_SOUND = mixer.Sound('sounds/Game Over.mp3')
PLATFORM_HIT_SOUND.set_volume(settings.volume)
LOSE_SOUND.set_volume(settings.volume)

# --- ГРА ---
game_over = False
you_winner = None
my_id, game_state, buffer, client = connect_to_server()
Thread(target=receive, daemon=True).start()

while True:
    for e in event.get():
        if e.type == QUIT:
            exit()
        if e.type == KEYDOWN:
            # Швидкий чат на 1, 2, 3
            if e.key == K_1:
                client.send(b"CHAT_1\n")
            elif e.key == K_2:
                client.send(b"CHAT_2\n")
            elif e.key == K_3:
                client.send(b"CHAT_3\n")
            # Суперудар на Пробіл
            elif e.key == K_SPACE:
                client.send(b"SMASH\n")

    if "countdown" in game_state and game_state["countdown"] > 0:
        screen.fill((0, 0, 0))
        countdown_text = font_win.render(str(game_state["countdown"]), True, (255, 255, 255))
        screen.blit(countdown_text, (WIDTH // 2 - 20, HEIGHT // 2 - 30))
        display.update()
        is_start_play_music = True
        continue

    if "winner" in game_state and game_state["winner"] is not None:
        screen.fill((20, 20, 20))
        mixer.music.stop()

        if you_winner is None:
            if game_state["winner"] == my_id:
                you_winner = True
            else:
                you_winner = False
                if not lose_sound_played:
                    LOSE_SOUND.play()
                    lose_sound_played = True

        text = "Ти переміг!" if you_winner else "Пощастить наступним разом!"
        win_text = font_win.render(text, True, (255, 215, 0))
        screen.blit(win_text, win_text.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        restart_text = font_win.render('R - рестарт', True, (255, 215, 0))
        screen.blit(restart_text, restart_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 120)))

        display.update()
        keys = key.get_pressed()
        if keys[K_r]:
            client.close()
            settings = start_menu(WIDTH, HEIGHT, screen)
            my_id, game_state, buffer, client = connect_to_server()
            game_over = False
            you_winner = None
            lose_sound_played = False
            Thread(target=receive, daemon=True).start()
        continue

    if game_state:
        screen.blit(BG_IMG, (0, 0))

        # Портали
        draw.rect(screen, (0, 200, 255), (360, 60, 80, 10))
        draw.rect(screen, (255, 100, 0), (360, HEIGHT - 10, 80, 10))

        # Рухомий блок посередині
        blk = game_state.get('block')
        if blk:
            draw.rect(screen, (200, 200, 200), (blk['x'], blk['y'], blk['w'], blk['h']))

        # Бонусна сфера
        bonus = game_state.get('bonus')
        if bonus and bonus.get('active'):
            color = BONUS_COLORS.get(bonus['type'], (255, 255, 255))
            draw.circle(screen, color, (int(bonus['x']), int(bonus['y'])), 18)

        # Ракетки з урахуванням динамічної висоти від бонусів
        p0_h = game_state['paddle_h']['0']
        p1_h = game_state['paddle_h']['1']
        screen.blit(transform.scale(PLAYER1_IMG, (20, p0_h)), (20, game_state['paddles']['0']))
        screen.blit(transform.scale(PLAYER2_IMG, (20, p1_h)), (WIDTH - 40, game_state['paddles']['1']))

        # М'ячі
        screen.blit(BALL_IMG, (game_state['ball']['x'], game_state['ball']['y']))
        if game_state.get('extra_ball'):
            screen.blit(BALL_IMG, (game_state['extra_ball']['x'], game_state['extra_ball']['y']))

        # Панель рахунку
        screen.blit(SCORE_BAR_LEFT, (0, 0))
        screen.blit(SCORE_BAR_RIGHT, (450, 0))
        score_text = font_main.render(f"{game_state['scores'][0]} : {game_state['scores'][1]}", True, (255, 255, 255))
        screen.blit(score_text, (WIDTH // 2 - 25, 20))

        # Кулдаун суперудару (для себе)
        cd = game_state.get('smash_cd', {}).get(str(my_id), 0)
        cd_text = font_small.render(f"Smash: {'ГОТОВО' if cd == 0 else f'{cd}s'}", True, (255, 255, 0))
        screen.blit(cd_text, (10, HEIGHT - 25))

        # Швидкий чат над ракетками
        chat_data = game_state.get('chat', {})
        for pid_str, px in (('0', 20), ('1', WIDTH - 140)):
            msg_id = chat_data.get(pid_str, 0)
            if msg_id in QUICK_CHAT:
                py = game_state['paddles'][pid_str] - 28
                msg_surf = font_small.render(QUICK_CHAT[msg_id], True, (255, 255, 0))
                screen.blit(msg_surf, (px, max(65, py)))

        # Звуки
        if game_state.get('sound_event') == 'platform_hit':
            PLATFORM_HIT_SOUND.play()
    else:
        wating_text = font_main.render("Очікування гравців...", True, (255, 255, 255))
        screen.blit(wating_text, (WIDTH // 2 - 120, HEIGHT // 2))

    display.update()
    clock.tick(60)

    keys = key.get_pressed()
    if keys[K_w]:
        client.send(b"UP\n")
    elif keys[K_s]:
        client.send(b"DOWN\n")

    if is_start_play_music and settings.music_enabled:
        mixer.music.play(-1)
        is_start_play_music = False

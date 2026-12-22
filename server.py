import socket
import json
import threading
import time
import random

WIDTH, HEIGHT = 800, 600
BALL_SPEED = 5
PADDLE_SPEED = 10
COUNTDOWN_START = 3

class GameServer:
    def __init__(self, host='localhost', port=8080):
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.bind((host, port))
        self.server.listen(2)
        print("🎮 Server started")

        self.clients = {0: None, 1: None}
        self.connected = {0: False, 1: False}
        self.lock = threading.Lock()
        self.reset_game_state()
        self.sound_event = None

    def reset_game_state(self):
        self.paddles = {0: 250, 1: 250}
        self.prev_paddles = {0: 250, 1: 250}
        self.paddle_h = {0: 100, 1: 100}
        self.paddle_dy = {0: 0, 1: 0}
        self.scores = [0, 0]

        self.ball = {
            "x": WIDTH // 2,
            "y": HEIGHT // 2,
            "vx": BALL_SPEED * random.choice([-1, 1]),
            "vy": BALL_SPEED * random.choice([-1, 1])
        }
        # Другий м'яч (від бонусу)
        self.extra_ball = None

        # Бонуси
        self.bonus = {
            "active": False,
            "x": WIDTH // 2,
            "y": HEIGHT // 2,
            "type": "speed",
            "next_spawn": time.time() + random.randint(10, 15)
        }
        self.last_hitter = 0
        self.invert = {0: False, 1: False}
        self.effect_end = {0: 0, 1: 0}

        # Суперудар (Пробіл)
        self.smash_ready = {0: 0, 1: 0}
        self.smash_active = {0: False, 1: False}

        # Перешкода (рухомий блок) і портали
        self.block = {"x": 390, "y": 250, "w": 20, "h": 100, "vy": 3}
        self.portal_cooldown = 0

        # Швидкий чат
        self.chat = {0: 0, 1: 0}
        self.chat_end = {0: 0, 1: 0}

        self.countdown = COUNTDOWN_START
        self.game_over = False
        self.winner = None

    def handle_client(self, pid):
        conn = self.clients[pid]
        try:
            while True:
                data = conn.recv(128).decode()
                if not data:
                    break
                with self.lock:
                    for cmd in data.strip().split("\n"):
                        if cmd == "UP":
                            dir_mult = -1 if self.invert[pid] else 1
                            new_y = self.paddles[pid] - PADDLE_SPEED * dir_mult
                            self.paddles[pid] = max(60, min(HEIGHT - self.paddle_h[pid], new_y))
                        elif cmd == "DOWN":
                            dir_mult = -1 if self.invert[pid] else 1
                            new_y = self.paddles[pid] + PADDLE_SPEED * dir_mult
                            self.paddles[pid] = max(60, min(HEIGHT - self.paddle_h[pid], new_y))
                        elif cmd == "SMASH":
                            if time.time() >= self.smash_ready[pid]:
                                self.smash_active[pid] = True
                        elif cmd in ("CHAT_1", "CHAT_2", "CHAT_3"):
                            self.chat[pid] = int(cmd[-1])
                            self.chat_end[pid] = time.time() + 2.0
        except:
            pass
        finally:
            with self.lock:
                self.connected[pid] = False
                self.game_over = True
                self.winner = 1 - pid
                print(f"Гравець {pid} відключився. Переміг гравець {1 - pid}.")

    def broadcast_state(self):
        now = time.time()
        state = json.dumps({
            "paddles": self.paddles,
            "paddle_h": self.paddle_h,
            "ball": self.ball,
            "extra_ball": self.extra_ball,
            "scores": self.scores,
            "countdown": max(self.countdown, 0),
            "winner": self.winner if self.game_over else None,
            "sound_event": self.sound_event,
            "bonus": self.bonus,
            "block": self.block,
            "invert": self.invert,
            "chat": {str(i): self.chat[i] if now < self.chat_end[i] else 0 for i in (0, 1)},
            "smash_cd": {str(i): max(0, round(self.smash_ready[i] - now, 1)) for i in (0, 1)}
        }) + "\n"
        for pid, conn in self.clients.items():
            if conn:
                try:
                    conn.sendall(state.encode())
                except:
                    self.connected[pid] = False

    def move_ball(self, b, is_main=True):
        now = time.time()
        b['x'] += b['vx']
        b['y'] += b['vy']

        # Портали зверху і знизу в центрі екрану
        in_portal_x = 360 <= b['x'] <= 440
        if in_portal_x and now > self.portal_cooldown:
            if b['y'] <= 65:
                b['y'] = HEIGHT - 35
                self.portal_cooldown = now + 0.5
                return
            elif b['y'] >= HEIGHT - 25:
                b['y'] = 75
                self.portal_cooldown = now + 0.5
                return

        # Відскок від стін
        if b['y'] <= 60 or b['y'] >= HEIGHT - 20:
            b['vy'] *= -1

        # Відскок від рухомого блоку посередині
        bx, by, bw, bh = self.block["x"], self.block["y"], self.block["w"], self.block["h"]
        if bx <= b['x'] + 20 and b['x'] <= bx + bw and by <= b['y'] + 20 and b['y'] <= by + bh:
            b['vx'] *= -1

        # Відскок від лівої ракетки (гравець 0)
        if b['x'] <= 40 and b['vx'] < 0 and self.paddles[0] <= b['y'] + 10 <= self.paddles[0] + self.paddle_h[0]:
            b['vx'] = abs(b['vx'])
            b['vy'] += self.paddle_dy[0] * 0.4  # Закручування (Spin)
            self.last_hitter = 0
            if self.smash_active[0]:
                b['vx'] = min(18, b['vx'] * 2)
                self.smash_active[0] = False
                self.smash_ready[0] = now + 5.0
            self.sound_event = 'platform_hit'

        # Відскок від правої ракетки (гравець 1)
        elif b['x'] >= WIDTH - 60 and b['vx'] > 0 and self.paddles[1] <= b['y'] + 10 <= self.paddles[1] + self.paddle_h[1]:
            b['vx'] = -abs(b['vx'])
            b['vy'] += self.paddle_dy[1] * 0.4  # Закручування (Spin)
            self.last_hitter = 1
            if self.smash_active[1]:
                b['vx'] = max(-18, b['vx'] * 2)
                self.smash_active[1] = False
                self.smash_ready[1] = now + 5.0
            self.sound_event = 'platform_hit'

        # Обмежуємо вертикальну швидкість
        b['vy'] = max(-12, min(12, b['vy']))

        # Гол
        if b['x'] < 0:
            self.scores[1] += 1
            if is_main:
                self.reset_ball()
            else:
                self.extra_ball = None
        elif b['x'] > WIDTH:
            self.scores[0] += 1
            if is_main:
                self.reset_ball()
            else:
                self.extra_ball = None

    def ball_logic(self):
        while self.countdown > 0:
            time.sleep(1)
            with self.lock:
                self.countdown -= 1
                self.broadcast_state()

        while not self.game_over:
            with self.lock:
                now = time.time()

                # Рахуємо швидкість ракеток для Spin
                for i in (0, 1):
                    self.paddle_dy[i] = self.paddles[i] - self.prev_paddles[i]
                    self.prev_paddles[i] = self.paddles[i]

                # Рухаємо блок посередині
                self.block["y"] += self.block["vy"]
                if self.block["y"] <= 70 or self.block["y"] + self.block["h"] >= HEIGHT - 10:
                    self.block["vy"] *= -1

                # Спавн бонусу
                if not self.bonus["active"] and now >= self.bonus["next_spawn"]:
                    self.bonus["active"] = True
                    self.bonus["x"] = WIDTH // 2
                    self.bonus["y"] = random.randint(120, HEIGHT - 120)
                    self.bonus["type"] = random.choice(["big", "small", "speed", "invert", "second_ball"])

                # Перевірка влучання в бонус
                if self.bonus["active"]:
                    dx = abs(self.ball["x"] - self.bonus["x"])
                    dy = abs(self.ball["y"] - self.bonus["y"])
                    if dx < 30 and dy < 30:
                        self.bonus["active"] = False
                        self.bonus["next_spawn"] = now + random.randint(10, 15)
                        t = self.bonus["type"]
                        opp = 1 - self.last_hitter

                        if t == "big":
                            self.paddle_h[self.last_hitter] = 150
                            self.effect_end[self.last_hitter] = now + 7
                        elif t == "small":
                            self.paddle_h[opp] = 60
                            self.effect_end[opp] = now + 7
                        elif t == "speed":
                            self.ball["vx"] *= 1.5
                            self.ball["vy"] *= 1.5
                        elif t == "invert":
                            self.invert[opp] = True
                            self.effect_end[opp] = now + 5
                        elif t == "second_ball":
                            self.extra_ball = {
                                "x": WIDTH // 2,
                                "y": HEIGHT // 2,
                                "vx": -self.ball["vx"],
                                "vy": self.ball["vy"]
                            }

                # Скидання ефектів бонусів
                for i in (0, 1):
                    if now > self.effect_end[i]:
                        self.paddle_h[i] = 100
                        self.invert[i] = False

                # Рухаємо м'ячі
                self.move_ball(self.ball, is_main=True)
                if self.extra_ball:
                    self.move_ball(self.extra_ball, is_main=False)

                if self.scores[0] >= 10:
                    self.game_over = True
                    self.winner = 0
                elif self.scores[1] >= 10:
                    self.game_over = True
                    self.winner = 1

                self.broadcast_state()
                self.sound_event = None
            time.sleep(0.016)

    def reset_ball(self):
        self.ball = {
            "x": WIDTH // 2,
            "y": HEIGHT // 2,
            "vx": BALL_SPEED * random.choice([-1, 1]),
            "vy": BALL_SPEED * random.choice([-1, 1])
        }

    def accept_players(self):
        for pid in [0, 1]:
            print(f"Очікуємо гравця {pid}...")
            conn, _ = self.server.accept()
            self.clients[pid] = conn
            conn.sendall((str(pid) + "\n").encode())
            self.connected[pid] = True
            print(f"Гравець {pid} приєднався")
            threading.Thread(target=self.handle_client, args=(pid,), daemon=True).start()

    def run(self):
        while True:
            self.accept_players()
            self.reset_game_state()
            threading.Thread(target=self.ball_logic, daemon=True).start()

            while not self.game_over and all(self.connected.values()):
                time.sleep(0.1)

            print(f"Гравець {self.winner} переміг!")
            time.sleep(5)

            for pid in [0, 1]:
                try:
                    self.clients[pid].close()
                except:
                    pass
                self.clients[pid] = None
                self.connected[pid] = False

GameServer().run()

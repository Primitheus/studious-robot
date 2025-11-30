import os
import sys
import math
import pygame
import neat
import random

# --- ARCH LINUX / HYPRLAND FIXES ---
os.environ["SDL_VIDEODRIVER"] = "wayland"

# --- CONSTANTS & SETTINGS ---
WIDTH, HEIGHT = 1000, 800
GEN = 0
MAX_FITNESS = 0 
BEST_PATH_EVER = [] 
LAST_GEN_BEST_PATH = [] 

# Default User Settings
class GameSettings:
    def __init__(self):
        self.fps = 60
        self.zombie_count_mult = 1.0
        self.zombie_speed_mult = 1.0
        self.show_trails = True

USER_SETTINGS = GameSettings()

# --- UI CLASSES ---
class Slider:
    def __init__(self, x, y, w, h, min_val, max_val, initial, label):
        self.rect = pygame.Rect(x, y, w, h)
        self.min_val = min_val
        self.max_val = max_val
        self.val = initial
        self.label = label
        self.dragging = False
        self.handle_rect = pygame.Rect(0, y - 5, 10, h + 10)
        self.update_handle()

    def update_handle(self):
        # Map value to x position
        ratio = (self.val - self.min_val) / (self.max_val - self.min_val)
        self.handle_rect.centerx = self.rect.x + (self.rect.width * ratio)

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            if self.handle_rect.collidepoint(event.pos) or self.rect.collidepoint(event.pos):
                self.dragging = True
        elif event.type == pygame.MOUSEBUTTONUP:
            self.dragging = False
        elif event.type == pygame.MOUSEMOTION:
            if self.dragging:
                mouse_x = event.pos[0]
                ratio = (mouse_x - self.rect.x) / self.rect.width
                ratio = max(0, min(1, ratio))
                self.val = self.min_val + (self.max_val - self.min_val) * ratio
                self.update_handle()

    def draw(self, win, font):
        # Draw Label
        label_surf = font.render(f"{self.label}: {self.val:.2f}", True, (200, 200, 200))
        win.blit(label_surf, (self.rect.x, self.rect.y - 25))
        
        # Draw Line
        pygame.draw.rect(win, (100, 100, 100), self.rect)
        # Draw Handle
        pygame.draw.rect(win, (0, 255, 200), self.handle_rect)

class Button:
    def __init__(self, x, y, w, h, text):
        self.rect = pygame.Rect(x, y, w, h)
        self.text = text
        self.color = (50, 150, 50)
        self.hover_color = (80, 200, 80)
        self.is_hovered = False

    def draw(self, win, font):
        color = self.hover_color if self.is_hovered else self.color
        pygame.draw.rect(win, color, self.rect, border_radius=5)
        text_surf = font.render(self.text, True, (255, 255, 255))
        text_rect = text_surf.get_rect(center=self.rect.center)
        win.blit(text_surf, text_rect)

    def check_click(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.is_hovered = self.rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN:
            if self.is_hovered:
                return True
        return False

# --- GAME CLASSES ---

class Zombie:
    def __init__(self, z_type="chaser"):
        self.type = z_type 
        # Force spawn strictly at edges to prevent "center camping"
        edge = random.choice([0, 1, 2, 3]) 
        
        if edge == 0: # Top
            self.x = random.randint(0, WIDTH)
            self.y = -20
        elif edge == 1: # Bottom
            self.x = random.randint(0, WIDTH)
            self.y = HEIGHT + 20
        elif edge == 2: # Left
            self.x = -20
            self.y = random.randint(0, HEIGHT)
        else: # Right
            self.x = WIDTH + 20
            self.y = random.randint(0, HEIGHT)
            
        self.rect = pygame.Rect(self.x, self.y, 20, 20)
        
        # Apply Speed Multiplier from User Settings
        base_speed = 1.0
        if self.type == "chaser":
            base_speed = 3.5
            self.color = (255, 50, 50)
        elif self.type == "drunk":
            base_speed = 4.5 
            self.color = (255, 140, 0) 
            self.wander_angle = random.uniform(0, 6.28)
        elif self.type == "swarmer":
            base_speed = 2.5 
            self.color = (180, 20, 20) 
        
        self.speed = base_speed * USER_SETTINGS.zombie_speed_mult

    def move(self, survivors, all_zombies, grace_active):
        current_speed = self.speed
        if grace_active:
            current_speed = 0.5 

        sep_x, sep_y = 0, 0
        neighbors = 0
        for other in all_zombies:
            if other == self: continue
            dist = math.hypot(self.x - other.x, self.y - other.y)
            if dist == 0: dist = 0.001
            if dist < 30: 
                sep_x += (self.x - other.x) / dist
                sep_y += (self.y - other.y) / dist
                neighbors += 1
        if neighbors > 0:
            sep_x /= neighbors
            sep_y /= neighbors

        target_x, target_y = 0, 0
        nearest = None
        min_dist = float('inf')
        for s in survivors:
            if not s.alive: continue
            d = math.hypot(s.x - self.x, s.y - self.y)
            if d < min_dist:
                min_dist = d
                nearest = s
        
        if nearest:
            if self.type == "drunk":
                self.wander_angle += random.uniform(-0.5, 0.5)
                target_x = (nearest.x - self.x) * 0.3 + math.cos(self.wander_angle) * 50
                target_y = (nearest.y - self.y) * 0.3 + math.sin(self.wander_angle) * 50
            else:
                target_x = nearest.x - self.x
                target_y = nearest.y - self.y

        target_mag = math.hypot(target_x, target_y)
        if target_mag > 0:
            target_x /= target_mag
            target_y /= target_mag

        sep_weight = 2.0 if self.type == "swarmer" else 1.0
        move_x = target_x + (sep_x * sep_weight)
        move_y = target_y + (sep_y * sep_weight)
        
        move_mag = math.hypot(move_x, move_y)
        if move_mag > 0:
            move_x = (move_x / move_mag) * current_speed
            move_y = (move_y / move_mag) * current_speed

        self.x += move_x
        self.y += move_y
        
        if not grace_active:
            self.x = max(0, min(self.x, WIDTH))
            self.y = max(0, min(self.y, HEIGHT))
            
        self.rect.topleft = (self.x, self.y)

    def draw(self, win):
        pygame.draw.circle(win, self.color, (int(self.x+10), int(self.y+10)), 10)
        # Zombie glowing eye
        pygame.draw.circle(win, (255, 200, 200), (int(self.x+10), int(self.y+10)), 3)


class Survivor:
    def __init__(self, genome_id):
        self.id = genome_id
        self.x = WIDTH / 2 + random.randint(-50, 50)
        self.y = HEIGHT / 2 + random.randint(-50, 50)
        self.angle = random.randint(0, 360) 
        self.base_speed = 5
        self.rect = pygame.Rect(self.x, self.y, 10, 10)
        self.alive = True
        self.radars = [] 
        self.color = (0, 255, 100)
        
        self.stamina = 100
        self.max_stamina = 100
        self.is_sprinting = False
        self.sprint_cooldown_timer = 0 
        
        self.is_shouting = False
        self.shout_cooldown = 0
        
        self.path = [] 
        self.path_timer = 0
        self.fitness = 0 

    def get_data(self, survivors):
        inputs = self.radars[:]
        inputs.append(self.stamina / self.max_stamina)
        
        loudest_vol = 0
        shout_angle = 0
        closest_shouter = None
        min_dist = 300 
        
        for s in survivors:
            if s == self or not s.alive or not s.is_shouting: continue
            dist = math.hypot(s.x - self.x, s.y - self.y)
            if dist < min_dist:
                min_dist = dist
                closest_shouter = s

        if closest_shouter:
            loudest_vol = (300 - min_dist) / 300
            target_rad = math.atan2(closest_shouter.y - self.y, closest_shouter.x - self.x)
            my_rad = math.radians(self.angle)
            angle_diff = target_rad - my_rad
            angle_diff = (angle_diff + math.pi) % (2 * math.pi) - math.pi
            shout_angle = angle_diff / math.pi

        inputs.append(loudest_vol)
        inputs.append(shout_angle)
        return inputs

    def draw_radar(self, win, zombies):
        angles = [-90, -45, 0, 45, 90]
        self.radars = [] 

        for a in angles:
            angle_rad = math.radians(self.angle + a)
            start_x, start_y = self.x, self.y
            max_length = 250 
            
            step_x = math.cos(angle_rad)
            step_y = math.sin(angle_rad)
            
            curr_x, curr_y = start_x, start_y
            current_dist = 0
            hit_type = "safe" 

            while current_dist < max_length:
                curr_x += step_x * 15 
                curr_y += step_y * 15
                current_dist += 15
                
                if curr_x <= 0 or curr_x >= WIDTH or curr_y <= 0 or curr_y >= HEIGHT:
                    hit_type = "wall"
                    break
                
                for z in zombies:
                    if z.rect.collidepoint(curr_x, curr_y):
                        hit_type = "zombie"
                        break
                if hit_type == "zombie": break
            
            self.radars.append((max_length - current_dist) / max_length)
            
            # Optional: Draw Radar Lines (can be distracting, keeping it subtle)
            # end_pos = (start_x + step_x * current_dist, start_y + step_y * current_dist)
            # pygame.draw.line(win, (20, 20, 20), (start_x, start_y), end_pos, 1)

    def move(self, output):
        if output[0] > 0.5: self.angle -= 6
        if output[1] > 0.5: self.angle += 6
        
        current_speed = self.base_speed
        
        if self.sprint_cooldown_timer > 0:
            self.sprint_cooldown_timer -= 1

        wants_to_sprint = output[2] > 0.5
        
        if wants_to_sprint:
            if self.sprint_cooldown_timer == 0 and self.stamina > 10:
                self.is_sprinting = True
                current_speed = self.base_speed * 1.8 
                self.stamina -= 2 
            else:
                self.is_sprinting = False 
        else:
            if self.is_sprinting:
                 self.sprint_cooldown_timer = 60 
            self.is_sprinting = False
            if self.stamina < self.max_stamina:
                self.stamina += 0.3

        self.is_shouting = False
        if self.shout_cooldown > 0:
            self.shout_cooldown -= 1
        elif output[3] > 0.5:
            self.is_shouting = True
            self.shout_cooldown = 30 

        rad = math.radians(self.angle)
        self.x += math.cos(rad) * current_speed
        self.y += math.sin(rad) * current_speed

        clamped_x = max(5, min(self.x, WIDTH - 5))
        clamped_y = max(5, min(self.y, HEIGHT - 5))
        if clamped_x != self.x or clamped_y != self.y:
            self.alive = False 
        self.x = clamped_x
        self.y = clamped_y
            
        self.path_timer += 1
        if self.path_timer > 3: # Higher frequency path for smoother look
            self.path.append((int(self.x), int(self.y)))
            if len(self.path) > 40: # Limit trail length
                self.path.pop(0)
            self.path_timer = 0

        self.rect.topleft = (self.x, self.y)

    def draw(self, win, zombies):
        self.draw_radar(win, zombies)
        
        # --- NEW TRAIL LOGIC (Fading Gradient) ---
        if USER_SETTINGS.show_trails and len(self.path) > 2:
            points = self.path
            for i in range(len(points) - 1):
                # Calculate fade: 0 is old (dark), last is new (bright)
                progress = i / len(points)
                
                # Fading Green Color
                green_val = int(progress * 255)
                trail_color = (0, green_val, int(green_val/2))
                
                pygame.draw.line(win, trail_color, points[i], points[i+1], 2)

        rad = math.radians(self.angle)
        
        if self.is_sprinting:
             exhaust_x = self.x - math.cos(rad) * 15
             exhaust_y = self.y - math.sin(rad) * 15
             pygame.draw.circle(win, (0, 255, 255), (int(exhaust_x), int(exhaust_y)), 4)

        if self.is_shouting:
            pygame.draw.circle(win, (255, 255, 255), (int(self.x), int(self.y)), 40, 1)

        p1 = (self.x + math.cos(rad) * 12, self.y + math.sin(rad) * 12)
        p2 = (self.x + math.cos(rad + 2.4) * 12, self.y + math.sin(rad + 2.4) * 12)
        p3 = (self.x + math.cos(rad - 2.4) * 12, self.y + math.sin(rad - 2.4) * 12)
        
        # Stamina Bar
        bar_color = (255, 255, 0)
        if self.sprint_cooldown_timer > 0:
            bar_color = (150, 150, 150)
            
        pygame.draw.rect(win, (50, 50, 50), (self.x-10, self.y-15, 20, 4))
        pygame.draw.rect(win, bar_color, (self.x-10, self.y-15, 20 * (self.stamina/100), 4))
        pygame.draw.polygon(win, self.color, [p1, p2, p3])

# --- HELPER FUNCTIONS ---

def draw_ui(win, survivors, frame_count, zombies, top_fitness, grace_period_timer):
    panel = pygame.Surface((250, 180))
    panel.set_alpha(180)
    panel.fill((0, 0, 0))
    win.blit(panel, (10, 10))
    
    font = pygame.font.SysFont("monospace", 16)
    bold_font = pygame.font.SysFont("monospace", 18, bold=True)
    
    win.blit(bold_font.render(f"GENERATION: {GEN}", True, (255, 255, 255)), (20, 20))
    win.blit(font.render(f"Survivors: {len(survivors)}", True, (0, 255, 100)), (20, 50))
    win.blit(font.render(f"Zombies:   {len(zombies)}", True, (255, 100, 100)), (20, 70))
    win.blit(font.render(f"Best Run:  {int(MAX_FITNESS)}", True, (255, 215, 0)), (20, 100))
    win.blit(font.render(f"Sim FPS:   {int(USER_SETTINGS.fps)}", True, (100, 200, 255)), (20, 120))
    
    time_left = round((1500 - frame_count) / 60, 1)
    win.blit(bold_font.render(f"TIME: {time_left}s", True, (255, 255, 255)), (20, 150))

    if grace_period_timer > 0:
        secs = math.ceil(grace_period_timer / 60)
        big_font = pygame.font.SysFont("arial", 80, bold=True)
        text = big_font.render(f"SCATTER! {secs}", True, (255, 100, 100))
        text_rect = text.get_rect(center=(WIDTH/2, HEIGHT/2 - 50))
        win.blit(text, text_rect)

def run_menu():
    pygame.init()
    win = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Setup Simulation")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("monospace", 24)

    # Widgets
    s_fps = Slider(WIDTH//2 - 150, 200, 300, 10, 30, 240, 60, "Sim Speed (FPS)")
    s_z_count = Slider(WIDTH//2 - 150, 300, 300, 10, 0.5, 3.0, 1.0, "Zombie Count Multiplier")
    s_z_speed = Slider(WIDTH//2 - 150, 400, 300, 10, 0.5, 2.0, 1.0, "Zombie Speed Multiplier")
    
    btn_start = Button(WIDTH//2 - 100, 600, 200, 50, "START SIMULATION")

    running = True
    while running:
        clock.tick(60)
        win.fill((20, 20, 30))
        
        # Title
        title = pygame.font.SysFont("arial", 40, bold=True).render("GENETIC ODYSSEY SETUP", True, (0, 255, 200))
        win.blit(title, (WIDTH//2 - title.get_width()//2, 80))

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            
            s_fps.handle_event(event)
            s_z_count.handle_event(event)
            s_z_speed.handle_event(event)
            
            if btn_start.check_click(event):
                # Save settings
                USER_SETTINGS.fps = s_fps.val
                USER_SETTINGS.zombie_count_mult = s_z_count.val
                USER_SETTINGS.zombie_speed_mult = s_z_speed.val
                running = False

        s_fps.draw(win, font)
        s_z_count.draw(win, font)
        s_z_speed.draw(win, font)
        btn_start.draw(win, font)

        pygame.display.flip()

def eval_genomes(genomes, config):
    global GEN, MAX_FITNESS, BEST_PATH_EVER, LAST_GEN_BEST_PATH
    GEN += 1
    
    survivors = []
    nets = []
    ge = []
    zombies = []
    dead_survivors = []

    # Difficulty applied via User Settings
    base_zombies = 5 + int(GEN * 0.8)
    num_zombies = int(base_zombies * USER_SETTINGS.zombie_count_mult)
    
    for _ in range(num_zombies):
        roll = random.random()
        if roll < 0.2: z_type = "drunk"
        elif roll < 0.5: z_type = "swarmer"
        else: z_type = "chaser"
        zombies.append(Zombie(z_type))

    for genome_id, genome in genomes:
        genome.fitness = 0
        net = neat.nn.RecurrentNetwork.create(genome, config) 
        nets.append(net)
        survivors.append(Survivor(genome_id))
        ge.append(genome)

    win = pygame.display.get_surface() # Reuse surface
    clock = pygame.time.Clock()
    graveyard = [] 
    
    run = True
    frame_count = 0
    max_frames = 1500 
    grace_frames = 180 
    
    while run:
        clock.tick(USER_SETTINGS.fps) # User controlled speed
        frame_count += 1
        
        grace_active = False
        if grace_frames > 0:
            grace_frames -= 1
            grace_active = True
        
        # Input Handling
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

        # Update Zombies
        for z in zombies:
            z.move(survivors, zombies, grace_active) 

        current_top_fitness = 0
        
        # Update Survivors
        for i, survivor in enumerate(survivors):
            # Death Check
            for z in zombies:
                if survivor.rect.colliderect(z.rect):
                    survivor.alive = False
                    graveyard.append((survivor.x, survivor.y)) 
                    ge[i].fitness -= 1 
                    break
            
            if not survivor.alive:
                continue 

            # AI Logic
            if len(survivor.radars) == 5:
                inputs = survivor.get_data(survivors) 
                output = nets[i].activate(inputs)
                survivor.move(output)
            
            ge[i].fitness += 0.1
            if survivor.is_shouting:
                 ge[i].fitness -= 0.01

            survivor.fitness = ge[i].fitness
            if ge[i].fitness > current_top_fitness:
                current_top_fitness = ge[i].fitness
            if ge[i].fitness > MAX_FITNESS:
                MAX_FITNESS = ge[i].fitness

        # Cleanup
        for i in range(len(survivors) - 1, -1, -1):
            if not survivors[i].alive:
                dead_survivors.append(survivors[i])
                survivors.pop(i)
                nets.pop(i)
                ge.pop(i)

        # Draw
        win.fill((15, 15, 20))
        
        # Draw "ghost" trails of best runs
        if len(BEST_PATH_EVER) > 1:
            pygame.draw.lines(win, (255, 215, 0), False, BEST_PATH_EVER, 2)
        if len(LAST_GEN_BEST_PATH) > 1:
             pygame.draw.lines(win, (80, 40, 40), False, LAST_GEN_BEST_PATH, 1)

        for gx, gy in graveyard:
             pygame.draw.circle(win, (60, 0, 0), (int(gx), int(gy)), 3)

        for z in zombies: z.draw(win)
        for s in survivors: s.draw(win, zombies)

        draw_ui(win, survivors, frame_count, zombies, current_top_fitness, grace_frames)
        pygame.display.flip()

        if len(survivors) == 0:
            break
        if frame_count > max_frames:
            break

    # Save trails
    all_participants = survivors + dead_survivors
    if len(all_participants) > 0:
        best_of_gen = max(all_participants, key=lambda s: s.fitness)
        LAST_GEN_BEST_PATH = best_of_gen.path[:]
        if best_of_gen.fitness >= MAX_FITNESS:
            BEST_PATH_EVER = best_of_gen.path[:]

def run(config_path):
    # 1. Run the Setup Menu
    run_menu()
    
    # 2. Run NEAT
    config = neat.config.Config(neat.DefaultGenome, neat.DefaultReproduction,
                                neat.DefaultSpeciesSet, neat.DefaultStagnation,
                                config_path)
    p = neat.Population(config)
    p.add_reporter(neat.StdOutReporter(True))
    p.run(eval_genomes, 50)

if __name__ == "__main__":
    local_dir = os.path.dirname(__file__)
    config_path = os.path.join(local_dir, "config-feedforward.txt")
    pygame.font.init()
    run(config_path)
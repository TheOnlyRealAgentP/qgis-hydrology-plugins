// Doom inside another program: no window, no main loop, no exit(). The host calls doom_tick() when it wants a frame, reads the picture, and asks where the player is.
#undef exit
#undef system
#undef atexit
#undef malloc
#undef calloc
#undef realloc
#undef strdup
#undef free
#undef fopen
#undef fclose
#include <setjmp.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "doomgeneric.h"
#include "doomstat.h"
#include "d_player.h"
#include "g_game.h"
#include "p_local.h"
#include "r_state.h"
#include "m_menu.h"
#include "deh_main.h"
#include "d_iwad.h"
#include "d_event.h"
#include "d_loop.h"
#include "m_controls.h"

#define API __attribute__((visibility("default")))

static jmp_buf out;
static int alive = 0, inside = 0, frames = 0;
static char message[512] = "";
char host_folder[1024] = ".";                 // settings and saved games
static struct { int down; unsigned char key; } queue[256];
static unsigned head = 0, tail = 0;

// what the engine holds: memory with a header in front, and open files
typedef struct block { struct block *next, *before; size_t size; size_t pad; } block;
static block all = {&all, &all, 0, 0};
static FILE *files[64];
void *host_malloc(size_t n) {
  block *b = malloc(sizeof(block) + n); if (!b) return NULL;
  b->size = n; b->next = all.next; b->before = &all; all.next->before = b; all.next = b; return b + 1;
}
void *host_calloc(size_t n, size_t each) { if (each && n > (size_t) -1 / 2 / each) return NULL; void *p = host_malloc(n * each); if (p) memset(p, 0, n * each); return p; }
void host_free(void *p) { if (!p) return; block *b = (block *) p - 1; b->next->before = b->before; b->before->next = b->next; free(b); }
void *host_realloc(void *p, size_t n) {
  if (!p) return host_malloc(n);
  void *q = host_malloc(n); if (!q) return NULL;
  size_t had = ((block *) p - 1)->size; memcpy(q, p, had < n ? had : n); host_free(p); return q;
}
char *host_strdup(const char *s) { size_t n = strlen(s) + 1; char *p = host_malloc(n); if (p) memcpy(p, s, n); return p; }
FILE *host_fopen(const char *name, const char *mode) { FILE *f = fopen(name, mode); for (int i = 0; f && i < 64; i++) if (!files[i]) { files[i] = f; break; } return f; }
int host_fclose(FILE *f) { for (int i = 0; i < 64; i++) if (files[i] == f) files[i] = NULL; return fclose(f); }

// engine -> host. exit() and I_Error() come here (see build.sh): the game ends, the app does not.
__attribute__((noreturn)) void host_exit(int code) { if (!message[0]) snprintf(message, sizeof message, "the game ended (%d)", code); alive = 0; if (inside) longjmp(out, 1); for (;;) sleep(1); }
void host_error(const char *text) { snprintf(message, sizeof message, "%s", text); }
void DG_Init() {}
void DG_DrawFrame() {
    for (int i = 0; i < DOOMGENERIC_RESX * DOOMGENERIC_RESY; i++) DG_ScreenBuffer[i] |= 0xff000000u;          // opaque: Qt's ARM code reads the fourth byte even where a format has none
    frames++;
}
void DG_SleepMs(uint32_t ms) { usleep(ms * 1000); }
uint32_t DG_GetTicksMs() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint32_t) (t.tv_sec * 1000 + t.tv_nsec / 1000000); }
void DG_SetWindowTitle(const char *title) { (void) title; }
int DG_GetKey(int *pressed, unsigned char *key) { if (head == tail) return 0; *pressed = queue[tail % 256].down; *key = queue[tail % 256].key; tail++; return 1; }

// host -> engine
API int doom_start(const char *folder, int argc, char **argv) {
  if (alive) return 1;
  snprintf(host_folder, sizeof host_folder, "%s", folder);
  static char *kept[32]; if (argc > 31) argc = 31;
  for (int i = 0; i < argc; i++) kept[i] = host_strdup(argv[i]);
  message[0] = 0; inside = 1; alive = 1;
  if (setjmp(out) == 0) doomgeneric_Create(argc, kept);
  inside = 0; singletics = 1;                                              // one call, one step: the host has the clock
  key_prevweapon = '['; key_nextweapon = ']';
  return alive;
}
// The end: gives back what the engine still holds. Its variables are stale after this, so the host unloads the library.
API void doom_close() { alive = 0; while (all.next != &all) host_free(all.next + 1); for (int i = 0; i < 64; i++) if (files[i]) { fclose(files[i]); files[i] = NULL; } DG_ScreenBuffer = NULL; }
// One step of the game (35 in a second). turn: how far to turn this step, positive is to the right.
API int doom_tick(int turn) {
  if (!alive) return 0;
  if (turn) { event_t e = {ev_mouse, 0, turn, 0}; D_PostEvent(&e); }
  inside = 1; if (setjmp(out) == 0) doomgeneric_Tick(); inside = 0; return alive;
}
API void doom_key(int down, int key) { if (head - tail < 256) { queue[head % 256].down = down; queue[head % 256].key = (unsigned char) key; head++; } }
API const void *doom_picture() { return DG_ScreenBuffer; }
API int doom_width() { return DOOMGENERIC_RESX; }
API int doom_height() { return DOOMGENERIC_RESY; }
API int doom_frames() { return frames; }
API const char *doom_message() { return message; }

// Where things are, in map units (the same numbers the level file uses).
typedef struct { double x, y, z, angle; int health, armor, ammo, kills, items, secrets, total_kills, total_items, total_secrets, episode, map, tics, in_level, dead, weapon, menu, demo; } player_info;
API int doom_player(player_info *p) {
  memset(p, 0, sizeof *p); if (!alive) return 0;
  player_t *q = &players[displayplayer]; mobj_t *m = q->mo;
  p->episode = gameepisode; p->map = gamemap; p->tics = leveltime; p->in_level = gamestate == GS_LEVEL && m; p->menu = menuactive; p->demo = demoplayback;
  if (!p->in_level) return 0;
  p->x = m->x / 65536.; p->y = m->y / 65536.; p->z = m->z / 65536.; p->angle = m->angle * (360. / 4294967296.);
  p->health = q->health; p->armor = q->armorpoints; p->weapon = q->readyweapon; p->ammo = weaponinfo[q->readyweapon].ammo == am_noammo ? -1 : q->ammo[weaponinfo[q->readyweapon].ammo];
  p->kills = q->killcount; p->items = q->itemcount; p->secrets = q->secretcount; p->total_kills = totalkills; p->total_items = totalitems; p->total_secrets = totalsecret; p->dead = q->playerstate == PST_DEAD;
  return 1;
}
typedef struct { double x, y, angle; int type, health, doomednum, monster; } thing_info;
API int doom_things(thing_info *t, int most) {
  int n = 0; if (!alive || gamestate != GS_LEVEL) return 0;
  for (thinker_t *th = thinkercap.next; th && th != &thinkercap && n < most; th = th->next) {
    if (th->function.acp1 != (actionf_p1) P_MobjThinker) continue;
    mobj_t *m = (mobj_t *) th; if (m->player) continue;
    t[n].x = m->x / 65536.; t[n].y = m->y / 65536.; t[n].angle = m->angle * (360. / 4294967296.); t[n].type = m->type; t[n].health = m->health; t[n].doomednum = m->info->doomednum; t[n].monster = (m->flags & MF_COUNTKILL) != 0; n++;
  }
  return n;
}
API void doom_demo(const char *name) { static char kept[9]; if (alive) { snprintf(kept, sizeof kept, "%s", name); G_DeferedPlayDemo(kept); menuactive = 0; } }
API void doom_warp(int skill, int episode, int map) { if (alive) { G_DeferedInitNew(skill, episode, map); menuactive = 0; } }

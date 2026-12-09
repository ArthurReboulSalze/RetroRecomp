/* The X68000's keyboard table (native/x68000_machine/input.c): each host key held alone for a frame, then released, with the
 * scan codes the machine is sent. No ROM, disk or firmware. One line per host key that sends something:
 * "key<id> make=<codes> break=<codes>"; tests/test_x68000_keyboard.py reads them. */
#include <stdio.h>
#include <string.h>

#include "../native/x68000_machine/input.c"

Win68Conf Config;
uint32_t libretro_supports_input_bitmasks;
static unsigned pressed, other;
static char made[64], broken[64];

static int16_t state(unsigned port, unsigned device, unsigned index, unsigned id)
{
   (void)index;
   return port == 0 && device == RETRO_DEVICE_KEYBOARD && id && (id == pressed || id == other);
}
retro_input_state_t input_state_cb = state;

void send_keycode(BYTE code, int flag)
{
   char *out = flag == 2 ? made : broken;
   size_t used = strlen(out);
   snprintf(out + used, 64 - used, "%s%02x", used ? "," : "", code);
}
void Mouse_Event(int param, float dx, float dy) { (void)param; (void)dx; (void)dy; }
int Keyboard_IsSwKeyboard(void) { return 0; }

static void show(const char *name)
{
   if (made[0] || broken[0])
      printf("%s make=%s break=%s\n", name, made, broken);
   made[0] = broken[0] = 0;
}

int main(void)
{
   unsigned id;
   char name[32];
   for (id = 1; id < 320; id++) {
      pressed = id; rr_glue_keyboard_frame();
      pressed = 0; rr_glue_keyboard_frame();
      snprintf(name, sizeof name, "key%u", id);
      show(name);
   }
   /* XF1 while a direction is held: both keys, in the order they were pressed. */
   pressed = RETROK_LEFT; rr_glue_keyboard_frame();
   other = RETROK_F13; rr_glue_keyboard_frame();
   pressed = 0; rr_glue_keyboard_frame();
   other = 0; rr_glue_keyboard_frame();
   show("left_then_xf1");
   return 0;
}

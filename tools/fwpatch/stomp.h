#ifndef STOMP_H
#define STOMP_H
#include "fw.h"
struct stomp_state { u32 magic; u8 active, pending; u16 presses, changes; u8 led; };
extern struct stomp_state stomp;
int stomp_led(int sw);
void hk_led(void);
#endif

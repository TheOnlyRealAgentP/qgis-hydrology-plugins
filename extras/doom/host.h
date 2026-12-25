#pragma once
#include <stdio.h>
#include <stdlib.h>
#ifndef HOST
void host_exit(int code) __attribute__((noreturn)); void host_error(const char *text); extern char host_folder[];
#define exit(code) host_exit(code)
#define system(command) (-1)
#define atexit(f) (0)
#endif

#pragma once
#include <stdio.h>
#include <stdlib.h>
#ifndef HOST
void host_exit(int code) __attribute__((noreturn)); void host_error(const char *text); extern char host_folder[];
#define exit(code) host_exit(code)
#define system(command) (-1)
#define atexit(f) (0)

// Everything the engine allocates or opens is kept in a list, so that closing the game leaves nothing behind.
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
void *host_malloc(size_t n); void *host_calloc(size_t n, size_t each); void *host_realloc(void *p, size_t n); char *host_strdup(const char *s); void host_free(void *p); FILE *host_fopen(const char *name, const char *mode); int host_fclose(FILE *f);
#undef strdup
#define malloc host_malloc
#define calloc host_calloc
#define realloc host_realloc
#define strdup host_strdup
#define free host_free
#define fopen host_fopen
#define fclose host_fclose
#endif

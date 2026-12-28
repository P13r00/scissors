typedef unsigned int u32;
void *memset(void *d, int c, u32 n){ unsigned char *p=d; while(n--) *p++=(unsigned char)c; return d; }
void *memcpy(void *d, const void *s, u32 n){ unsigned char *p=d; const unsigned char *q=s; while(n--) *p++=*q++; return d; }

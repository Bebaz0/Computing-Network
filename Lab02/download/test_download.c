// Testes aos parsers do download.c, sem rede: make test

#define main downloadMain
#include "download.c"
#undef main

#undef NDEBUG
#include <assert.h>

static int replyCode(const char *text)
{
    char reply[REPLY_SIZE];
    FILE *f = fmemopen((void *)text, strlen(text), "r");
    assert(f != NULL);
    int code = readReply(f, reply, sizeof(reply));
    fclose(f);
    return code;
}

int main(void)
{
    Url u;
    assert(parseUrl("ftp://ftp.netlab.fe.up.pt/pub/teste.txt", &u) == 0);
    assert(!strcmp(u.user, "anonymous") && !strcmp(u.password, "anonymous"));
    assert(!strcmp(u.host, "ftp.netlab.fe.up.pt"));
    assert(!strcmp(u.path, "/pub/teste.txt") && !strcmp(u.filename, "teste.txt"));

    assert(parseUrl("ftp://rcom:p%40ss%3a@host/a%20b", &u) == 0);
    assert(!strcmp(u.user, "rcom") && !strcmp(u.password, "p@ss:"));
    assert(!strcmp(u.host, "host") && !strcmp(u.filename, "a b"));
    assert(parseUrl("ftp://host/dir/a@b", &u) == 0); // '@' no path nao e credencial
    assert(!strcmp(u.user, "anonymous") && !strcmp(u.filename, "a@b"));

    const char *invalid[] = {"", "http://host/f", "ftp://host", "ftp://host/", "ftp://host/dir/", "ftp:///f",
                             "ftp://user@host/f", "ftp://:pass@host/f", "ftp://u:p@/f", "ftp://host/f%2",
                             "ftp://host/f%zz", "ftp://host/f%00", "ftp://host/f%0D%0ADELE%20x"};
    for (size_t i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++)
        assert(parseUrl(invalid[i], &u) < 0);
    char tooLong[PATH_SIZE + 32] = "ftp://host/";
    memset(tooLong + 11, 'a', PATH_SIZE);
    assert(parseUrl(tooLong, &u) < 0);

    struct in_addr ip;
    int port;
    assert(parsePasv("227 Entering Passive Mode (193,137,29,15,198,138).", &ip, &port) == 0);
    assert(!strcmp(inet_ntoa(ip), "193.137.29.15") && port == 50826);
    assert(parsePasv("227 193,137,29,15,198,138", &ip, &port) == 0 && port == 50826); // sem texto nem parenteses
    assert(parsePasv("227 Entering Passive Mode (193,137,29,15,198)", &ip, &port) < 0);
    assert(parsePasv("227 Entering Passive Mode (193,137,29,15,198,256)", &ip, &port) < 0);
    assert(parsePasv("227", &ip, &port) < 0);

    assert(replyCode("230 Login successful.\r\n") == 230);
    assert(replyCode("220-Welcome\r\n    See https://x\r\n221 not the end\r\n220-more\r\n220 ok\r\n") == 220);
    assert(replyCode("220-Welcome\r\n") == -1); // ligacao cortada a meio
    assert(replyCode("garbage\r\n") == -1);

    puts("All tests passed");
    return 0;
}

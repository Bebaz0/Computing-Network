// RCOM 2026/2027
//
// Cliente FTP minimo (RFC 959, modo passivo): descarrega um ficheiro para o CWD
// Uso: download ftp://[<user>:<password>@]<host>/<url-path>

#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <netdb.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define FTP_PORT 21
#define FIELD_SIZE 256
#define PATH_SIZE 1024
#define REPLY_SIZE 1024
#define BLOCK_SIZE 65536
#define READ_TIMEOUT 30 // segundos sem receber nada ate desistir

typedef struct
{
    char user[FIELD_SIZE];
    char password[FIELD_SIZE];
    char host[FIELD_SIZE];
    char path[PATH_SIZE];
    const char *filename; // aponta para dentro de path
} Url;

// Termina o programa, indicando a fase que falhou
static _Noreturn void fail(const char *phase, const char *reason)
{
    fprintf(stderr, "Download failed in phase %s: %s\n", phase, reason);
    exit(1);
}

// Copia len caracteres de src para dst, descodificando %XX (RFC 1738).
// Rejeita caracteres de controlo: um %0D%0A permitia injetar comandos FTP.
static int decodeField(char *dst, size_t size, const char *src, size_t len)
{
    size_t n = 0;
    for (size_t i = 0; i < len; i++)
    {
        unsigned char c = src[i];
        if (c == '%')
        {
            if (i + 2 >= len || !isxdigit((unsigned char)src[i + 1]) || !isxdigit((unsigned char)src[i + 2]))
                return -1;
            char hex[3] = {src[i + 1], src[i + 2], '\0'};
            c = strtol(hex, NULL, 16);
            i += 2;
        }
        if (iscntrl(c) || n + 1 >= size)
            return -1;
        dst[n++] = c;
    }
    dst[n] = '\0';
    return 0;
}

// ftp://[<user>:<password>@]<host>/<url-path>
static int parseUrl(const char *str, Url *url)
{
    if (strncasecmp(str, "ftp://", 6) != 0)
        return -1;
    const char *host = str + 6;
    const char *slash = strchr(host, '/');
    if (slash == NULL)
        return -1;

    strcpy(url->user, "anonymous");
    strcpy(url->password, "anonymous");

    // As credenciais acabam no ultimo '@' antes do path
    const char *at = NULL;
    for (const char *p = host; p < slash; p++)
        if (*p == '@')
            at = p;
    if (at != NULL)
    {
        const char *colon = memchr(host, ':', at - host);
        if (colon == NULL || colon == host)
            return -1;
        if (decodeField(url->user, sizeof(url->user), host, colon - host) < 0 ||
            decodeField(url->password, sizeof(url->password), colon + 1, at - colon - 1) < 0)
            return -1;
        host = at + 1;
    }

    if (host == slash || decodeField(url->host, sizeof(url->host), host, slash - host) < 0)
        return -1;

    // Mantemos a '/' inicial, ou seja, o path e absoluto. No RFC 1738 seria relativo
    // a diretoria de login, mas no servidor do NetLab o user rcom entra em /home/rcom
    // e os ficheiros estao em /var/ftp. Em anonimo a diretoria de login e a propria '/'.
    if (decodeField(url->path, sizeof(url->path), slash, strlen(slash)) < 0)
        return -1;
    url->filename = strrchr(url->path, '/') + 1;
    return *url->filename == '\0' ? -1 : 0;
}

// Nome -> endereco IP (baseado em getip.c)
static int resolveHost(const char *host, struct in_addr *ip)
{
    struct hostent *h = gethostbyname(host);
    if (h == NULL || h->h_addrtype != AF_INET)
        return -1;
    memcpy(ip, h->h_addr_list[0], sizeof(*ip));
    return 0;
}

// Abre uma ligacao TCP (baseado em clientTCP.c)
static int connectTo(struct in_addr ip, int port)
{
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr = ip;
    addr.sin_port = htons(port);

    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0)
        return -1;
    struct timeval timeout = {READ_TIMEOUT, 0};
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) < 0 ||
        connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0)
    {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    return fd;
}

// Le uma resposta completa e devolve o codigo (-1 se a ligacao falhar ou a resposta
// for invalida). A ultima linha fica em reply.
// Uma resposta de varias linhas comeca por "220-" e so acaba na linha "220 ".
static int readReply(FILE *control, char *reply, size_t size)
{
    char *line = NULL;
    size_t capacity = 0;
    int code = -1;
    int done = 0;

    while (!done && getline(&line, &capacity, control) > 0)
    {
        line[strcspn(line, "\r\n")] = '\0';
        printf("< %s\n", line);

        int hasCode = isdigit((unsigned char)line[0]) && isdigit((unsigned char)line[1]) &&
                      isdigit((unsigned char)line[2]);
        if (code < 0) // primeira linha
        {
            if (!hasCode)
                break;
            code = atoi(line);
            done = line[3] != '-';
        }
        else
            done = hasCode && atoi(line) == code && line[3] == ' ';
    }

    snprintf(reply, size, "%s", done ? line : "no valid reply from server");
    free(line);
    return done ? code : -1;
}

// Envia um comando (arg pode ser NULL) e devolve o codigo da resposta
static int sendCommand(FILE *control, const char *command, const char *arg, char *reply, size_t size)
{
    char buf[PATH_SIZE + 16];
    int len = snprintf(buf, sizeof(buf), "%s%s%s\r\n", command, arg ? " " : "", arg ? arg : "");

    int isPassword = strcmp(command, "PASS") == 0;
    printf("> %s %s\n", command, isPassword ? "****" : arg ? arg : "");

    if (write(fileno(control), buf, len) != len)
    {
        snprintf(reply, size, "could not send %s: %s", command, strerror(errno));
        return -1;
    }
    return readReply(control, reply, size);
}

// "227 Entering Passive Mode (h1,h2,h3,h4,p1,p2)" -> IP h1.h2.h3.h4, porta p1*256+p2
static int parsePasv(const char *reply, struct in_addr *ip, int *port)
{
    unsigned v[6];
    if (strlen(reply) < 4 ||
        sscanf(reply + 3, "%*[^0-9]%u,%u,%u,%u,%u,%u", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6)
        return -1;
    for (int i = 0; i < 6; i++)
        if (v[i] > 255)
            return -1;
    ip->s_addr = htonl(v[0] << 24 | v[1] << 16 | v[2] << 8 | v[3]);
    *port = v[4] * 256 + v[5];
    return 0;
}

// Grava tudo o que chega pela ligacao de dados ate o servidor a fechar.
// Devolve o numero de bytes, ou -1 em caso de erro (motivo em errno).
static long long receiveFile(int dataFd, FILE *file)
{
    static char buf[BLOCK_SIZE];
    long long total = 0;
    ssize_t n;
    while ((n = read(dataFd, buf, sizeof(buf))) != 0)
    {
        if (n < 0 && errno == EINTR) // Ctrl+Z seguido de fg: voltar a ler
            continue;
        if (n < 0 || fwrite(buf, 1, n, file) != (size_t)n)
            return -1;
        total += n;
    }
    return total;
}

int main(int argc, char *argv[])
{
    if (argc != 2)
    {
        fprintf(stderr, "Usage: %s ftp://[<user>:<password>@]<host>/<url-path>\n", argv[0]);
        return 1;
    }
    setvbuf(stdout, NULL, _IOLBF, 0); // mantem a ordem das mensagens quando o output vai para um log
    signal(SIGPIPE, SIG_IGN); // ligacao cortada: write() devolve erro em vez de matar o processo

    Url url;
    if (parseUrl(argv[1], &url) < 0)
        fail("URL", "expected ftp://[<user>:<password>@]<host>/<url-path>");

    struct in_addr ip;
    if (resolveHost(url.host, &ip) < 0)
        fail("DNS", hstrerror(h_errno));
    printf("* %s is %s\n", url.host, inet_ntoa(ip));

    // Ligacao de controlo
    char reply[REPLY_SIZE];
    int controlFd = connectTo(ip, FTP_PORT);
    if (controlFd < 0)
        fail("CONNECT", strerror(errno));
    FILE *control = fdopen(controlFd, "r");
    if (control == NULL)
        fail("CONNECT", strerror(errno));
    if (readReply(control, reply, sizeof(reply)) != 220)
        fail("CONNECT", reply);

    int code = sendCommand(control, "USER", url.user, reply, sizeof(reply));
    if (code == 331)
        code = sendCommand(control, "PASS", url.password, reply, sizeof(reply));
    if (code != 230)
        fail("LOGIN", reply);

    if (sendCommand(control, "TYPE", "I", reply, sizeof(reply)) != 200)
        fail("TYPE", reply);

    // Ligacao de dados
    int port;
    if (sendCommand(control, "PASV", NULL, reply, sizeof(reply)) != 227 || parsePasv(reply, &ip, &port) < 0)
        fail("PASV", reply);
    printf("* data connection to %s:%d\n", inet_ntoa(ip), port);
    int dataFd = connectTo(ip, port);
    if (dataFd < 0)
        fail("DATA CONNECTION", strerror(errno));

    code = sendCommand(control, "RETR", url.path, reply, sizeof(reply));
    if (code != 150 && code != 125)
        fail("RETR", reply);

    // So criamos o ficheiro depois de o servidor aceitar o pedido
    FILE *file = fopen(url.filename, "wb");
    if (file == NULL)
        fail("TRANSFER", strerror(errno));

    struct timespec start, end;
    clock_gettime(CLOCK_MONOTONIC, &start);
    long long bytes = receiveFile(dataFd, file);
    int error = errno;
    clock_gettime(CLOCK_MONOTONIC, &end);
    if (fclose(file) != 0 && bytes >= 0)
    {
        error = errno;
        bytes = -1;
    }
    close(dataFd);
    if (bytes < 0)
    {
        remove(url.filename);
        fail("TRANSFER", error == EAGAIN ? "timeout, no data received" : strerror(error));
    }

    // O fim dos dados nao prova que o ficheiro veio completo: falta a confirmacao
    code = readReply(control, reply, sizeof(reply));
    if (code != 226 && code != 250)
    {
        remove(url.filename);
        fail("TRANSFER", reply);
    }

    if (sendCommand(control, "QUIT", NULL, reply, sizeof(reply)) != 221)
        fprintf(stderr, "Warning: QUIT: %s\n", reply);
    fclose(control);

    double seconds = (end.tv_sec - start.tv_sec) + (end.tv_nsec - start.tv_nsec) / 1e9;
    printf("Saved %s: %lld bytes in %.3f s (%.2f Mbit/s)\n", url.filename, bytes, seconds,
           seconds > 0 ? bytes * 8 / seconds / 1e6 : 0);
    return 0;
}

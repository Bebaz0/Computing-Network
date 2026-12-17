# Lab 2 — Configuração de uma Rede de Computadores

Redes de Computadores (RCOM) · FEUP · 2026/2027 · Turma 16

Francisco Poeira (up202406330) · Afonso Lima (up202406140) · 17/12/2026

## Resumo

Desenvolveu-se `download`, um cliente FTP em C (RFC 959, modo passivo) que descarrega um ficheiro indicado por um URL do RFC 1738. Configurou-se também, no laboratório I322, uma rede com duas sub-redes IP em *bridges* separadas de um switch MikroTik, um router Linux e um router MikroTik com NAT ligado à rede do laboratório. Em cada experiência guardaram-se os comandos, as tabelas e as capturas, e as respostas às questões do guião baseiam-se nesses registos. Na rede final, a aplicação descarregou uma imagem ISO de 6,5 GB a 94,11 Mbit/s, com o SHA-256 confirmado. Serviu também para observar o ARQ do TCP e o efeito de uma segunda ligação no débito e no RTT.

## 1. Introdução

O trabalho põe em prática a pilha TCP/IP numa rede real (Guião, diap. 2): Ethernet e ARP em cada LAN, IP e encaminhamento entre redes, NAT na fronteira, DNS para os nomes, TCP e FTP nas aplicações. O relatório segue a estrutura do guião (diap. 23). Os comandos completos e as capturas complementares estão nos anexos.

As experiências 1–2 foram feitas na **bancada 7** (3 dez.) e as 3–6 na **bancada 2** (4 e 8 dez.). Como no guião o número da bancada é Y, as redes são `172.16.70.0/24` e `172.16.71.0/24` nas experiências 1–2, e `172.16.20.0/24` e `172.16.21.0/24` nas experiências 3–6.

## 2. Parte 1 — Aplicação de download

### 2.1 Arquitetura

`download ftp://[<user>:<password>@]<host>/<url-path>` (`download/download.c`) usa só sockets POSIX e reaproveita `getip.c` e `clientTCP.c`. O programa é um único fluxo sequencial com uma fase por etapa do protocolo. Se uma fase falhar, termina com `Download failed in phase <FASE>: <motivo>` (Guião, diap. 5).

| Fase | Função | Ação | Resposta |
|-----------------|---------------------|------------------------------------------|-------------|
| URL | `parseUrl` | utilizador, palavra-passe, host e caminho (`anonymous` por omissão) | — |
| DNS | `resolveHost` | `gethostbyname` → IPv4 | — |
| CONNECT | `connectTo` | ligação de controlo à porta 21 | 220 |
| LOGIN | `sendCommand` | `USER`, e `PASS` se pedida | 331, 230 |
| TYPE | `sendCommand` | `TYPE I` (binário) | 200 |
| PASV | `parsePasv` | IP e porta da ligação de dados | 227 |
| DATA CONNECTION | `connectTo` | segunda ligação TCP, aberta pelo cliente | — |
| RETR | `sendCommand` | `RETR <caminho>` | 150/125 |
| TRANSFER | `receiveFile` | lê até EOF e depois exige a confirmação | 226/250 |
| QUIT | `sendCommand` | termina a sessão | 221 |

![Figura 1 – Sessão FTP em modo passivo: mensagens da ligação de controlo (azul) e da ligação de dados (laranja).](imagens/diagrama-ftp.png){width=72%}

### 2.2 Decisões de implementação

- **Respostas de várias linhas.** `readReply` lê a ligação de controlo linha a linha, através de um `FILE*` (`fdopen`). Uma resposta que começa com `ddd-` só termina na linha com o mesmo código seguido de espaço (RFC 959; Guião, diap. 44). Assim, uma resposta partida em vários segmentos TCP é lida corretamente.
- **Modo passivo.** É o cliente que abre as duas ligações, por isso o download funciona atrás do NAT do Rc. `parsePasv` lê os seis números do 227, rejeita valores acima de 255 e calcula a porta como `p1*256 + p2`:

```c
sscanf(reply + 3, "%*[^0-9]%u,%u,%u,%u,%u,%u", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]);
*port = v[4] * 256 + v[5];
```

- **URL.** Descodifica `%XX`, para aceitar por exemplo um `@` na palavra-passe, e rejeita caracteres de controlo, porque um `%0D%0A` injetaria um segundo comando FTP. As credenciais terminam no último `@` antes do caminho. O caminho é enviado com a `/` inicial, ao contrário do RFC 1738 (relativo ao login), porque no servidor do NetLab o utilizador `rcom` entra em `/home/rcom` e os ficheiros estão em `/var/ftp`.
- **Robustez.** `SO_RCVTIMEO` de 30 s. O EOF na ligação de dados não basta: sem o 226, o ficheiro é apagado. O ficheiro só é criado depois de o servidor aceitar o `RETR`. `SIGPIPE` é ignorado, para que uma ligação cortada dê erro e não termine o processo.
- **Testes.** `make test` testa sem rede o *parser* de URL (13 URLs inválidos), `parsePasv` (com o exemplo do guião, porta 50826) e respostas de várias linhas.

### 2.3 Download bem-sucedido

O download de `pipe.txt` no tuxY3, com a rede da experiência 6, gravou 141 B iguais aos obtidos com `curl` (registo completo no Anexo B). A porta de dados é 143 × 256 + 219 = 36827, e a sessão inteira tem 32 pacotes em 17 ms (Figura 2). A aplicação descarregou também a ISO `/pub/ubuntu-26.04-desktop-amd64.iso` completa: 6 518 974 464 B em 554,18 s (94,11 Mbit/s), com o SHA-256 igual ao publicado pela Ubuntu.

![Figura 2 – Mensagens FTP da ligação de controlo (filtro `ftp`, captura no tuxY3).](imagens/parte1-ftp.png){width=100%}

## 3. Parte 2 — Configuração e análise da rede

### 3.0 Topologia e endereçamento

![Figura 3 – Topologia final da bancada Y. As portas do switch são as da bancada 2 (Y = 2).](imagens/diagrama-topologia.png){width=80%}

| Equipamento | Interface | Endereço | Bancada 2 | Rede |
|---|---|---|---|---|
| tuxY3 | if_e1 | 172.16.Y0.1/24 | 172.16.20.1 | bridgeY0 |
| tuxY4 | if_e1 / if_e2 | 172.16.Y0.254 / 172.16.Y1.253 | .20.254 / .21.253 | bridgeY0 / bridgeY1 |
| tuxY2 | if_e1 | 172.16.Y1.1/24 | 172.16.21.1 | bridgeY1 |
| Rc | ether2 / ether1 | 172.16.Y1.254 / 172.16.1.Y9 | .21.254 / 172.16.1.29 | bridgeY1 / laboratório |

Antes de cada experiência retirou-se a configuração deixada por outros grupos (rotas, *bridges* e configuração do router).

### 3.1 Experiência 1 — Configurar uma rede IP

**Objetivo e comandos.** Ligar o tuxY3 (172.16.70.1) e o tuxY4 (172.16.70.254) na mesma sub-rede e observar ARP e ICMP (Guião, diap. 7–8). Comandos: `ifconfig if_e1 172.16.70.1/24 up`, `ping`, `route -n`, `arp -a` e `arp -d`, com captura em if_e1. **Resultados:** 10/10 respostas, RTT ≈ 0,24 ms. A captura tem 1 pedido ARP, 1 resposta ARP, 10 pares ICMP e BPDUs STP do switch (Anexo B, Figura B1).

**Pacotes ARP: o que são e que endereços têm.** O ARP traduz um IPv4 da mesma LAN no endereço MAC. Antes do primeiro ICMP, o tuxY3 envia em *broadcast* "who has 172.16.70.254", de `ec:75:0c:c2:3c:ab` (172.16.70.1) para `ff:ff:ff:ff:ff:ff`, com MAC alvo `00:00:00:00:00:00`, porque é esse o valor desconhecido. A resposta é *unicast* e vem de `ec:75:0c:c2:26:6a` (172.16.70.254). Fica em cache, e por isso a troca só aparece uma vez.

**Pacotes do `ping` e endereços.** ICMP Echo Request (tipo 8) e Echo Reply (tipo 0), com id `0x3dd6` e números de sequência 1–10. Os IP e os MAC são os dos dois tux, porque estão na mesma sub-rede e não há *gateway*.

**ARP, IP ou ICMP? Comprimento?** O campo *Type* da trama Ethernet indica `0x0806` (ARP) ou `0x0800` (IPv4). Num pacote IPv4, o campo *Protocol* com valor `1` indica ICMP (Guião, diap. 28 e 30). O comprimento está no registo de cada trama ("98 bytes on wire") e confirma-se pelos cabeçalhos: 14 (Ethernet) + 84 (*Total Length* do IP), com 84 = 20 + 8 + 56. A resposta ARP recebida tem 60 B, porque tem enchimento até ao mínimo Ethernet.

**Loopback.** `lo` (127.0.0.1/8) é uma interface virtual: o que se envia regressa à própria pilha IP, e os contadores RX e TX são iguais. Permite que processos da mesma máquina comuniquem por TCP/IP e que se teste a pilha sem rede física.

### 3.2 Experiência 2 — Duas bridges no switch

**Objetivo.** Separar a LAN em bridge70 (ether14 do tuxY3 e ether18 do tuxY4, 172.16.70.0/24) e bridge71 (ether24 do tuxY2, 172.16.71.1) (Guião, diap. 9–10).

**Como configurar bridgeY0?** Na consola do switch (Guião, diap. 50): `/interface bridge add name=bridge70`. Depois, para cada porta, `/interface bridge port remove [find interface=ether14]` e `/interface bridge port add bridge=bridge70 interface=ether14`. A porta tem de sair primeiro da *bridge* por omissão, porque só pode pertencer a uma (Anexo B, Figura B2).

**Quantos domínios de broadcast há?** Dois, um por *bridge*. O tuxY3 chega ao tuxY4 (4/4), mas não ao tuxY2. Os pings de *broadcast* só chegam às máquinas da mesma *bridge* (Anexo B, Figuras B3–B4):

| Broadcast | tuxY3 recebe | tuxY4 recebe | tuxY2 recebe |
|---|---|---|---|
| tuxY3 → 172.16.70.255 | 5 | 5 | 0 |
| tuxY2 → 172.16.71.255 | 0 | 0 | 5 |

O STP confirma-o: o tuxY3 e o tuxY4 veem a raiz `c4:ad:34:1c:8b:c8` e o tuxY2 vê a raiz `c4:ad:34:1c:8b:d2`. Ninguém respondeu aos *broadcasts*, porque `icmp_echo_ignore_broadcasts=1` é o valor por omissão.

### 3.3 Experiência 3 — Router em Linux

**Objetivo e comandos.** O tuxY4 encaminha entre bridge20 (if_e1, 172.16.20.254) e bridge21 (if_e2, 172.16.21.253) (Guião, diap. 11–13): `sysctl net.ipv4.ip_forward=1` e `icmp_echo_ignore_broadcasts=0`. No tuxY3, `route add -net 172.16.21.0/24 gw 172.16.20.254`. No tuxY2, `route add -net 172.16.20.0/24 gw 172.16.21.253`. **Resultados:** o tuxY3 chega às duas interfaces do tuxY4 (TTL 64) e ao tuxY2 (TTL 63). Depois de limpar o ARP, capturou-se nas duas interfaces do tuxY4 (Figura 4; if_e1 no Anexo B).

![Figura 4 – Captura em tuxY4 if_e2: ARP e ICMP, com colunas de MAC e TTL.](imagens/exp3-tux24-e2.png){width=100%}

**Rotas e entradas da tabela.** Cada interface cria uma rota direta (`U`, *gateway* 0.0.0.0). As rotas estáticas acima têm `UG`. O tuxY4 não precisa de rotas estáticas, porque está ligado às duas redes. Todos têm rota por omissão pela rede de gestão. Uma entrada tem destino e máscara (o prefixo), *gateway* (próximo salto), *flags*, métrica e interface. O *kernel* escolhe a entrada com o prefixo mais longo (Guião, diap. 29–31).

**Mensagens ARP.** Cada lado só resolve o seu próprio salto. Em if_e1, o tuxY3 pergunta pelo seu *gateway* 172.16.20.254, e não pelo tuxY2. Em if_e2, o tuxY4 pergunta por 172.16.21.1 no mesmo milissegundo em que recebe o primeiro Echo Request. Cerca de 5 s depois aparecem pedidos *unicast* no sentido inverso: são verificações da cache (STALE → PROBE).

**Pacotes ICMP e endereços.** Só Echo Request e Reply (id `0x1427`), iguais nas duas capturas. **Os IP são fim a fim**: 172.16.20.1 ↔ 172.16.21.1 nas duas redes. **Os MAC mudam em cada salto**: tuxY3 ↔ tuxY4-e1 numa rede e tuxY4-e2 ↔ tuxY2 na outra. O router reescreve o cabeçalho Ethernet e decrementa o TTL (64 → 63). O identificador IP (57332) mantém-se.

### 3.4 Experiência 4 — Router comercial e NAT

**Objetivo.** O Rc (MikroTik RB3011) liga a bridge21 (ether2, 172.16.21.254) à rede do laboratório (ether1, 172.16.1.29). Estudam-se as rotas estáticas, o ICMP Redirect e o NAT (Guião, diap. 14–17).

**Rota estática num router comercial.** Depois de `/system reset-configuration` e de atribuir os endereços (Anexo A): `/ip route add dst-address=172.16.20.0/24 gateway=172.16.21.253` e `/ip route add dst-address=0.0.0.0/0 gateway=172.16.1.254` (Guião, diap. 51). O próximo salto tem de estar numa rede diretamente ligada. `/ip route print` mostra estas rotas como `A S`.

**Caminhos com e sem ICMP Redirect.** No tuxY2, a rota para 172.16.20.0/24 passou a apontar para o Rc:

| Caso no tuxY2 | Caminho dos pedidos | traceroute |
|---|---|---|
| via Rc, `accept_redirects=0` | tuxY2 → Rc → tuxY4 → tuxY3, sempre | 3 saltos |
| via tuxY4 | tuxY2 → tuxY4 → tuxY3 | 2 saltos |
| via Rc, `accept_redirects=1` | pings 1–3 via Rc; 4–5 diretamente para o tuxY4 | 2 saltos |

O Rc recebe o pacote em ether2 e tem de o reenviar pela mesma interface para 172.16.21.253, que está na rede do emissor. Por isso, reencaminha o pacote e avisa o emissor com um ICMP Redirect (tipo 5, código 1) (Figura 5). Com `accept_redirects=1`, o tuxY2 guarda uma rota em cache (`<redirected> expires 297sec`), sem alterar a tabela de encaminhamento. As respostas vêm sempre do MAC do tuxY4, porque o tuxY3 volta via tuxY4: o caminho é assimétrico.

![Figura 5 – tuxY2 via Rc com redirects ignorados: o Rc envia um Redirect a cada pedido a partir do segundo.](imagens/exp4-redirect.png){width=100%}

**Configurar NAT e o que faz.** Com `/ip firewall nat add chain=srcnat action=masquerade out-interface=ether1` (Guião, diap. 51). Depois do *reset*, a configuração de fábrica já tem uma regra equivalente (`out-interface-list=WAN`), que foi desativada e reativada com `/ip firewall nat disable 0` / `enable 0`. Nos pacotes que saem por ether1, o NAT troca a origem privada (172.16.20.1) por 172.16.1.29 e guarda a associação. Nas respostas, repõe o destino original.

**Ping ao servidor FTP sem NAT.** Com NAT, 5/5 respostas, com TTL 62 (dois routers). Sem NAT, 100 % de perda: em tuxY4 if_e2 há 5 pedidos e 0 respostas (Anexo B, Figuras B6–B7). O pedido chega ao servidor com origem 172.16.20.1, mas a rede do laboratório não tem rota de regresso para essa rede. Além disso, todas as bancadas usam os mesmos endereços 172.16.Y0.0, que por isso não se podem encaminhar.

### 3.5 Experiência 5 — DNS

**Como configurar o DNS num computador?** Acrescentando `nameserver 10.227.20.3` (`services.netlab.fe.up.pt`, na rede de gestão) a `/etc/resolv.conf` (Guião, diap. 18). O efeito é imediato e o valor tem de ser um endereço IP. Com o ficheiro vazio, `ping ftp.netlab.fe.up.pt` falha (`Name or service not known`), mas `ping 172.16.1.10` funciona. Com o DNS configurado, os três tux resolvem os nomes.

**Pacotes trocados e informação transportada.** Uma *query* e uma *response*, cada uma num datagrama UDP de ou para a porta 53. Ao fazer `ping www.gnu.org`, o tuxY3 enviou as *queries* `A` e `AAAA` em simultâneo e, depois do primeiro Echo, uma `PTR` para mostrar o nome (Anexo B, Figura B8). A *query* leva o identificador (`0x6e4e`), as *flags* (*recursion desired*) e a pergunta (`www.gnu.org`, tipo `A`, classe `IN`). A *response* repete o identificador e a pergunta e acrescenta a resposta: `209.51.188.116`, com TTL de 21 s (Figura B9). O primeiro Echo Request sai 0,3 ms depois da resposta `A`. `ftp.netlab.fe.up.pt` é respondido com autoridade em 0,7 ms, porque a zona é do próprio servidor. `www.gnu.org` demora 50,5 ms e não tem autoridade, o que é consistente com uma resolução recursiva.

### 3.6 Experiência 6 — Ligações TCP

**Objetivo e arquitetura.** Correr o `download` no tuxY3 e analisar as ligações TCP (Guião, diap. 19–21). O servidor chega à bridge21 através do Rc. Depois do switch, o tuxY4 (if_e2) e o tuxY2 têm cada um uma ligação de 100 Mbit/s, o que limita os dados úteis a cerca de 94 Mbit/s (1448 B de dados por 1538 B de tempo de linha). Capturou-se com `tcpdump` (`-s 96` no ISO) em três ensaios: `pipe.txt`; o ISO durante 30 s; e dois downloads em simultâneo, com o tuxY3 de 0 a 75 s e o tuxY2 de 25 a 50 s. As estatísticas por intervalo foram calculadas com `tools/tcpstats.py`.

**Ligações abertas e informação de controlo.** Duas, ambas abertas pelo cliente (Anexo B, Figura B10). A de **controlo** (41216 → 21) leva os comandos e as respostas FTP em texto, incluindo a palavra-passe (Figura 2). A de **dados** (33530 → 36827, a porta do `PASV`) leva só o ficheiro: um segmento de 141 B.

**Fases de uma ligação TCP.**

- **Estabelecimento:** SYN, SYN+ACK e ACK (pacotes 1–3 no controlo, 15–17 nos dados). Negoceia MSS 1460, *window scale*, SACK e *timestamps*.
- **Transferência de dados.**
- **Terminação:** FIN e ACK em cada sentido. Na ligação de dados, o servidor fecha primeiro, e esse EOF marca o fim do ficheiro.

**ARQ do TCP.** O TCP usa janela deslizante com ACKs cumulativos (Slides 03, diap. 38–47). Com SACK, só se retransmite o que falta, como no *Selective Repeat*. Os campos relevantes são *Sequence Number*, *Acknowledgment Number*, *Window* e a opção SACK (Guião, diap. 33). Na captura do ISO (Anexo B, Figura B11) falta o segmento que começa em 254865377. O tuxY3 envia 14 ACKs duplicados com esse `Ack`, cujos blocos SACK vão crescendo. O servidor faz uma **retransmissão rápida**, desencadeada pelos duplicados e não por *timeout* (pacote 58473, 11,2 ms depois, cerca de um RTT). O ACK seguinte salta para 254976873. Em 30 s, todas as falhas foram preenchidas em 15,5 ms ou menos.

**Controlo de congestionamento e débito.** O emissor mantém uma *cwnd* e não tem em trânsito mais de min(*cwnd*, janela do recetor). A *cwnd* cresce em *slow start* e em *congestion avoidance* e é reduzida quando há perda (RFC 5681). Nenhum campo TCP transporta a *cwnd*. Nos pacotes vê-se aquilo a que o emissor reage (ACKs, duplicados, SACK) e os efeitos no débito e no RTT. Sozinho, o download esteve sempre entre 93,6 e 94,7 Mbit/s, sem rampa nem dente de serra, o que é coerente com o mecanismo:

- sem carga, o RTT é cerca de 0,45 ms, e o caminho comporta só cerca de 5 kB (menos de 4 segmentos), por isso fica cheio logo no início;
- a partir daí, aumentar a *cwnd* só alonga a fila, e o dente de serra aparece no RTT (Figura 6a): sobe de 2,7 ms até 11–15 ms, há uma perda e desce para 8–9 ms;
- mesmo reduzida, a janela continua acima dos 5 kB, e por isso o débito não cai. O limite é a *cwnd*, e não o recetor, porque a janela anunciada nunca desce abaixo de 418 KiB depois dos primeiros 0,25 s.

**Efeito de uma segunda ligação TCP.** Quando o tuxY2 começa, o débito do tuxY3 cai de 94,1 para 59,1 Mbit/s e varia entre 59,1 e 92,5 até o tuxY2 terminar. Depois volta logo a 94,1 (Figura 7). O tuxY2 mantém cerca de 94 Mbit/s. Juntos chegam a cerca de 173 Mbit/s, por isso a parte comum do caminho é mais rápida do que 100 Mbit/s e a capacidade não é dividida a meias. A perturbação é sobretudo **atraso**: o RTT do tuxY3 passa de 10,7 para 23,9 ms (Figura 6b), o que é coerente com uma fila partilhada no Rc ou no switch (lei de Little, Slides 04, diap. 15–17). Com o mesmo valor de *cwnd*, um RTT maior dá menos débito e mais tempo para recuperar de cada perda. Vê-se o ciclo típico de subida até à perda: 59 → 92 Mbit/s entre os 25 e os 30 s, e 77 Mbit/s aos 31 s. Numa repetição, o resultado foi 94,1 → 76,8 → 94,1 Mbit/s.

Nos três períodos, o tuxY3 teve 94,1, 79,4 e 94,1 Mbit/s de média, com RTT de 10,7, 23,9 e 10,8 ms. O número de perdas por segundo não aumentou (1,8 → 0,6), mas cada perda gerou mais ACKs duplicados (10 → 36), porque havia mais dados em trânsito.

![Figura 6 – RTT medido no recetor: (a) tuxY3 sozinho, de 50 em 50 ms; (b) dois downloads, de segundo a segundo.](imagens/exp6-rtt.png){width=80%}

![Figura 7 – Débito útil por segundo das ligações de dados do tuxY3 e do tuxY2 (`exp6/logs/stats-two-*.txt`).](imagens/exp6-two-throughput.png){width=80%}

## 4. Conclusões

A aplicação cumpre o caso de uso do guião: lê URLs do RFC 1738, segue o RFC 959 em modo passivo, trata respostas de várias linhas e indica a fase em que falhou. Na rede do laboratório funcionou com ficheiros pequenos e com uma ISO de 6,5 GB verificada por SHA-256, e o NAT do Rc não a afetou. As capturas confirmaram que o ARP resolve endereços só dentro de cada LAN, que as *bridges* delimitam os domínios de *broadcast*, que um router mantém os IP e troca os MAC e o TTL, que o ICMP Redirect corrige um *gateway* mal escolhido sem mexer na tabela de encaminhamento, que sem NAT os endereços privados não têm caminho de regresso e que o DNS resolve os nomes antes de qualquer outro tráfego. No TCP, as perdas foram recuperadas por retransmissão rápida, sem *timeouts*. Como o produto débito × atraso é muito pequeno, o controlo de congestionamento notou-se sobretudo no RTT. Uma segunda ligação reduziu o débito da primeira em cerca de 16 %, sobretudo por atraso de fila. Para saber se essa fila está no Rc ou no switch seria preciso capturar também nesses equipamentos.

A contribuição dos dois elementos foi igual: ambos participámos no desenvolvimento da aplicação FTP e na execução e análise das experiências. A maior dificuldade não foi a configuração prevista no guião, mas o estado em que encontrávamos as bancadas. A cada sessão havia *bridges*, rotas e configurações do router deixadas por outros grupos, que tinham de ser identificadas e removidas antes de começar. Para chegar à consola do router, que partilha o par de jacks *rollover* com a do switch, foi preciso desligar uma para usar a outra. Também mudámos de bancada a meio do trabalho, por isso as experiências 1–2 e 3–6 usam endereços diferentes. Na análise, o mais difícil foi interpretar a experiência 6. O débito estável a 94 Mbit/s parecia contradizer o controlo de congestionamento, até percebermos que o seu efeito estava no RTT. Os segmentos maiores do que o MSS nas capturas vinham do *offload* da placa de rede.

## 5. Referências

1. RCOM, *Lab 2 — Configuração de uma Rede de Computadores*, guião v7.2, FEUP, 2026/27.
2. RCOM, *Slides 03 — Data Link Layer* e *Slides 04 — Delay Models*, FEUP, 2026/27.
3. J. Postel, J. Reynolds, *RFC 959 — File Transfer Protocol*, 1985.
4. T. Berners-Lee, L. Masinter, M. McCahill, *RFC 1738 — Uniform Resource Locators (URL)*, 1994.
5. J. Postel, *RFC 791 — Internet Protocol* e *RFC 793 — Transmission Control Protocol*, 1981.
6. M. Allman, V. Paxson, E. Blanton, *RFC 5681 — TCP Congestion Control*, 2009.
7. MikroTik, *RouterOS documentation*: Bridging and Switching; NAT/Masquerade.

## Anexo A — Configuração final (bancada 2, Y = 2)

Configuração em vigor na experiência 6. Os passos intermédios estão em `experiments/expN/expN.md`.

```
# Switch MikroTik CRS326 (retirar antes cada porta da bridge por omissão:
#   /interface bridge port remove [find interface=etherN])
/interface bridge add name=bridge20
/interface bridge add name=bridge21
/interface bridge port add bridge=bridge20 interface=ether2     # tux23 E1
/interface bridge port add bridge=bridge20 interface=ether4     # tux24 E1
/interface bridge port add bridge=bridge21 interface=ether10    # tux22 E1
/interface bridge port add bridge=bridge21 interface=ether12    # tux24 E2
/interface bridge port add bridge=bridge21 interface=ether15    # Rc ether2

# Router MikroTik RB3011 (Rc)
/system reset-configuration
/interface bridge port remove [find interface=ether2]
/ip address add address=172.16.1.29/24 interface=ether1
/ip address add address=172.16.21.254/24 interface=ether2
/ip route add dst-address=0.0.0.0/0 gateway=172.16.1.254
/ip route add dst-address=172.16.20.0/24 gateway=172.16.21.253
# NAT: regra de fábrica "chain=srcnat action=masquerade out-interface-list=WAN"

# tux23
ifconfig if_e1 172.16.20.1/24 up
route add -net 172.16.21.0/24 gw 172.16.20.254
route add -net 172.16.1.0/24 gw 172.16.20.254

# tux24
ifconfig if_e1 172.16.20.254/24 up
ifconfig if_e2 172.16.21.253/24 up
sysctl net.ipv4.ip_forward=1
sysctl net.ipv4.icmp_echo_ignore_broadcasts=0
route add -net 172.16.1.0/24 gw 172.16.21.254

# tux22
ifconfig if_e1 172.16.21.1/24 up
route add -net 172.16.20.0/24 gw 172.16.21.253
route add -net 172.16.1.0/24 gw 172.16.21.254
sysctl net.ipv4.conf.all.accept_redirects=0     # estado deixado pela experiência 4

# Todos os tux
echo "nameserver 10.227.20.3" > /etc/resolv.conf
```

Tabela de rotas do Rc (`exp4/logs/router-04-nat-reenable.txt`):

```
 #      DST-ADDRESS        PREF-SRC        GATEWAY            DISTANCE
 0 A S  0.0.0.0/0                          172.16.1.254              1
 1 ADC  172.16.1.0/24      172.16.1.29     ether1                    0
 2 A S  172.16.20.0/24                     172.16.21.253             1
 3 ADC  172.16.21.0/24     172.16.21.254   ether2                    0
```

## Anexo B — Registos e capturas complementares

**Registo do download de `pipe.txt`** (`exp6/logs/tux23-02-download-small.txt`; comandos e respostas lado a lado para poupar espaço, no original cada mensagem ocupa uma linha):

```
$ ./download ftp://ftp.netlab.fe.up.pt/pipe.txt
* ftp.netlab.fe.up.pt is 172.16.1.10
< 220 ProFTPD Server (Debian) [::ffff:172.16.1.10]
> USER anonymous            < 331 Anonymous login ok, send your complete email address ...
> PASS ****                 < 230 Anonymous access granted, restrictions apply
> TYPE I                    < 200 Type set to I
> PASV                      < 227 Entering Passive Mode (172,16,1,10,143,219).
* data connection to 172.16.1.10:36827
> RETR /pipe.txt            < 150 Opening BINARY mode data connection for /pipe.txt (141 bytes)
                            < 226 Transfer complete
> QUIT                      < 221 Goodbye.
Saved pipe.txt: 141 bytes in 0.000 s (76.18 Mbit/s)
```

![Figura B1 – Experiência 1: ARP seguido de ICMP Echo entre tuxY3 e tuxY4 (bancada 7).](imagens/exp1-arp-icmp.png){width=100%}

![Figura B2 – Experiência 2: criação de bridge70/bridge71 e associação das portas (consola do switch).](imagens/exp2-bridges.png){width=70%}

![Figura B3 – Experiência 2: broadcast do tuxY3 para 172.16.70.255, captura no tuxY4 (mesma bridge): os 5 pedidos chegam.](imagens/exp2-bcast70-tux74.png){width=100%}

![Figura B4 – Experiência 2: o mesmo broadcast, captura no tuxY2 (outra bridge): só STP.](imagens/exp2-bcast70-tux72.png){width=100%}

![Figura B5 – Experiência 3: captura em tuxY4 if_e1 (172.16.20.0/24).](imagens/exp3-tux24-e1.png){width=100%}

![Figura B6 – Experiência 4: ping do tuxY3 ao servidor FTP com NAT ativo, captura em tuxY4 if_e2 (5 pedidos, 5 respostas).](imagens/exp4-nat-on.png){width=100%}

![Figura B7 – Experiência 4: o mesmo ping com NAT desativado (5 pedidos, 0 respostas).](imagens/exp4-nat-off.png){width=100%}

![Figura B8 – Experiência 5: resolução de `www.gnu.org` (A, AAAA, PTR) e ping, captura no tuxY3 if_mng.](imagens/exp5-dns.png){width=100%}

![Figura B9 – Experiência 5: resposta DNS `A` para `www.gnu.org`, com os campos expandidos.](imagens/exp5-dns-resposta.png){width=100%}

![Figura B10 – Experiência 6: SYN e FIN das ligações de controlo (41216 → 21) e de dados (33530 → 36827).](imagens/exp6-syn-fin.png){width=100%}

![Figura B11 – Experiência 6: ACKs duplicados com SACK e retransmissão rápida (pacotes 58435–58480 da captura do ISO).](imagens/exp6-arq.png){width=100%}

Os registos de texto (`logs/`) e as capturas (`.pcap`) estão no repositório, em `experiments/expN/`.

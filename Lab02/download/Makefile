CC := gcc
CFLAGS := -Wall -Wextra -O2

.PHONY: all test clean
all: download

download: download.c
	$(CC) $(CFLAGS) -o $@ $<

test: test_download
	./test_download

test_download: test_download.c download.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f download test_download

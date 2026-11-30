CC = gcc
CFLAGS = -O2 -Wall -Wextra

all: rssi_reader

rssi_reader: rssi_reader.c
	$(CC) $(CFLAGS) -o rssi_reader rssi_reader.c

clean:
	rm -f rssi_reader

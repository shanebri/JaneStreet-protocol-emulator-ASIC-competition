; FIFO word 0 is the number of dibits minus one. Payload words follow LSB first.
; Host enables right shift, 32-bit autopull and side-set on TX_EN.
.sideset
    set pins, 0 side 0
    pull block
    out x, 32
send:
    out pins, 2 side 1 [7]
    jmp x--, send [1]
    set pins, 0 side 0
    halt

; Device-to-host PS/2 on GPIO2 (DATA) and GPIO3 (CLK).
; ROUTE=0x02040001, SHIFTCTRL=3, DIVIDER=1, EXECCTRL=0x03e0.
; RX FIFO returns a zero-extended byte. Sticky IRQs 0/1/2 flag parity/stop/start.
frame:
    wait 1, gpio, 3
    wait 0, gpio, 3
    jmp pin, bad_start
    set x, 8            ; eight data bits, then parity
    set y, 0            ; invert on each sampled one
    mov isr, null
sample:
    wait 1, gpio, 3
    wait 0, gpio, 3
    in pins, 1
    jmp pin, one
    jmp next_bit
one:
    mov y, ~y
next_bit:
    jmp x--, sample
    jmp !y, bad_parity
    wait 1, gpio, 3
    wait 0, gpio, 3
    jmp pin, accept
    irq set, 1
    jmp frame
accept:
    mov osr, isr
    out null, 23        ; [31] parity, [30:23] data, [22:0] zeros
    out isr, 8          ; right-shift extraction leaves parity in OSR
    push noblock        ; keep sampling if the host has filled the RX FIFO
    jmp frame
bad_parity:
    irq set, 0
    set x, 0            ; discard the one remaining clock (stop bit)
    jmp discard
bad_start:
    irq set, 2
    set x, 9            ; discard the ten remaining clocks in the malformed frame
discard:
    wait 1, gpio, 3
    wait 0, gpio, 3
    jmp x--, discard    ; wrap to frame after the last discarded edge

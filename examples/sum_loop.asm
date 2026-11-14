# count up to 10 with a BLT loop
main:
    ADD  a1, 0, 0      ; counter = 0
    ADD  a2, 0, 10     ; limit = 10
loop:
    ADD  a1, a1, 1     ; increment
    BLT  a1, a2, loop  ; if counter < 10, go back
    LA   a0, msg
    CALL printf

.string msg "counted to %d\n"

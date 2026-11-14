# DIV rounds toward zero: -3 / 2 = -1
main:
    ADD  a0, zero, -3
    ADD  a1, zero, 2
    DIV  a1, a0, a1
    LA   a0, msg
    CALL printf

.string msg "-3 / 2 = %d\n"

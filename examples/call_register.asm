# call foo through a pointer in a0; foo sets a1 = 42
main:
    LA   a0, foo
    CALL a0
    LA   a0, msg
    CALL printf
    RET
foo:
    ADD  a1, zero, 42
    RET

.string msg "foo returned %d\n"

# print a string, then its length
.string msg "Hello from emulator!\n"
.string fmt "strlen = %d\n"

LA a0, msg
CALL printf

LA a0, msg
CALL strlen
ADD a1, a0, 0
LA a0, fmt
CALL printf

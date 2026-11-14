# gcd(1071, 462) = 21 (Euclid)
ADD a0, 1071, 0
ADD a1, 462, 0

loop:
BEQ a1, 0, done
DIV a2, a0, a1
MUL a3, a2, a1
SUB a2, a0, a3
ADD a0, a1, 0
ADD a1, a2, 0
JUMP loop

done:
ADD a1, a0, 0
LA a0, msg
CALL printf

.string msg "gcd(1071, 462) = %d\n"

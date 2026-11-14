# factorial(6) = 720; fact saves and restores a1 on the stack
ADD a0, 6, 0
CALL fact
ADD a1, a0, 0
LA a0, msg
CALL printf
JUMP end

fact:
SUB sp, sp, 4
STORE sp, a1
ADD a1, 1, 0
ADD a2, 2, 0

fact_loop:
BGT a2, a0, fact_done
MUL a1, a1, a2
ADD a2, a2, 1
JUMP fact_loop

fact_done:
ADD a0, a1, 0
LOAD a1, sp
ADD sp, sp, 4
RET

end:

.string msg "6! = %d\n"
